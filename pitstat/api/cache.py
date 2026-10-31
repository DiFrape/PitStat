"""
SQLite caching layer for Formula 1 API responses.
Provides persistent and configurable caching for historical and real-time queries.
"""
from pathlib import Path
from typing import Any, Optional, Union
import hashlib
import json
import re
import sqlite3
import threading
import time


# Pattern to extract a 4-digit season year from URL paths or query parameters
# Matches /2023/, /2023.json, ?year=2023, &season=2023
SEASON_PATTERN = re.compile(
    r"/(?P<path_year>(?:19[5-9]\d|20\d{2}))(?:/|\.json|$)|[?&](?:year|season)=(?P<query_year>(?:19[5-9]\d|20\d{2}))"
)

CACHE_SCHEMA = """
CREATE TABLE IF NOT EXISTS api_cache (
    cache_key     TEXT PRIMARY KEY,
    provider      TEXT NOT NULL,
    endpoint      TEXT NOT NULL,
    season        INTEGER,
    response_json TEXT NOT NULL,
    created_at    REAL NOT NULL,
    expires_at    REAL
);

CREATE INDEX IF NOT EXISTS idx_cache_provider   ON api_cache(provider);
CREATE INDEX IF NOT EXISTS idx_cache_season     ON api_cache(season);
CREATE INDEX IF NOT EXISTS idx_cache_expires_at ON api_cache(expires_at);
"""


class CacheManager:
    """
    High-performance SQLite cache manager for PitStat API responses.

    Stores raw JSON payloads before DataFrame normalization to eliminate
    duplicate network queries and respect public API rate limits.
    """

    DEFAULT_TTL: int = 604_800  # 7 days in seconds (7 * 24 * 60 * 60)

    def __init__(
        self,
        db_path: Union[str, Path] = ".cache/pitstat.sqlite",
        default_ttl: int = DEFAULT_TTL,
    ) -> None:
        """
        Initialize the SQLite cache database and purge expired records.

        :param db_path: Path to the SQLite database file (defaults to '.cache/pitstat.sqlite').
        :param default_ttl: Default TTL in seconds for non-permanent entries (defaults to 7 days).
        """
        self.db_path = Path(db_path)
        self.default_ttl = default_ttl
        self._lock = threading.Lock()

        # Ensure directory exists
        self.db_path.parent.mkdir(parents=True, exist_ok=True)

        self._conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        self._conn.executescript(CACHE_SCHEMA)
        self._conn.commit()

        # Automatically purge stale entries on startup
        self.purge_expired()

    @staticmethod
    def compute_key(provider: str, url: str) -> str:
        """
        Compute a deterministic SHA-256 cache key for a given provider and canonical URL.

        :param provider: Normalized API provider name (e.g., 'openf1', 'jolpica').
        :param url: Complete request URL including query parameters.
        :return: 64-character hexadecimal SHA-256 digest string.
        """
        canonical_target = f"{provider.lower().strip()}::{url.strip()}"
        return hashlib.sha256(canonical_target.encode("utf-8")).hexdigest()

    @staticmethod
    def detect_season(url: str) -> Optional[int]:
        """
        Detect a four-digit Formula 1 season year (1950-2099) from an endpoint URL.

        :param url: URL to inspect.
        :return: Season year integer if detected, None otherwise.
        """
        match = SEASON_PATTERN.search(url)
        if match:
            year_str = match.group("path_year") or match.group("query_year")
            if year_str:
                return int(year_str)
        return None

    def get(self, cache_key: str) -> Optional[Any]:
        """
        Retrieve a cached JSON response by its cache key.

        If the cached entry has expired, it is deleted and None is returned.

        :param cache_key: SHA-256 hash identifying the request.
        :return: Parsed JSON data (dict, list, etc.) or None on cache miss/expiration.
        """
        now = time.time()
        with self._lock:
            cursor = self._conn.execute(
                "SELECT response_json, expires_at FROM api_cache WHERE cache_key = ?",
                (cache_key,),
            )
            row = cursor.fetchone()

        if row is None:
            return None

        response_json, expires_at = row
        if expires_at is not None and expires_at < now:
            # Stale record: delete lazily and return None
            with self._lock:
                self._conn.execute(
                    "DELETE FROM api_cache WHERE cache_key = ?",
                    (cache_key,),
                )
                self._conn.commit()
            return None

        try:
            return json.loads(response_json)
        except (json.JSONDecodeError, TypeError):
            return None

    def set(
        self,
        cache_key: str,
        provider: str,
        url: str,
        data: Any,
        season: Optional[int] = None,
        ttl: Optional[int] = None,
        permanent: Optional[bool] = None,
    ) -> None:
        """
        Save a response payload into the cache database.

        Expiration policy:
        - If ``permanent=True``: entry is stored permanently (``expires_at = NULL``).
        - If ``permanent=False``: entry is stored with ``ttl`` or ``default_ttl``.
        - If ``permanent=None`` (default auto-heuristic):
            - If ``ttl`` is explicitly provided, expires at ``now + ttl``.
            - Else if ``season < current_year``, entry is stored permanently (``expires_at = NULL``).
            - Otherwise, entry expires at ``now + default_ttl``.

        :param cache_key: SHA-256 cache key.
        :param provider: Name of the API provider.
        :param url: Full canonical URL.
        :param data: JSON-serializable Python object to cache.
        :param season: Optional season year integer.
        :param ttl: Optional custom time-to-live in seconds.
        :param permanent: Optional flag to force permanent caching or force TTL expiration.
        """
        now = time.time()
        current_year = int(time.strftime("%Y"))

        if permanent is True:
            expires_at: Optional[float] = None
        elif permanent is False:
            effective_ttl = ttl if ttl is not None else self.default_ttl
            expires_at = now + effective_ttl
        else:
            # Automatic heuristic
            if ttl is not None:
                expires_at = now + ttl
            elif season is not None and season < current_year:
                expires_at = None
            else:
                expires_at = now + self.default_ttl

        response_json = json.dumps(data)

        with self._lock:
            self._conn.execute(
                """
                INSERT OR REPLACE INTO api_cache (
                    cache_key, provider, endpoint, season, response_json, created_at, expires_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    cache_key,
                    provider.lower().strip(),
                    url,
                    season,
                    response_json,
                    now,
                    expires_at,
                ),
            )
            self._conn.commit()

    def purge_expired(self) -> int:
        """
        Remove all expired records from the cache database.

        :return: Number of deleted records.
        """
        now = time.time()
        with self._lock:
            cursor = self._conn.execute(
                "DELETE FROM api_cache WHERE expires_at IS NOT NULL AND expires_at < ?",
                (now,),
            )
            deleted_count = cursor.rowcount
            self._conn.commit()
        return deleted_count

    def clear(
        self,
        season: Optional[int] = None,
        provider: Optional[str] = None,
    ) -> int:
        """
        Selectively clear cache records based on season and/or provider.

        :param season: Optional season year to restrict deletion.
        :param provider: Optional provider name to restrict deletion.
        :return: Number of deleted records.
        """
        conditions = []
        params: list = []

        if season is not None:
            conditions.append("season = ?")
            params.append(season)

        if provider is not None:
            conditions.append("provider = ?")
            params.append(provider.lower().strip())

        where_clause = f"WHERE {' AND '.join(conditions)}" if conditions else ""
        query = f"DELETE FROM api_cache {where_clause}"

        with self._lock:
            cursor = self._conn.execute(query, params)
            deleted_count = cursor.rowcount
            self._conn.commit()

        return deleted_count

    def close(self) -> None:
        """Close the underlying SQLite database connection."""
        with self._lock:
            self._conn.close()

