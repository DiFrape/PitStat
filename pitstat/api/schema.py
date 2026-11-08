"""
Automated schema typing and memory optimization engine for PitStat.

This module provides centralized type casting, timedelta parsing for lap times,
nullable integer conversions, and memory footprint reduction (downcasting)
across all supported Formula 1 API providers.
"""

from typing import Any, Optional, Set
import pandas as pd


# Canonical column sets for Formula 1 data entities (normalized lowercase without underscores)
NULLABLE_INT_COLS: Set[str] = {
    "round",
    "position",
    "grid",
    "driver_number",
    "drivernumber",
    "number",
    "permanent_number",
    "permanentnumber",
    "session_key",
    "sessionkey",
    "meeting_key",
    "meetingkey",
    "year",
    "season",
    "laps",
    "lap",
    "lap_number",
    "lapnumber",
    "stint_number",
    "stintnumber",
    "circuit_key",
    "circuitkey",
    "rank",
    "n_gear",
    "ngear",
    "gear",
    "tyre_age_at_start",
    "tyreageatstart",
    "lap_start",
    "lapstart",
    "lap_end",
    "lapend",
    "wins",
    "raceid",
    "stop",
    "pit_stop",
    "pitstop",
    "millis",
    "total_laps",
    "totallaps",
}

FLOAT_COLS: Set[str] = {
    "points",  # Strictly float to preserve half-point races (e.g. Monaco 1984, Spa 2021)
    "speed",
    "rpm",
    "throttle",
    "brake",
    "drs",
    "x",
    "y",
    "z",
    "air_temperature",
    "airtemperature",
    "track_temperature",
    "tracktemperature",
    "humidity",
    "pressure",
    "wind_speed",
    "windspeed",
    "wind_direction",
    "winddirection",
    "rainfall",
    "interval",
    "gap_to_leader",
    "gaptoleader",
    "lat",
    "long",
    "st_speed",
    "stspeed",
    "averagespeed.speed",
}

DATETIME_COLS: Set[str] = {
    "date",
    "date_start",
    "datestart",
    "date_end",
    "dateend",
    "dateofbirth",
    "date_of_birth",
}

TIMEDELTA_COLS: Set[str] = {
    "lap_duration",
    "lapduration",
    "duration_sector_1",
    "durationsector1",
    "duration_sector_2",
    "durationsector2",
    "duration_sector_3",
    "durationsector3",
    "segments_sector_1",
    "segmentssector1",
    "segments_sector_2",
    "segmentssector2",
    "segments_sector_3",
    "segmentssector3",
    "q1",
    "q2",
    "q3",
    "time.time",
    "fastestlap.time.time",
    "duration",
    "pit_duration",
    "pitduration",
    "stop_duration",
    "stopduration",
    "lap_time",
    "laptime",
}

CATEGORY_COLS: Set[str] = {
    "compound",
    "team_name",
    "teamname",
    "country_name",
    "countryname",
    "country_code",
    "countrycode",
    "status",
}


def parse_lap_time(val: Any) -> Optional[pd.Timedelta]:
    """
    Parse a single lap time, duration, or sector time value into a pd.Timedelta.

    Handles formats including:
    - Standard lap times: '1:24.123' (M:SS.mmm)
    - Race durations: '1:31:44.742' (H:MM:SS.mmm)
    - Pure seconds as float or string: 84.123, '84.123', '22.450'
    - Gap intervals with leading '+': '+1.234'
    - Status sentinels: 'DNF', 'DNS', 'DSQ', '', None -> pd.NaT

    :param val: Value to parse.
    :return: Parsed pd.Timedelta or pd.NaT if unparseable/sentinel.
    """
    if val is None or pd.isna(val) or val == "":
        return pd.NaT
    if isinstance(val, pd.Timedelta):
        return val
    if isinstance(val, (int, float)):
        return pd.to_timedelta(val, unit="s")

    val_str = str(val).strip().lstrip("+")
    if not val_str or val_str.upper() in ("DNF", "DNS", "DSQ", "NC", "NA", "NAN", "NULL"):
        return pd.NaT

    try:
        if ":" not in val_str:
            return pd.to_timedelta(float(val_str), unit="s")
        parts = val_str.split(":")
        if len(parts) == 2:
            m, s = parts
            return pd.to_timedelta(f"00:{int(m):02d}:{s}")
        elif len(parts) == 3:
            h, m, s = parts
            return pd.to_timedelta(f"{int(h):02d}:{int(m):02d}:{s}")
    except Exception:
        return pd.NaT
    return pd.NaT


def parse_series_timedelta(series: pd.Series) -> pd.Series:
    """
    Vectorized and applied parser converting a pandas Series into timedelta64[ns].

    :param series: Pandas Series with raw time strings or numeric seconds.
    :return: Series with pd.Timedelta values (dtype timedelta64[ns]).
    """
    if pd.api.types.is_timedelta64_dtype(series):
        return series
    if pd.api.types.is_numeric_dtype(series):
        return pd.to_timedelta(series, unit="s", errors="coerce")
    return series.apply(parse_lap_time)


def is_duration_string(val: Any) -> bool:
    """
    Distinguish duration strings (e.g. lap/race times '1:24.123')
    from wall-clock time of day (e.g. '15:00:00Z' or '15:00:00+00:00').

    :param val: Sample value from the column.
    :return: True if the value appears to be a duration rather than a wall clock timestamp.
    """
    if val is None or pd.isna(val) or val == "":
        return False
    s = str(val).strip()
    if s.endswith("Z") or "+00" in s or "-" in s:
        return False
    if ":" in s or "." in s:
        return True
    return False


def apply_schema(
    df: pd.DataFrame,
    provider: Optional[str] = None,
    downcast: bool = True,
    parse_timedeltas: bool = True,
) -> pd.DataFrame:
    """
    Normalize DataFrame column types and optimize memory footprint.

    Performs:
    1. Parsing ISO datetimes into UTC datetime64[ns, UTC].
    2. Parsing lap, sector, and pit stop times into pd.Timedelta (timedelta64[ns]).
    3. Coercing nullable integers into pd.Int32 (downcast) or pd.Int64.
    4. Casting numeric floats (with points guaranteed as float to preserve half-points).
    5. Downcasting numeric columns and converting low-cardinality repetitive strings
       (compounds, team names, countries) to categorical dtypes for up to 70% RAM reduction.

    :param df: Input pandas DataFrame to normalize.
    :param provider: Optional provider identifier ('openf1', 'jolpica', 'f1api', etc.).
    :param downcast: If True, downcast numeric columns and convert categories for memory reduction.
    :param parse_timedeltas: If True, convert lap/duration columns into pd.Timedelta.
    :return: Transformed DataFrame with canonical dtypes.
    """
    if df.empty:
        return df

    df = df.copy()

    for col in df.columns:
        clean_name = str(col).lower().strip()
        clean_norm = clean_name.replace("_", "")
        suffix = clean_name.split(".")[-1]
        suffix_norm = suffix.replace("_", "")
        matches = {clean_name, clean_norm, suffix, suffix_norm}

        # 1. Datetime columns
        if bool(matches & DATETIME_COLS):
            try:
                df[col] = pd.to_datetime(df[col], format="ISO8601", utc=True, errors="coerce")
            except Exception:
                df[col] = pd.to_datetime(df[col], utc=True, errors="coerce")
            continue

        # 2. Timedelta columns
        is_timedelta = False
        if parse_timedeltas:
            if bool(matches & TIMEDELTA_COLS):
                is_timedelta = True
            elif "time" in matches:
                # Check sample values to differentiate lap times from wall-clock race start times
                sample = df[col].dropna()
                if not sample.empty and any(is_duration_string(v) for v in sample.head(5)):
                    is_timedelta = True

        if is_timedelta:
            df[col] = parse_series_timedelta(df[col])
            continue

        # 3. Points column (strictly float to preserve historical half points)
        if "points" in matches:
            numeric_points = pd.to_numeric(df[col], errors="coerce")
            df[col] = numeric_points.astype("float32" if downcast else "float64")
            continue

        # 4. Nullable Integers
        if bool(matches & NULLABLE_INT_COLS):
            num = pd.to_numeric(df[col], errors="coerce")
            int_type = "Int32" if downcast else "Int64"
            df[col] = num.astype(int_type)
            continue

        # 5. Floats
        if bool(matches & FLOAT_COLS):
            s = df[col]
            if s.dtype == object:
                s = s.astype(str).str.strip().str.lstrip("+")
            num = pd.to_numeric(s, errors="coerce")
            float_type = "float32" if downcast else "float64"
            df[col] = num.astype(float_type)
            continue

        # 6. Categoricals (when downcast is requested)
        if downcast and bool(matches & CATEGORY_COLS):
            df[col] = df[col].astype("category")

    return df
