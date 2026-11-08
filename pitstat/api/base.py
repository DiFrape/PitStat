from abc import ABC, abstractmethod
from typing import Any, Dict, Optional, Union
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen
import json
import pandas as pd

from .cache import CacheManager



class F1APIError(Exception):
    """Base exception for all F1 API related errors."""
    pass


class F1RequestError(F1APIError):
    """Exception raised when an HTTP request or network connection fails."""
    pass


class F1DataParseError(F1APIError):
    """Exception raised when parsing or normalizing API response fails."""
    pass


class BaseAPI(ABC):
    """
    Abstract base class for all Formula 1 API client implementations.
    Centralizes URL construction, HTTP dispatch, caching, and error handling.
    """

    DEFAULT_USER_AGENT: str = "Formula1-Data-Client/1.0"
    DEFAULT_TIMEOUT: int = 15
    PROVIDER_NAME: str = "base"

    def __init__(
        self,
        base_url: str,
        timeout: int = DEFAULT_TIMEOUT,
        headers: Optional[Dict[str, str]] = None,
        cache: Optional[CacheManager] = None,
        cache_enabled: bool = True,
    ) -> None:
        """
        Initialize the base API client.

        :param base_url: Root endpoint URL for the API provider.
        :param timeout: Timeout in seconds for HTTP requests.
        :param headers: Optional custom HTTP headers dictionary.
        :param cache: Optional CacheManager instance for response caching.
        :param cache_enabled: Whether caching is globally enabled for this client.
        """
        self.base_url = base_url.rstrip("/") + "/"
        self.timeout = timeout
        self.headers = headers or {"User-Agent": self.DEFAULT_USER_AGENT}
        self.cache = cache
        self.cache_enabled = cache_enabled

    def _build_url(self, endpoint: str, params: Optional[Union[Dict[str, Any], str]] = None) -> str:
        """
        Construct the complete target URL by merging base URL, endpoint, and query parameters.

        :param endpoint: Target endpoint path.
        :param params: Optional query parameters as dictionary or raw string.
        :return: Complete URL string.
        """
        clean_endpoint = endpoint.strip("/")
        base = f"{self.base_url}{clean_endpoint}"

        if not params:
            return base

        if isinstance(params, dict):
            query = urlencode(params)
        else:
            query = str(params).lstrip("?")

        separator = "&" if "?" in clean_endpoint else "?"
        return f"{base}{separator}{query}"

    def _fetch_json(
        self,
        url: str,
        *,
        refresh: bool = False,
        cache: bool = True,
        ttl: Optional[int] = None,
        permanent: Optional[bool] = None,
    ) -> Any:
        """
        Execute an HTTP GET request to the specified URL and parse JSON response,
        utilizing the SQLite cache layer when available.

        :param url: Complete URL to request.
        :param refresh: If True, bypass cache read and force re-fetching from network (cache is updated).
        :param cache: If False, disable cache completely (neither read nor write to cache).
        :param ttl: Optional custom time-to-live in seconds for this request.
        :param permanent: Optional flag to force permanent storage (True) or TTL expiration (False).
        :return: Parsed JSON content (dict, list, etc.).
        :raises F1RequestError: On network or HTTP error.
        :raises F1DataParseError: If response body cannot be decoded as valid JSON.
        """
        use_cache = self.cache is not None and self.cache_enabled and cache
        cache_key = ""

        if use_cache:
            cache_key = CacheManager.compute_key(self.PROVIDER_NAME, url)
            if not refresh:
                cached_data = self.cache.get(cache_key)
                if cached_data is not None:
                    return cached_data

        req = Request(url, headers=self.headers)
        try:
            with urlopen(req, timeout=self.timeout) as response:
                charset = response.headers.get_content_charset() or "utf-8"
                raw_bytes = response.read()
                data = json.loads(raw_bytes.decode(charset))
        except (HTTPError, URLError) as err:
            raise F1RequestError(f"HTTP request failed for URL '{url}': {err}") from err
        except (json.JSONDecodeError, UnicodeDecodeError) as err:
            raise F1DataParseError(f"Failed to decode JSON response from '{url}': {err}") from err

        if use_cache:
            season = CacheManager.detect_season(url)
            self.cache.set(
                cache_key=cache_key,
                provider=self.PROVIDER_NAME,
                url=url,
                data=data,
                season=season,
                ttl=ttl,
                permanent=permanent,
            )

        return data

    @abstractmethod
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
        Fetch data from the specified endpoint and return a structured pandas DataFrame.

        :param endpoint: Target API endpoint.
        :param params: Optional parameters dictionary or query string.
        :param convert_dtypes: If True, automatically infer and convert columns to canonical dtypes.
        :param downcast: If True and convert_dtypes is True, downcast numeric columns and convert categories.
        :param parse_timedeltas: If True and convert_dtypes is True, parse lap and sector times into pd.Timedelta.
        :param refresh: If True, bypass cache lookup and force fresh retrieval from network.
        :param cache: If False, completely bypass caching (no read, no write).
        :param ttl: Optional custom time-to-live in seconds for cached response.
        :param permanent: Optional flag to force permanent caching or force TTL expiration.
        :return: Normalized pandas DataFrame.
        """
        pass
