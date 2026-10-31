# ROADMAP

This document outlines the strategic development milestones and release priorities for the **PitStat** library. For detailed architectural specifications and low-level task checklists, please refer to [`TODO.md`](TODO.md).

---

## 🎯 Strategic Priorities Overview

```mermaid
flowchart TD
    M1["Milestone 1: SQLite Caching System<br/>(Network reduction, rate-limit protection, offline historical data)"]
    M2["Milestone 2: Automated Schema Typing & Memory Optimization<br/>(Dtype inference, Timedeltas, telemetry RAM reduction)"]
    M3["Milestone 3: Testing Suite & CI Pipeline<br/>(pytest, offline JSON fixtures, GitHub Actions)"]
    M4["Milestone 4: Resilient HTTP Layer & Pagination<br/>(Keep-Alive, gzip compression, Ergast auto-pagination)"]
    M5["Milestone 5: Advanced Analytics & Release Automation<br/>(pitstat.analysis, SemVer, tag-driven publishing)"]

    M1 --> M2 --> M3 --> M4 --> M5
```

---

## 🚀 Priority 1: SQLite Local Caching System

### Objective
Implement a local, high-performance SQLite caching layer to prevent flooding public API providers with duplicate queries, ensure zero rate-limit bans, and provide near-instant data retrieval for historical analysis and notebook exploration.

### Key Deliverables
- **Embedded Database Storage**:
  - SQLite database stored at project-relative path `.cache/pitstat.sqlite` (ignored in `.gitignore`).
  - Indexed schema storing raw JSON responses, provider metadata, and expiration timestamps.
- **Intelligent Season Caching Policy**:
  - **Past Seasons** (`season < current_season`): Cached **permanently** (`expires_at = NULL`). Historical race and championship records are treated as immutable.
  - **Current Season & Unversioned Queries**: Cached with a configurable **TTL** (default: 7 days / 604,800s) to balance data freshness with rate limiting.
  - **Season Detection**: Regex extraction from endpoint URLs and query parameters.
- **BaseAPI & Manager Integration**:
  - Seamless hook inside `BaseAPI._fetch_json` before JSON decoding and DataFrame normalization.
  - Global and per-call bypass options: `get_data(..., refresh=True)`.
  - Cache management utility: `clear_cache(season=None, provider=None)` on `F1APIManager`.

---

## ⚡ Priority 2: Automated Schema Typing & Memory Optimization

*(Corresponds to Section 6 of `TODO.md`)*

### Objective
Eliminate boilerplate type casting in user notebooks (e.g. repetitive calls to `pd.to_datetime` and `.astype()`) and optimize memory consumption for high-frequency telemetry DataFrames.

### Key Deliverables
- **Automated Type Inference & Schema Casting**:
  - Standardized column mapping rules across all providers (`pitstat/api/schema.py`).
  - **Integers**: `round`, `position`, `grid`, `points`, `driver_number`, `session_key`, `year`, `season`, `laps`.
  - **Floats**: `speed`, `throttle`, `brake`, `rpm`, `drs`, `interval`, `gap_to_leader`.
  - **Datetimes**: `date`, `date_start`, `date_end`, `time` automatically parsed into UTC `datetime64[ns]`.
  - **Timedeltas**: Lap times and pit stop durations (`1:24.123`) parsed directly into `pd.Timedelta`.
- **Telemetry Downcasting & Memory Footprint Reduction**:
  - Downcasting high-frequency OpenF1 telemetry (`car_data`, `location`) from 64-bit to `float32` / `int16`.
  - Converting repetitive categorical text (`driver_number`, `team_name`, `compound`) into `category` dtypes.
  - Reduces memory usage by up to **50–70%** for session telemetry DataFrames exceeding 100,000 rows.
- **Backward Compatibility**:
  - Controlled via `convert_dtypes: bool = True` in `get_data(...)` (allowing raw object DataFrames when desired).

---

## 🔮 Subsequent Milestones

Following the implementation of Priorities 1 and 2, subsequent work will focus on:

1. **Comprehensive Testing Suite & CI Pipeline**:
   - `pytest` unit test suite with offline JSON fixtures (`tests/fixtures/`) and GitHub Actions multi-OS / multi-Python CI matrix.
2. **HTTP Transport Layer Resilience & Pagination**:
   - Socket connection pooling (HTTP Keep-Alive), transparent `gzip` compression, and automated pagination for Jolpica/Ergast endpoints (`auto_paginate=True`).
3. **Concurrent Batch Retrieval**:
   - `pitstat.get_data_batch` for parallel downloads across multiple sessions or drivers using thread pools.
4. **Domain-Specific Motorsport Analytics (`pitstat.analysis`)**:
   - Lap comparison telemetry alignment over distance (`delta_t`), tyre stint degradation models, teammate head-to-head metrics, and built-in plotting helpers.
5. **SemVer & GitHub Tag Release Pipeline**:
   - Dynamic versioning via `setuptools-scm` and tag-triggered automated GitHub Releases.
