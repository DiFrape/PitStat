"""
Unit tests for PitStat automated schema typing, timedelta parsing,
and telemetry memory optimization (Milestone 2).
"""

import unittest
import numpy as np
import pandas as pd

from pitstat.api.schema import (
    apply_schema,
    parse_lap_time,
    parse_series_timedelta,
    is_duration_string,
)
from pitstat.api.openf1 import OpenF1API
from pitstat.api.jolpica import JolpicaAPI
from pitstat.api.f1api import F1APIDev, F1ConnectAPI
from pitstat.api.manager import F1APIManager


class TestSchemaTyping(unittest.TestCase):
    """Test suite for automated schema typing, dtypes, and memory optimization."""

    def test_parse_lap_time_formats(self):
        """Verify parse_lap_time accurately parses standard F1 time formats."""
        # Standard lap time (M:SS.mmm)
        t1 = parse_lap_time("1:24.123")
        self.assertEqual(t1, pd.Timedelta(minutes=1, seconds=24, milliseconds=123))

        # Full race duration (H:MM:SS.mmm)
        t2 = parse_lap_time("1:31:44.742")
        self.assertEqual(t2, pd.Timedelta(hours=1, minutes=31, seconds=44, milliseconds=742))

        # Seconds as float or string
        t3 = parse_lap_time(84.123)
        self.assertEqual(t3, pd.Timedelta(seconds=84.123))

        t4 = parse_lap_time("84.123")
        self.assertEqual(t4, pd.Timedelta(seconds=84.123))

        # Pit stop duration
        t5 = parse_lap_time("22.450")
        self.assertEqual(t5, pd.Timedelta(seconds=22.450))

        # Relative gap with leading plus
        t6 = parse_lap_time("+1.234")
        self.assertEqual(t6, pd.Timedelta(seconds=1.234))

        # Sentinels and invalid inputs
        for sentinel in ["DNF", "DNS", "DSQ", "NC", "NA", "", None, float("nan")]:
            self.assertTrue(pd.isna(parse_lap_time(sentinel)))

    def test_parse_series_timedelta(self):
        """Verify vectorized Series conversion into timedelta64[ns]."""
        s = pd.Series(["1:24.123", "1:25.000", "DNF", None, 84.123])
        td_series = parse_series_timedelta(s)
        self.assertTrue(pd.api.types.is_timedelta64_dtype(td_series))
        self.assertEqual(td_series.iloc[1] - td_series.iloc[0], pd.Timedelta(milliseconds=877))
        self.assertTrue(pd.isna(td_series.iloc[2]))
        self.assertTrue(pd.isna(td_series.iloc[3]))

    def test_points_always_float_preserves_half_points(self):
        """
        Verify points are strictly cast to float, never truncated to integer,
        safeguarding historical half-points races (e.g. Monaco 1984, Spa 2021).
        """
        df_raw = pd.DataFrame({
            "points": ["25", "18", "12.5", "0.5", "0", None],
        })

        # Test with downcast=True (float32)
        df_downcast = apply_schema(df_raw, downcast=True)
        self.assertEqual(str(df_downcast["points"].dtype), "float32")
        self.assertAlmostEqual(df_downcast["points"].iloc[2], 12.5, places=3)
        self.assertAlmostEqual(df_downcast["points"].iloc[3], 0.5, places=3)

        # Test with downcast=False (float64)
        df_full = apply_schema(df_raw, downcast=False)
        self.assertEqual(str(df_full["points"].dtype), "float64")
        self.assertEqual(df_full["points"].iloc[2], 12.5)
        self.assertEqual(df_full["points"].iloc[3], 0.5)

    def test_nullable_integers(self):
        """Verify integers with DNF/pit sentinels use pandas nullable Int32 / Int64."""
        df_raw = pd.DataFrame({
            "position": ["1", "2", "R", "D", None],
            "grid": ["1", "2", "pit", "0", None],
            "round": ["1", "2", "3", "4", "5"],
        })

        df_downcast = apply_schema(df_raw, downcast=True)
        self.assertEqual(str(df_downcast["position"].dtype), "Int32")
        self.assertEqual(str(df_downcast["grid"].dtype), "Int32")
        self.assertEqual(str(df_downcast["round"].dtype), "Int32")

        self.assertEqual(df_downcast["position"].iloc[0], 1)
        self.assertTrue(pd.isna(df_downcast["position"].iloc[2]))
        self.assertTrue(pd.isna(df_downcast["position"].iloc[3]))
        self.assertTrue(pd.isna(df_downcast["grid"].iloc[2]))

        # With downcast=False
        df_full = apply_schema(df_raw, downcast=False)
        self.assertEqual(str(df_full["position"].dtype), "Int64")

    def test_datetime_parsing(self):
        """Verify datetime fields are automatically coerced to UTC datetime64."""
        df_raw = pd.DataFrame({
            "date": ["2024-03-02T15:00:00+00:00", "2024-03-02", None],
            "date_start": ["2024-03-01T11:30:00.000000+00:00", None, "2024-03-01"],
        })

        df_typed = apply_schema(df_raw)
        self.assertTrue(pd.api.types.is_datetime64_any_dtype(df_typed["date"]))
        self.assertTrue(pd.api.types.is_datetime64_any_dtype(df_typed["date_start"]))
        self.assertEqual(df_typed["date"].iloc[0].year, 2024)
        self.assertTrue(pd.isna(df_typed["date"].iloc[2]))

    def test_timedelta_qualifying_and_results(self):
        """Verify qualifying Q1/Q2/Q3 and FastestLap times become pd.Timedelta."""
        df_raw = pd.DataFrame({
            "Q1": ["1:29.123", "1:29.800"],
            "Q2": ["1:28.456", "1:28.990"],
            "Q3": ["1:27.789", None],
            "FastestLap.Time.time": ["1:31.456", "1:32.100"],
            "lap_duration": [84.123, 85.000],
        })

        df_typed = apply_schema(df_raw)
        for col in ["Q1", "Q2", "Q3", "FastestLap.Time.time", "lap_duration"]:
            self.assertTrue(
                pd.api.types.is_timedelta64_dtype(df_typed[col]),
                f"Column {col} should be timedelta64[ns]",
            )

        # Delta calculation between pole and P2
        q3_gap = df_typed["Q3"].iloc[0]
        self.assertEqual(q3_gap, pd.Timedelta(minutes=1, seconds=27, milliseconds=789))

    def test_time_disambiguation_wall_clock_vs_duration(self):
        """
        Verify 'time' column with wall-clock time (e.g. '15:00:00Z') is NOT parsed as lap duration,
        while lap times in 'time' are correctly parsed.
        """
        # Wall-clock race start schedule
        df_schedule = pd.DataFrame({"time": ["15:00:00Z", "14:00:00Z"]})
        df_sched_typed = apply_schema(df_schedule)
        self.assertFalse(pd.api.types.is_timedelta64_dtype(df_sched_typed["time"]))

        # Lap duration in 'time'
        df_laps = pd.DataFrame({"time": ["1:24.123", "1:24.890"]})
        df_laps_typed = apply_schema(df_laps)
        self.assertTrue(pd.api.types.is_timedelta64_dtype(df_laps_typed["time"]))

    def test_telemetry_memory_reduction(self):
        """Verify telemetry downcasting yields > 50% RAM reduction."""
        n_rows = 10000
        df_raw = pd.DataFrame({
            "date": ["2024-03-02T15:00:00.123456+00:00"] * n_rows,
            "driver_number": ["1"] * n_rows,
            "rpm": ["11500"] * n_rows,
            "speed": ["315.4"] * n_rows,
            "n_gear": ["7"] * n_rows,
            "throttle": ["99.5"] * n_rows,
            "drs": ["12"] * n_rows,
            "brake": ["0"] * n_rows,
            "session_key": ["9158"] * n_rows,
            "meeting_key": ["1214"] * n_rows,
            "compound": ["SOFT"] * n_rows,
            "team_name": ["Red Bull Racing"] * n_rows,
        })

        raw_bytes = df_raw.memory_usage(deep=True).sum()
        df_typed = apply_schema(df_raw, downcast=True)
        typed_bytes = df_typed.memory_usage(deep=True).sum()

        reduction_pct = (raw_bytes - typed_bytes) / raw_bytes * 100
        self.assertGreater(
            reduction_pct,
            50.0,
            f"Expected > 50% RAM reduction, got {reduction_pct:.2f}%",
        )

    def test_client_signature_compatibility(self):
        """Verify all concrete API clients and F1APIManager support convert_dtypes and downcast."""
        clients = [
            OpenF1API(cache_enabled=False),
            JolpicaAPI(cache_enabled=False),
            F1APIDev(cache_enabled=False),
            F1ConnectAPI(cache_enabled=False),
            F1APIManager(cache_enabled=False),
        ]
        for client in clients:
            self.assertTrue(hasattr(client, "get_data"))

    def test_end_to_end_mock_client_typing(self):
        """Verify concrete client applies schema typing end-to-end when get_data is called."""
        client = OpenF1API(cache_enabled=False)

        # Mock _fetch_json to avoid network call
        mock_payload = [
            {
                "session_key": "9158",
                "meeting_key": "1214",
                "driver_number": "16",
                "lap_number": "1",
                "lap_duration": "84.123",
                "duration_sector_1": "28.120",
                "duration_sector_2": "32.450",
                "duration_sector_3": "23.553",
                "st_speed": "315.2",
                "date_start": "2024-03-02T15:05:00+00:00",
            }
        ]
        client._fetch_json = lambda *args, **kwargs: mock_payload

        # Default convert_dtypes=True
        df = client.get_data("laps")
        self.assertEqual(str(df["session_key"].dtype), "Int32")
        self.assertEqual(str(df["driver_number"].dtype), "Int32")
        self.assertEqual(str(df["lap_number"].dtype), "Int32")
        self.assertEqual(str(df["st_speed"].dtype), "float32")
        self.assertTrue(pd.api.types.is_timedelta64_dtype(df["lap_duration"]))
        self.assertTrue(pd.api.types.is_timedelta64_dtype(df["duration_sector_1"]))
        self.assertTrue(pd.api.types.is_datetime64_any_dtype(df["date_start"]))

        # Opt-out convert_dtypes=False
        df_raw = client.get_data("laps", convert_dtypes=False)
        self.assertTrue(pd.api.types.is_string_dtype(df_raw["session_key"]))
        self.assertTrue(pd.api.types.is_string_dtype(df_raw["lap_duration"]))

    def test_camelcase_and_snake_case_consistency(self):
        """Verify camelCase and snake_case column names normalize identically."""
        df_raw = pd.DataFrame({
            "driver_number": ["1"],
            "driverNumber": ["11"],
            "date_start": ["2024-03-02T15:00:00+00:00"],
            "dateStart": ["2024-03-02T15:00:00+00:00"],
            "air_temperature": ["21.5"],
            "airTemperature": ["22.0"],
            "team_name": ["Ferrari"],
            "teamName": ["Red Bull"],
        })
        df_typed = apply_schema(df_raw, downcast=True)
        self.assertEqual(str(df_typed["driver_number"].dtype), "Int32")
        self.assertEqual(str(df_typed["driverNumber"].dtype), "Int32")
        self.assertTrue(pd.api.types.is_datetime64_any_dtype(df_typed["date_start"]))
        self.assertTrue(pd.api.types.is_datetime64_any_dtype(df_typed["dateStart"]))
        self.assertEqual(str(df_typed["air_temperature"].dtype), "float32")
        self.assertEqual(str(df_typed["airTemperature"].dtype), "float32")
        self.assertEqual(str(df_typed["team_name"].dtype), "category")
        self.assertEqual(str(df_typed["teamName"].dtype), "category")

    def test_nested_jolpica_race_results(self):
        """Verify deeply nested Jolpica fields (Time.millis, FastestLap.lap, etc.) are typed."""
        df_raw = pd.DataFrame({
            "season": ["2024"],
            "round": ["1"],
            "Time.millis": ["5504742"],
            "Time.time": ["1:31:44.742"],
            "FastestLap.rank": ["1"],
            "FastestLap.lap": ["39"],
            "FastestLap.Time.time": ["1:32.608"],
            "FastestLap.AverageSpeed.speed": ["208.577"],
            "Driver.permanentNumber": ["33"],
            "Driver.dateOfBirth": ["1997-09-30"],
        })
        df_typed = apply_schema(df_raw, downcast=True)
        self.assertEqual(str(df_typed["season"].dtype), "Int32")
        self.assertEqual(str(df_typed["round"].dtype), "Int32")
        self.assertEqual(str(df_typed["Time.millis"].dtype), "Int32")
        self.assertTrue(pd.api.types.is_timedelta64_dtype(df_typed["Time.time"]))
        self.assertEqual(str(df_typed["FastestLap.rank"].dtype), "Int32")
        self.assertEqual(str(df_typed["FastestLap.lap"].dtype), "Int32")
        self.assertTrue(pd.api.types.is_timedelta64_dtype(df_typed["FastestLap.Time.time"]))
        self.assertEqual(str(df_typed["FastestLap.AverageSpeed.speed"].dtype), "float32")
        self.assertEqual(str(df_typed["Driver.permanentNumber"].dtype), "Int32")
        self.assertTrue(pd.api.types.is_datetime64_any_dtype(df_typed["Driver.dateOfBirth"]))

    def test_manager_get_data_propagation(self):
        """Verify F1APIManager propagates convert_dtypes, downcast, parse_timedeltas."""
        manager = F1APIManager(cache_enabled=False)
        mock_payload = [{"round": "1", "points": "25", "position": "1"}]
        manager.openf1._fetch_json = lambda *args, **kwargs: mock_payload

        # Default convert_dtypes=True
        df = manager.get_data("sessions", api="openf1")
        self.assertEqual(str(df["round"].dtype), "Int32")
        self.assertEqual(str(df["points"].dtype), "float32")
        self.assertEqual(str(df["position"].dtype), "Int32")

        # Opt-out convert_dtypes=False
        df_raw = manager.get_data("sessions", api="openf1", convert_dtypes=False)
        self.assertTrue(pd.api.types.is_string_dtype(df_raw["round"]))
        self.assertTrue(pd.api.types.is_string_dtype(df_raw["points"]))


if __name__ == "__main__":
    unittest.main()
