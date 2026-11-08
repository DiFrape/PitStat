from typing import TYPE_CHECKING, Any, Dict, List, Optional, Union
import pandas as pd

from .base import BaseAPI
from .schema import apply_schema

if TYPE_CHECKING:
    from .cache import CacheManager



def _unpack_race_results(
    races: List[Dict[str, Any]],
    sub_key: str,
) -> pd.DataFrame:
    """
    Unpack session results (Results, QualifyingResults, SprintResults) from each race,
    enriching each row with race-level metadata and circuit information.
    """
    rows: List[Dict[str, Any]] = []

    for race in races:
        # Extract race-level metadata
        race_meta: Dict[str, Any] = {
            "season": race.get("season"),
            "round": race.get("round"),
            "raceName": race.get("raceName"),
            "date": race.get("date"),
            "time": race.get("time"),
            "url": race.get("url"),
        }

        # Enrich with circuit metadata if available
        circuit = race.get("Circuit")
        if isinstance(circuit, dict):
            race_meta["circuitId"] = circuit.get("circuitId")
            race_meta["circuitName"] = circuit.get("circuitName")
            location = circuit.get("Location")
            if isinstance(location, dict):
                race_meta["locality"] = location.get("locality")
                race_meta["country"] = location.get("country")

        sub_items = race.get(sub_key, [])
        if isinstance(sub_items, list):
            for item in sub_items:
                if isinstance(item, dict):
                    # Combine race metadata with individual item
                    combined = {**race_meta, **item}
                    rows.append(combined)

    if rows:
        return pd.json_normalize(rows)
    return pd.DataFrame()


def _unpack_standings(standings_lists: List[Dict[str, Any]]) -> pd.DataFrame:
    """
    Unpack DriverStandings or ConstructorStandings across standings lists.
    """
    rows: List[Dict[str, Any]] = []

    for item in standings_lists:
        season = item.get("season")
        round_num = item.get("round")
        standings = item.get("DriverStandings") or item.get("ConstructorStandings") or []

        if isinstance(standings, list):
            for entry in standings:
                if isinstance(entry, dict):
                    row = {"season": season, "round": round_num, **entry}
                    rows.append(row)

    if rows:
        return pd.json_normalize(rows)
    return pd.DataFrame()


def _parse_jolpica_response(data: Any) -> pd.DataFrame:
    """
    Parse Ergast/Jolpica MRData response structure into a normalized pandas DataFrame.
    """
    if not isinstance(data, dict):
        return pd.DataFrame()

    mr_data = data.get("MRData", data)
    if not isinstance(mr_data, dict):
        return pd.DataFrame()

    # Look for known tables in MRData
    for key, value in mr_data.items():
        if not (key.endswith("Table") and isinstance(value, dict)):
            continue

        table = value

        # 1. RaceTable
        if "Races" in table and isinstance(table["Races"], list):
            races = table["Races"]
            if not races:
                return pd.DataFrame()

            # Check for nested sub-results
            first_race = races[0]
            if isinstance(first_race, dict):
                if "Results" in first_race:
                    return _unpack_race_results(races, "Results")
                if "QualifyingResults" in first_race:
                    return _unpack_race_results(races, "QualifyingResults")
                if "SprintResults" in first_race:
                    return _unpack_race_results(races, "SprintResults")

            # Simple race calendar/schedule
            return pd.json_normalize(races)

        # 2. StandingsTable
        if "StandingsLists" in table and isinstance(table["StandingsLists"], list):
            return _unpack_standings(table["StandingsLists"])

        # 3. Known entity lists
        for entity_key in ("Drivers", "Constructors", "Circuits", "Status", "Seasons"):
            if entity_key in table and isinstance(table[entity_key], list):
                return pd.json_normalize(table[entity_key])

        # 4. Fallback for any list inside the table
        for sub_key, sub_val in table.items():
            if isinstance(sub_val, list) and sub_val:
                return pd.json_normalize(sub_val)

        return pd.json_normalize(table)

    # Fallback: scan MRData for any list
    for key, val in mr_data.items():
        if key not in ("xmlns", "series", "url", "limit", "offset", "total") and isinstance(val, list):
            return pd.json_normalize(val)

    return pd.DataFrame()


class JolpicaAPI(BaseAPI):
    """
    Client for Jolpica F1 API (https://api.jolpi.ca/ergast/f1/).
    The community-maintained successor to the Ergast F1 API.
    Provides comprehensive historical race results, circuit records, driver/constructor standings,
    and multi-year aggregations in structured pandas DataFrames.
    """

    BASE_URL: str = "https://api.jolpi.ca/ergast/f1/"
    PROVIDER_NAME: str = "jolpica"

    def __init__(
        self,
        base_url: str = BASE_URL,
        timeout: int = BaseAPI.DEFAULT_TIMEOUT,
        headers: Optional[Dict[str, str]] = None,
        cache: Optional["CacheManager"] = None,
        cache_enabled: bool = True,
    ) -> None:
        """
        Initialize the Jolpica API client.

        :param base_url: Root endpoint URL (defaults to https://api.jolpi.ca/ergast/f1/).
        :param timeout: Timeout in seconds for HTTP requests.
        :param headers: Optional custom HTTP headers.
        :param cache: Optional CacheManager instance for response caching.
        :param cache_enabled: Whether caching is globally enabled for this client.
        """
        super().__init__(
            base_url=base_url,
            timeout=timeout,
            headers=headers,
            cache=cache,
            cache_enabled=cache_enabled,
        )

    def _prepare_endpoint(self, endpoint: str) -> str:
        """
        Normalize endpoint path by ensuring .json suffix is present.
        """
        clean = endpoint.strip("/")
        path, sep, query = clean.partition("?")

        if not path.endswith(".json"):
            path = f"{path}.json"

        return f"{path}{sep}{query}" if sep else path

    def get_data(
        self,
        endpoint: str,
        params: Optional[Union[Dict[str, Any], str]] = None,
        *,
        convert_dtypes: bool = True,
        downcast: bool = True,
        parse_timedeltas: bool = True,
        refresh: bool = False,
        cache: bool = True,
        ttl: Optional[int] = None,
        permanent: Optional[bool] = None,
    ) -> pd.DataFrame:
        """
        Query Jolpica endpoint and return a normalized pandas DataFrame.

        :param endpoint: Target endpoint path (e.g., 'circuits/marina_bay/races', '2024/results').
        :param params: Optional query parameters dictionary or string (e.g., {'limit': 100}).
        :param convert_dtypes: If True, automatically infer and convert columns to canonical dtypes.
        :param downcast: If True and convert_dtypes is True, downcast numeric columns and convert categories.
        :param parse_timedeltas: If True and convert_dtypes is True, parse lap and sector times into pd.Timedelta.
        :param refresh: If True, bypass cache lookup and force fresh retrieval from network.
        :param cache: If False, completely bypass caching (no read, no write).
        :param ttl: Optional custom time-to-live in seconds for cached response.
        :param permanent: Optional flag to force permanent caching or force TTL expiration.
        :return: Normalized pandas DataFrame.
        """
        prepared_endpoint = self._prepare_endpoint(endpoint)
        url = self._build_url(endpoint=prepared_endpoint, params=params)
        data = self._fetch_json(
            url,
            refresh=refresh,
            cache=cache,
            ttl=ttl,
            permanent=permanent,
        )
        df = _parse_jolpica_response(data)
        if convert_dtypes:
            df = apply_schema(
                df,
                provider=self.PROVIDER_NAME,
                downcast=downcast,
                parse_timedeltas=parse_timedeltas,
            )
        return df
