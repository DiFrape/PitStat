from typing import TYPE_CHECKING, Any, Dict, Optional, Union
import pandas as pd

from .base import BaseAPI
from .schema import apply_schema

if TYPE_CHECKING:
    from .cache import CacheManager


class OpenF1API(BaseAPI):
    """
    Client for OpenF1 API (https://openf1.org).
    Provides telemetry, laps, car data, intervals, weather, and session stats.
    """

    BASE_URL: str = "https://api.openf1.org/v1/"
    PROVIDER_NAME: str = "openf1"

    def __init__(
        self,
        base_url: str = BASE_URL,
        timeout: int = BaseAPI.DEFAULT_TIMEOUT,
        headers: Optional[Dict[str, str]] = None,
        cache: Optional["CacheManager"] = None,
        cache_enabled: bool = True,
    ) -> None:
        """
        Initialize the OpenF1 API client.

        :param base_url: Base endpoint URL for OpenF1 (defaults to https://api.openf1.org/v1/).
        :param timeout: Request timeout in seconds.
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
        Query OpenF1 endpoint and return a structured pandas DataFrame.

        :param endpoint: Target endpoint (e.g., 'sessions', 'car_data', 'laps', 'drivers').
        :param params: Optional query parameters dictionary or string.
        :param convert_dtypes: If True, automatically infer and convert columns to canonical dtypes.
        :param downcast: If True and convert_dtypes is True, downcast numeric columns and convert categories.
        :param parse_timedeltas: If True and convert_dtypes is True, parse lap and sector times into pd.Timedelta.
        :param refresh: If True, bypass cache lookup and force fresh retrieval from network.
        :param cache: If False, completely bypass caching (no read, no write).
        :param ttl: Optional custom time-to-live in seconds for cached response.
        :param permanent: Optional flag to force permanent caching or force TTL expiration.
        :return: Normalized pandas DataFrame.
        """
        url = self._build_url(endpoint=endpoint, params=params)
        data = self._fetch_json(
            url,
            refresh=refresh,
            cache=cache,
            ttl=ttl,
            permanent=permanent,
        )

        if not data:
            return pd.DataFrame()

        df = pd.json_normalize(data)
        if convert_dtypes:
            df = apply_schema(
                df,
                provider=self.PROVIDER_NAME,
                downcast=downcast,
                parse_timedeltas=parse_timedeltas,
            )
        return df
