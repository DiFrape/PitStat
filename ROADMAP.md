# ROADMAP

This document outlines the strategic development milestones and release priorities for the **PitStat** library. For detailed architectural specifications and low-level task checklists, please refer to [`TODO.md`](TODO.md).

---

## 🎯 Strategic Priorities Overview

```mermaid
flowchart TD
    M1["✅ Milestone 1: SQLite Caching System [Completed]<br/>(Network reduction, rate-limit protection, offline historical data)"]
    M2["✅ Milestone 2: Automated Schema Typing & Memory Optimization [Completed]<br/>(Dtype inference, Timedeltas, telemetry RAM reduction)"]
    M3["🚀 Milestone 3: Testing Suite & CI Pipeline [Next Focus]<br/>(pytest, offline JSON fixtures, GitHub Actions)"]
    M4["Milestone 4: Resilient HTTP Layer & Pagination<br/>(Keep-Alive, gzip compression, Ergast auto-pagination)"]
    M5["Milestone 5: Advanced Analytics & Release Automation<br/>(pitstat.analysis, SemVer, tag-driven publishing)"]

    M1 --> M2 --> M3 --> M4 --> M5
    style M1 fill:#d4edda,stroke:#28a745,stroke-width:2px;
    style M2 fill:#d4edda,stroke:#28a745,stroke-width:2px;
    style M3 fill:#cce5ff,stroke:#004085,stroke-width:2px;
```

---

## ✅ Priority 1: SQLite Local Caching System (Completed)

### Objective
Implement a local, high-performance SQLite caching layer to prevent flooding public API providers with duplicate queries, ensure zero rate-limit bans, and provide near-instant data retrieval for historical analysis and notebook exploration.

### Status & Key Deliverables
- **Status**: Completed (`v0.1.0` / commit `9bcf9d7`)
- **Delivered Capabilities**:
  - [x] **Embedded Database Storage**: SQLite database stored at project-relative path `.cache/pitstat.sqlite` (ignored in `.gitignore`) with B-tree indexed schema.
  - [x] **Intelligent Season Caching Policy**: Permanent caching for past seasons (`expires_at = NULL`), configurable TTL (default 7 days) for current season / unversioned queries, regex season detection.
  - [x] **BaseAPI & Manager Integration**: Integrated in `BaseAPI._fetch_json`, per-call controls (`refresh=True`, `cache=False`, custom `ttl`, `permanent`), and selective cache clearing via `clear_cache(season=None, provider=None)`.

---

## ✅ Priority 2: Automated Schema Typing & Memory Optimization (Completed)

*(Corresponds to Section 6 of `TODO.md`)*

### Objective
Eliminate boilerplate type casting in user notebooks (e.g. repetitive calls to `pd.to_datetime` and `.astype()`) and optimize memory consumption for high-frequency telemetry DataFrames.

### Status & Key Deliverables
- **Status**: Completed (`v0.2.0-dev`)
- **Delivered Capabilities**:
  - [x] **Automated Type Inference & Schema Casting**: Centralized engine in `pitstat/api/schema.py` normalizing column types across all providers.
  - [x] **Safe Points Typing**: Points strictly cast to float (`float32`/`float64`), safeguarding historical half-point races (Monaco 1984, Spa 2021).
  - [x] **Nullable Integers**: `round`, `position`, `grid`, `driver_number`, `session_key`, `year`, `season`, `laps` using pandas `Int32`/`Int64` with safe `pd.NA` for DNF/pit lane sentinels.
  - [x] **Datetimes**: `date`, `date_start`, `date_end`, `time` automatically parsed into UTC `datetime64[ns, UTC]`.
  - [x] **Native Timedeltas**: Lap times, sector durations, pit stop times (`1:24.123`, `84.123`) parsed directly into `pd.Timedelta` (`timedelta64[ns]`), enabling direct lap delta arithmetic.
  - [x] **Telemetry Downcasting & Memory Footprint Reduction**: Downcasting numbers to `float32`/`int16` and repetitive categorical strings (`compound`, `team_name`) to `category`, verified to reduce telemetry RAM consumption by **50–93%**.
  - [x] **Backward Compatibility**: Full control via `convert_dtypes: bool = True` (default), allowing raw object DataFrames when `convert_dtypes=False`.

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
