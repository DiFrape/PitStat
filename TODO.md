# Future Implementations

## 1. SQLite Caching System

Implement a local, high-performance caching layer to prevent flooding public API providers with duplicate requests and speed up historical data analysis.

### Design Specifications

- **Storage Engine**: SQLite database stored in a project-relative path (`.cache/pitstat.sqlite`, ignored in `.gitignore`).
  - Benefits: Fast indexed lookups (B-tree), atomic reads/writes, zero filesystem clutter (no thousands of small files), and built-in SQL TTL expiration management.
- **Caching Layer**: Integrated into `BaseAPI` (`_fetch_json`) via a dedicated `CacheManager` module (`pitstat/api/cache.py`), caching raw JSON responses before DataFrame normalization.
- **Season Caching Policy**:
  - **Past Seasons** (`season < current_season`): Cached **permanently** (`expires_at = NULL`). Historical race results are treated as immutable.
  - **Current Season & Unversioned Queries**: Cached with a configurable **TTL** (default: 7 days / 604,800s) to balance freshness with rate limits.
  - **Season Detection**: Detected via regex patterns in request endpoint URLs and query parameters (e.g. `/<year>/`, `year=<year>`), compared against `datetime.now().year` (with configurable override).
- **Control & Invalidation**:
  - `get_data(..., refresh=True)` flag to force cache bypass and refresh for any query.
  - `clear_cache(season=None, provider=None)` method on both `F1APIManager` and individual API clients.
  - Global/instance toggle `cache_enabled: bool` (default `True`).

### Database Schema

```sql
CREATE TABLE IF NOT EXISTS api_cache (
    cache_key TEXT PRIMARY KEY,       -- SHA256(provider + canonical_url + sorted_params)
    provider TEXT NOT NULL,           -- e.g. 'openf1', 'jolpica', 'f1apidev', 'f1connect'
    endpoint TEXT NOT NULL,           -- Target endpoint path
    season INTEGER,                   -- Extracted season year, NULL if unversioned
    response_json TEXT NOT NULL,      -- Raw JSON response payload
    created_at TIMESTAMP NOT NULL,    -- Unix epoch timestamp when cached
    expires_at TIMESTAMP             -- Unix epoch timestamp (NULL for permanent past season cache)
);

CREATE INDEX IF NOT EXISTS idx_cache_provider ON api_cache(provider);
CREATE INDEX IF NOT EXISTS idx_cache_season ON api_cache(season);
CREATE INDEX IF NOT EXISTS idx_cache_expires_at ON api_cache(expires_at);
```

### Implementation Checklist

- [x] **Git Hygiene**: Add `.cache/` and `*.sqlite` to `.gitignore`.
- [x] **Cache Module (`pitstat/api/cache.py`)**:
  - [x] Implement `CacheManager` class with SQLite connection management and automatic table creation.
  - [x] Implement `compute_key(provider, url)` hashing.
  - [x] Implement `detect_season(url)` regex parser.
  - [x] Implement `get(...)`, `set(...)`, `purge_expired()`, and `clear(...)`.
  - [x] Implement granular controls (`permanent`, custom `ttl`, automatic past season permanence).
- [x] **Base API Integration (`pitstat/api/base.py`)**:
  - [x] Add `cache: Optional[CacheManager]` and `cache_enabled: bool` parameters to `BaseAPI.__init__`.
  - [x] Add `PROVIDER_NAME` identifier.
  - [x] Update `_fetch_json` to consult cache on lookup and store on response, supporting `refresh`, `cache`, `ttl`, `permanent`.
- [x] **Concrete Clients (`openf1.py`, `f1api.py`, `jolpica.py`)**:
  - [x] Add `refresh`, `cache`, `ttl`, `permanent` arguments to `get_data(...)` in all concrete classes.
- [x] **Manager Facade (`pitstat/api/manager.py`)**:
  - [x] Initialize shared `CacheManager` instance across child clients.
  - [x] Propagate `refresh`, `cache`, `ttl`, `permanent` through `F1APIManager.get_data(...)`.
  - [x] Expose `clear_cache(season=None, provider=None)` on `F1APIManager`.
- [x] **Testing & Verification**:
  - [x] Verify cache hits return identical DataFrames to fresh network calls (verified: 399x speedup).
  - [x] Verify `refresh=True` bypasses cache and updates stored entries.
  - [x] Verify past seasons receive no expiration date and current season receives 7 days TTL.
  - [x] Verify `permanent=True` forces permanent storage (e.g. for retired drivers, historical sessions).
  - [x] Verify `cache=False` bypasses read and write.
  - [x] Verify `clear_cache` selectively removes matching entries.

---

## 2. Semantic Versioning & GitHub Release Pipeline

Implement a standardized versioning and release system based on **Semantic Versioning (SemVer)**, establishing Git tags on GitHub as the single source of truth for the library's version.

### Design Specifications

- **Versioning Scheme**: Strict [SemVer 2.0.0](https://semver.org/) (`MAJOR.MINOR.PATCH`):
  - **MAJOR** (`x.0.0`): Incompatible API changes (e.g. signature changes in `get_data`, removing providers, breaking response structures).
  - **MINOR** (`0.x.0`): Backwards-compatible functionality additions (e.g. new API provider support, caching layer, new analytical helpers).
  - **PATCH** (`0.0.x`): Backwards-compatible bug fixes, endpoint adjustments, and documentation improvements.
- **Single Source of Truth**:
  - Eliminate manual and out-of-sync version numbers across files by adopting dynamic versioning via `setuptools-scm`.
  - The package version is automatically extracted from the latest Git tag (e.g., `v0.1.0` -> `0.1.0`).
- **Runtime Package Versioning**:
  - Expose `pitstat.__version__` cleanly in `pitstat/__init__.py`.
  - Resolution strategy: read generated `_version.py` or fallback to `importlib.metadata.version("pitstat")` to ensure consistent version reporting in both source tree and installed environments.
- **Automated GitHub Release Workflow**:
  - GitHub Actions workflow (`.github/workflows/release.yml`) triggered when a tag matching `v*.*.*` is pushed.
  - Validates formatting, executes test suite (`pytest`, `ruff`), packages distribution artifacts (`wheel` and `sdist`), and generates an official GitHub Release with auto-generated release notes.

### Configuration Blueprint

#### `pyproject.toml`
```toml
[build-system]
requires = ["setuptools>=61.0", "setuptools-scm>=8.0"]
build-backend = "setuptools.build_meta"

[project]
name = "pitstat"
dynamic = ["version"]
# ... other metadata ...

[tool.setuptools_scm]
write_to = "pitstat/_version.py"
```

#### `pitstat/__init__.py`
```python
try:
    from ._version import version as __version__
except ImportError:
    from importlib.metadata import PackageNotFoundError, version
    try:
        __version__ = version("pitstat")
    except PackageNotFoundError:
        __version__ = "0.0.0.dev0+unknown"
```

### Implementation Checklist

- [ ] **Build & Packaging Configuration (`pyproject.toml`)**:
  - [ ] Add `setuptools-scm>=8.0` to `build-system.requires`.
  - [ ] Replace static `version = "0.1.0"` with `dynamic = ["version"]`.
  - [ ] Configure `[tool.setuptools_scm]` table with `write_to = "pitstat/_version.py"`.
  - [ ] Add `pitstat/_version.py` to `.gitignore` to prevent tracking generated build files.
- [ ] **Package Version Export (`pitstat/__init__.py`)**:
  - [ ] Implement `__version__` export with fallback mechanism (`_version.py` / `importlib.metadata`).
  - [ ] Export `__version__` in `__all__`.
- [ ] **GitHub Actions Release Pipeline (`.github/workflows/release.yml`)**:
  - [ ] Create `.github/workflows/` directory structure.
  - [ ] Configure workflow trigger on Git tag pushes (`tags: ['v*.*.*']`).
  - [ ] Add jobs: environment setup, dependencies installation, linting (`ruff`), and testing (`pytest`).
  - [ ] Add build step using `build` (`python -m build`).
  - [ ] Add GitHub Release publication step (via `softprops/action-gh-release` or GitHub CLI) attaching wheel/tarball artifacts.
- [ ] **Git Baseline & Documentation**:
  - [ ] Create and push the baseline tag `v0.1.0` matching the current initial state.
  - [ ] Add GitHub Release / Version badge to `README.md`.
  - [ ] Document developer release instructions (tagging conventions, branch rules).
- [ ] **Testing & Verification**:
  - [ ] Verify editable install (`pip install -e .`) generates `_version.py` matching the current Git tag.
  - [ ] Verify `python -c "import pitstat; print(pitstat.__version__)"` outputs the exact expected version string.
  - [ ] Verify building distribution packages generates wheels with the correct normalized version.


---

## 3. Comprehensive Testing Suite & CI Pipeline

Implement an automated testing framework and Continuous Integration (CI) pipeline to guarantee library stability, validate data extraction patterns, prevent regressions, and ensure cross-platform compatibility across Python versions.

### Design Specifications

- **Testing Framework**: `pytest` with fixtures, parameterized tests, and response mocking.
- **Offline Mock Fixtures (`tests/fixtures/`)**:
  - Pre-recorded JSON payloads for OpenF1 (laps, telemetry, sessions), Jolpica (MRData race results, standings), F1API.dev, and F1ConnectAPI.
  - Ensures unit tests run instantaneously, deterministically, and offline without network dependencies or API rate-limit exhaustion.
- **Live Integration Tests**:
  - Segregated under `@pytest.mark.network` (executed only on demand or scheduled workflows, bypassed during standard local testing).
- **GitHub Actions CI Workflow (`.github/workflows/ci.yml`)**:
  - Triggered on all Pull Requests and pushes to `main`.
  - Matrix testing across Python `3.9`, `3.10`, `3.11`, `3.12`, `3.13` on `ubuntu-latest`, `macos-latest`, and `windows-latest`.
  - Automated code style and formatting checks with `ruff` (`ruff check .`, `ruff format --check .`).
  - Test coverage reporting with `pytest-cov` and coverage threshold enforcement.

### Implementation Checklist

- [ ] **Test Infrastructure Setup**:
  - [ ] Create `tests/` directory with `__init__.py`, `conftest.py`, and `fixtures/` subfolder.
  - [ ] Add `pytest.ini` or configure `[tool.pytest.ini_options]` in `pyproject.toml` (testpaths, markers).
  - [ ] Populate `tests/fixtures/` with sample JSON responses from each provider.
- [ ] **Unit Tests Implementation**:
  - [ ] `tests/test_base.py`: Test URL composition, query string parameter serialization, headers, and error mapping (`F1RequestError`, `F1DataParseError`).
  - [ ] `tests/test_openf1.py`: Test telemetry and session payload normalization into `pd.DataFrame`.
  - [ ] `tests/test_f1api.py`: Test regex route matching (`ENDPOINT_RULES`) and extraction handlers (`_extract_keys`, `_extract_session_results`, `_extract_driver_results`).
  - [ ] `tests/test_jolpica.py`: Test MRData unpacking (`RaceTable`, `StandingsTable`, `Drivers`, `Circuits`).
  - [ ] `tests/test_manager.py`: Test provider auto-routing, dynamic client registration (`register_client`), and provider resolution.
- [ ] **GitHub Actions CI (`.github/workflows/ci.yml`)**:
  - [ ] Create `.github/workflows/ci.yml` with multi-OS and multi-version matrix.
  - [ ] Include linting step (`ruff check`), formatting validation (`ruff format --check`), and test execution (`pytest --cov=pitstat`).
  - [ ] Add CI status badge to `README.md`.

---

## 4. HTTP Transport Layer Resilience: Connection Pooling, HTTP Compression, & Exponential Retries

Enhance the low-level HTTP transport in `BaseAPI` to significantly reduce latency, cut bandwidth usage on large telemetry queries, and gracefully handle public API rate limits (HTTP 429) and transient network drops.

### Design Specifications

- **HTTP Keep-Alive & Connection Pooling**:
  - Current implementation creates a new TLS handshake for every single HTTP request via one-off `urlopen`.
  - Transition transport or encapsulate it with persistent connection pooling (e.g. via standard library `http.client.HTTPSConnection` pool, or adopting `urllib3.PoolManager` / `requests.Session` / `httpx.Client`) to reuse TCP/SSL sockets across repeated queries.
- **HTTP Payload Compression (`gzip`, `deflate`)**:
  - Send `Accept-Encoding: gzip, deflate` in default request headers.
  - Transparently decompress gzip/deflate response payloads before JSON parsing (saving up to 80–90% bandwidth on high-frequency telemetry and multi-season race result dumps).
- **Configurable Exponential Backoff & Retry Strategy**:
  - Automatically retry idempotent GET requests on transient network failures and HTTP status codes: `429` (Too Many Requests), `500`, `502`, `503`, `504`.
  - Respect `Retry-After` response headers when present, with configurable maximum retry count (default: 3) and jittered exponential backoff.
- **Multi-Value Query Parameter Handling (`doseq=True`)**:
  - Fix `urlencode(params)` serialization in `BaseAPI._build_url` by enabling `doseq=True` so list values (e.g. `{"driver_number": [16, 55]}`) properly encode as `driver_number=16&driver_number=55` instead of stringified Python lists.

### Implementation Checklist

- [ ] **Compression & Encoding Support**:
  - [ ] Update `BaseAPI.DEFAULT_HEADERS` to include `Accept-Encoding: gzip, deflate`.
  - [ ] Add automated payload decompression in `BaseAPI._fetch_json` handling `Content-Encoding: gzip`.
  - [ ] Enable `doseq=True` in `urllib.parse.urlencode` within `_build_url`.
- [ ] **Connection Pooling & Session Management**:
  - [ ] Implement reusable transport / session architecture in `BaseAPI` with persistent socket reuse.
  - [ ] Add graceful session teardown / context manager support (`with F1APIManager() as f1:`).
- [ ] **Retry & Rate-Limit Backoff**:
  - [ ] Implement retry handler with exponential backoff and randomized jitter for HTTP 429 / 5xx.
  - [ ] Add configurable retry arguments to `BaseAPI` (`max_retries: int = 3`, `backoff_factor: float = 0.5`).
- [ ] **Testing & Verification**:
  - [ ] Test compression handling with gzip-encoded mock streams.
  - [ ] Verify repeated requests reuse established connections without TLS re-negotiation.
  - [ ] Verify HTTP 429 triggers backoff retry and respects `Retry-After`.

---

## 5. Automated Pagination for Jolpica / Ergast API

Provide transparent, automated multi-page fetching for the Jolpica API to overcome Ergast's default 30-record limit and allow complete historical extraction without manual offset calculation.

### Design Specifications

- **The Pagination Problem**:
  - Jolpica/Ergast endpoints enforce a default page limit of 30 items (`limit=30`). Queries for historical seasons, full career results, or historical driver lists silently truncate data unless the caller manually tracks `total`, `offset`, and concatenates DataFrames.
- **Transparent Pagination Mode**:
  - Introduce `auto_paginate: bool = False` and `limit: Optional[int] = None` parameters in `JolpicaAPI.get_data` and `F1APIManager.get_data`.
  - When `auto_paginate=True`:
    - Fetch the initial page and inspect `MRData.total`, `MRData.limit`, and `MRData.offset`.
    - If `total > limit`, iterate through subsequent pages using maximum allowed batch size (`limit=100`) until all items are fetched or user's requested `limit` is reached.
    - Concatenate and return a single unified `pandas.DataFrame`.
- **Pagination Metadata & Warnings**:
  - When `auto_paginate=False` and `total > count`, log a lightweight warning or attach pagination metadata (`df.attrs["pagination"] = {"total": total, "offset": offset, "count": count}`) so users are aware only a partial dataset was returned.

### Implementation Checklist

- [ ] **Jolpica Pagination Logic (`pitstat/api/jolpica.py`)**:
  - [ ] Add `auto_paginate: bool = False` to `JolpicaAPI.get_data(...)`.
  - [ ] Extract `MRData` root attributes (`total`, `limit`, `offset`) during parsing.
  - [ ] Implement iterative pagination loop fetching chunks until `offset + limit >= total`.
  - [ ] Combine intermediate DataFrames using `pd.concat(..., ignore_index=True)`.
  - [ ] Store pagination metadata in `df.attrs["pagination"]`.
- [ ] **Facade Propagation (`pitstat/api/manager.py`)**:
  - [ ] Expose `auto_paginate: bool = False` in `F1APIManager.get_data(...)`.
- [ ] **Testing & Verification**:
  - [ ] Verify querying `drivers` with `auto_paginate=True` returns the full historical roster (>850 drivers) instead of 30.
  - [ ] Verify `auto_paginate=False` preserves default single-request behavior for backward compatibility.
  - [ ] Verify `df.attrs["pagination"]` accurately reports total available count.

---

## 6. Automated Schema Typing & DataFrame Memory Optimization

Provide automated data type casting and downcasting for generated DataFrames, transforming raw string columns into appropriate motorsport data types (integers, floats, datetimes, timedeltas, categories) to eliminate notebook boilerplate and cut memory consumption.

### Design Specifications

- **Current Limitation**:
  - `pd.json_normalize` imports all API fields as generic `object` (string) columns (e.g. `position="1"`, `points="25"`, `speed="315"`, `date="2024-03-02T15:00:00+00:00"`). Users must manually call `pd.to_datetime` and `.astype()` repeatedly in analysis notebooks.
- **Automated Type Inference & Schema Casting**:
  - Implement a configurable casting utility (`pitstat/utils/schema.py` or within API clients) with predefined provider column mappings:
    - **Integers**: `round`, `position`, `grid`, `points` (or float if half points exist), `driver_number`, `session_key`, `year`, `season`, `laps`.
    - **Floats**: `speed`, `throttle`, `brake`, `rpm`, `drs`, `interval`, `gap_to_leader`.
    - **Datetimes**: `date`, `date_start`, `date_end`, `time` (parsed to UTC ISO `datetime64[ns]`).
    - **Timedeltas**: Lap times and pit stop durations (`1:24.123` parsed to `pd.Timedelta`).
- **Telemetry Downcasting & Memory Footprint Reduction**:
  - High-frequency OpenF1 telemetry (`car_data`, `location`) can produce hundreds of thousands of rows per session.
  - Downcast numeric types (e.g. `float64` -> `float32`, `int64` -> `int16`/`int32`) and convert repeated strings (`driver_number`, `team_name`, `compound`) to `category` dtypes, reducing RAM consumption by 50–70%.
- **Configurability**:
  - Controlled via `convert_dtypes: bool = True` in `get_data(...)`, defaultable to `True` while allowing users to receive raw string representations if strictly desired.

### Implementation Checklist

- [x] **Schema Definition & Casting Module (`pitstat/api/schema.py`)**:
  - [x] Define standardized column type mapping dictionaries for common telemetry and result fields.
  - [x] Implement `apply_schema(df: pd.DataFrame, provider=None, downcast=True, parse_timedeltas=True) -> pd.DataFrame`.
  - [x] Implement robust lap time string parser converting `"1:23.456"`, `"1:31:44.742"`, and float seconds to `pd.Timedelta`.
  - [x] Ensure points are strictly cast to float to preserve historical half points (e.g. Monaco 1984, Spa 2021).
  - [x] Support nullable integers (`Int32`/`Int64`) mapping DNF/DNS/pit sentinels to `pd.NA`.
- [x] **Client Integration**:
  - [x] Add `convert_dtypes: bool = True`, `downcast: bool = True`, `parse_timedeltas: bool = True` to `BaseAPI.get_data` and all concrete clients.
  - [x] Apply dtype normalization and downcasting right after `pd.json_normalize` / custom unpacking.
  - [x] Propagate schema configuration flags through `F1APIManager.get_data`.
  - [x] Expose `apply_schema` and `parse_lap_time` in top-level package namespace (`pitstat.__all__`).
- [x] **Testing & Verification**:
  - [x] Unit test suite (`tests/test_schema.py`) verifying all numeric, datetime, timedelta, and nullable integer conversions.
  - [x] Verify half points preservation (`points="12.5"` -> float32/64).
  - [x] Verify lap time subtraction arithmetic (`lap2 - lap1`).
  - [x] Verify opt-out behavior with `convert_dtypes=False`.
  - [x] Measure memory usage reduction on a benchmark OpenF1 telemetry payload (achieved 93.2% reduction).

---

## 7. Asynchronous & Batch Concurrent Data Fetching

Implement concurrent and asynchronous retrieval utilities to speed up multi-session, multi-driver, and full-season queries by an order of magnitude.

### Design Specifications

- **The Sequential Bottleneck**:
  - Analyzing a race weekend or season requires fetching telemetry, lap times, or session positions across multiple drivers and sessions. Doing this synchronously in a loop (as demonstrated in `F1_Stats.ipynb`) results in long wait times.
- **Concurrent Batch Fetcher (`pitstat.get_data_batch`)**:
  - High-level synchronous helper using `concurrent.futures.ThreadPoolExecutor`:
    ```python
    queries = [
        {"endpoint": "laps", "params": {"session_key": 9158, "driver_number": num}}
        for num in [16, 55, 1, 11, 44, 63]
    ]
    dfs = pitstat.get_data_batch(queries, max_workers=5)
    ```
  - Thread pool workers fetch queries concurrently while respecting an optional rate-limiting interval.
- **Optional Native Async Client (`AsyncF1APIManager`)**:
  - Introduce async counterparts (`pitstat/api/async_base.py`, `AsyncOpenF1API`, etc.) powered by `asyncio` and `httpx` or `aiohttp` for event-loop driven applications and dashboards (e.g. FastAPI, Streamlit, Dash).

### Implementation Checklist

- [ ] **Batch Utility Module (`pitstat/api/batch.py`)**:
  - [ ] Implement `get_data_batch(queries: List[Dict[str, Any]], max_workers: int = 4) -> List[pd.DataFrame]`.
  - [ ] Add optional rate-limiting delay between dispatching worker threads.
  - [ ] Expose `get_data_batch` at the top-level package namespace (`pitstat.get_data_batch`).
- [ ] **Async Client Prototype (`pitstat/api/async_client.py`)**:
  - [ ] Implement `AsyncF1APIManager` with `async def get_data(...)`.
- [ ] **Testing & Verification**:
  - [ ] Compare execution speed of 10 concurrent requests vs 10 sequential requests.
  - [ ] Verify error handling in batch mode (failed individual requests do not crash the entire batch).

---

## 8. Domain-Specific Motorsport Analysis & Visualization Toolkit (`pitstat.analysis`)

Provide specialized motorsport analysis and visualization helpers to transform raw DataFrames into actionable engineering insights, directly addressing telemetry alignment, stint degradation, and teammate comparisons.

### Design Specifications

- **Current Gap**:
  - PitStat currently focuses exclusively on data ingestion. Users must write complex custom logic in their notebooks to align telemetry by lap distance, compute tire degradation slopes, or plot speed comparisons.
- **Analysis Subpackage (`pitstat/analysis/`)**:
  - **Telemetry Analysis (`pitstat.analysis.telemetry`)**:
    - `align_laps(df_lap_1, df_lap_2)`: Interpolate and align two laps over distance (0 to 100% lap distance or meters) to calculate delta time (`delta_t`).
    - `calculate_corner_speeds(telemetry_df, corners_df)`: Extract apex speeds and minimum cornering speeds for each turn.
  - **Stint & Strategy Analysis (`pitstat.analysis.stints`)**:
    - `analyze_stint_degradation(laps_df, compound)`: Filter out in-laps/out-laps/safety cars and calculate lap time degradation rate (seconds per lap) per tyre set.
    - `summarize_pit_stops(pit_df, laps_df)`: Calculate pit lane loss time and stationary service durations.
  - **Head-to-Head Comparisons (`pitstat.analysis.comparisons`)**:
    - `teammate_comparison(results_df, team)`: Compare qualifying gaps, race finish differentials, and points share between teammates.
- **Visualization Module (`pitstat.analysis.plotting`)**:
  - Ready-to-use matplotlib/seaborn templates:
    - `plot_telemetry_comparison(lap1, lap2, channels=['speed', 'throttle', 'brake', 'drs'])`: Multi-row synchronized telemetry trace with delta time display.
    - `plot_stint_timeline(session_laps_df)`: Horizontal Gantt-style chart showing tyre compounds and stint lengths across the grid.
- **Dependency Management**:
  - Add `matplotlib>=3.7.0` and `seaborn>=0.12.0` to `pyproject.toml` under `[project.optional-dependencies] analysis` and `notebook`.
  - Fix missing `matplotlib` dependency in `pyproject.toml` / `requirements.txt` required by `F1_Stats.ipynb`.

### Implementation Checklist

- [ ] **Dependencies Configuration**:
  - [ ] Add `matplotlib` and `seaborn` to `pyproject.toml` under optional dependencies `[analysis]` and `[notebook]`.
  - [ ] Update `requirements.txt` to include `matplotlib` for notebook users.
- [ ] **Analysis Modules**:
  - [ ] Implement `pitstat/analysis/telemetry.py` (distance interpolation, lap delta computation).
  - [ ] Implement `pitstat/analysis/stints.py` (tyre degradation regression, stint metrics).
  - [ ] Implement `pitstat/analysis/comparisons.py` (teammate head-to-head metrics).
- [ ] **Plotting Utilities (`pitstat/analysis/plotting.py`)**:
  - [ ] Implement `plot_telemetry_comparison` with speed/throttle/brake synchronized plots.
  - [ ] Implement `plot_stint_timeline` for race tyre strategies.
- [ ] **Notebook Demonstration**:
  - [ ] Refactor `F1_Stats.ipynb` to utilize new `pitstat.analysis` functions, reducing manual plotting code by 60%.

---

## 9. API Manager Architectural Hardening & Dynamic Client Dispatch

Resolve client registration inconsistencies in `F1APIManager` to fully uphold the Open/Closed Principle and guarantee dynamic provider overrides function correctly.

### Design Specifications

- **Current Architectural Inconsistency**:
  - `F1APIManager.register_client(name, client)` updates `self._clients[name]`. However, `F1APIManager.get_data` contains hardcoded branches (`if api_norm == "openf1": return self.openf1.get_data(...)`). If a user registers a custom client for `"openf1"` or `"jolpica"`, `get_data` still invokes the initial client stored in `self.openf1`, ignoring the override.
  - Furthermore, provider aliases (e.g. `"open"` -> `openf1`) are partially hardcoded in `self._clients` but bypass the dedicated endpoint routing logic.
- **Unified Dispatch Architecture**:
  - Refactor `F1APIManager.get_data` to resolve all clients through a unified provider registry:
    1. Resolve provider instance from `self._clients` (supporting normalized aliases).
    2. If the provider has specialized routing (such as the `f1api` router delegating between `F1APIDev` and `F1ConnectAPI`), delegate through a dedicated routing strategy class or method.
    3. When `register_client` is called for a known provider key (`"openf1"`, `"jolpica"`), update both `self._clients` and the instance attributes (`self.openf1`, `self.jolpica`) to ensure state consistency.

### Implementation Checklist

- [ ] **Manager Refactoring (`pitstat/api/manager.py`)**:
  - [ ] Update `register_client` to sync named attributes (`self.openf1`, `self.jolpica`, etc.) when overwritten.
  - [ ] Streamline `get_data` dispatching logic to eliminate duplicate branch checks.
  - [ ] Formalize provider alias mapping (`PROVIDER_ALIASES = {"open": "openf1", "ergast": "jolpica", ...}`).
- [ ] **Testing & Verification**:
  - [ ] Add unit test verifying that registering a mock client under `"openf1"` successfully intercepts `get_data(..., api="openf1")`.
  - [ ] Verify alias lookups (`api="open"`, `api="ergast"`) route cleanly without errors.
