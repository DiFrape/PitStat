"""
API providers and manager for Formula 1 data retrieval.
"""

from .base import BaseAPI, F1APIError, F1DataParseError, F1RequestError
from .cache import CacheManager
from .openf1 import OpenF1API
from .f1api import F1APIDev, F1ConnectAPI
from .jolpica import JolpicaAPI
from .manager import F1APIManager
from .schema import apply_schema, parse_lap_time

# Global default manager instance for quick and easy access
default_manager = F1APIManager()
get_data = default_manager.get_data
clear_cache = default_manager.clear_cache

__all__ = [
    "BaseAPI",
    "CacheManager",
    "F1APIError",
    "F1RequestError",
    "F1DataParseError",
    "OpenF1API",
    "F1APIDev",
    "F1ConnectAPI",
    "JolpicaAPI",
    "F1APIManager",
    "apply_schema",
    "parse_lap_time",
    "default_manager",
    "get_data",
    "clear_cache",
]
