# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [1.3.3] - 2026-12-31

### Changed
- Requests to WSPR.live use Home Assistant's shared web session, instead of opening a new one each time.
- The README and wiki say how to find the integration in the Home Assistant Marketplace, now that it is listed there.

---

## [1.3.2] - 2026-12-30

### Fixed
- **The country allow and block lists never matched.** The help text asked for codes like `US`, but they were compared with DXCC entity numbers, so an allow list dropped every spot and a block list did nothing. Both now take country names or DXCC entity numbers, for example `United States, Japan, 230`. **If you entered codes, replace them:** Home Assistant logs a warning about them, and the options form no longer accepts them.
- **The country lists look at the other station only.** Your own station is one end of every spot, so a filter on your own country would have matched everything.
- **The global sensors dropped to 0** whenever your callsign had no recent spots. They now keep the network's figures, and are unknown while there are none (before the first successful fetch, or with global statistics switched off). Zeros already in the long-term statistics stay there. The two distances are also unknown, not 0, if the whole network has no spots.
- **Countries stayed unknown** until a restart if the country file could not be downloaded at startup, so an allow list would have hidden every spot. The download is now tried again before every poll, in the Docker bridge as well.
- The callsign and country lists in the options can be emptied again.
- **Docker bridge:** `SPOT_ALLOW_COUNTRIES` and `SPOT_FILTERED_COUNTRIES` never matched either. They now work the same way. Portable stations count as the country they operate from: `EA8/DL1ABC` is in the Canary Islands, not in Germany.

### Added
- The callsign is checked during setup, before it is used in a query. `/`, `-` and `_` are allowed, as in `W1ABC/P`.
- Tests, which also run in CI.

---

## [1.3.1] - 2026-12-20

### Fixed
- **FST4W-900 spots were labelled `Mode-5`.** The mode table had code 6 for FST4W-900; [wspr.live](https://wspr.live) documents it as 5.

### Added
- **Marketplace metadata** - `categories` and `connectivity` in the manifest, and brand images in `custom_components/wspr/brand/` so the Home Assistant Marketplace can show them before install.

### Changed
- Queries go to wspr.live over **HTTPS** (`https://db1.wspr.live/`), as its documentation now shows. Home Assistant needs to reach `db1.wspr.live` on port 443, no longer port 80. The Docker bridge default changes too; a `WSPR_LIVE_URL` you have set is kept.
- Minimum Home Assistant version is now **2024.12** (`hacs.json`), the first release that provides what the options flow uses.
- `aiohttp` removed from the manifest requirements (Home Assistant already provides it).
- README and wiki install steps describe the Home Assistant Marketplace (HACS on Home Assistant older than 2026.11).
- CI: an explicit Ruff rule set (`ruff.toml`) so a new Ruff release cannot change what is checked; weekly and manual runs of the validation workflows.

---

## [1.3.0] - 2026-02-06

### Added

**DXCC Country Resolution**
- Callsign-to-country lookup via pyhamtools (DXCC code, country name, continent)
- New `Unique Countries` sensor with `countries` attribute listing all countries seen
- Per-band sensors now include `unique_countries` and `countries` in attributes
- Country allow/block filtering now functional (was declared but not implemented in v1.0.0)

**Attribution & Sponsorship**
- Data source attribution on all sensors: "Data sourced from WSPRnet via WSPR.live"
- Non-affiliation disclaimer and data source credits in README
- Buy Me a Coffee support link
- `.github/FUNDING.yml` for GitHub sponsor button

### Fixed

- Consolidated duplicate error logging in coordinator (2 log entries per failure reduced to 1)
- Specific error class for connection failures (aiohttp.ClientError) with clearer messages
- Feed status sensor correctly categorized as diagnostic entity

### Changed

- Version synced across all components (manifest.json, sensor.py, wspr-ha-bridge.py)
- pyhamtools added as a dependency for DXCC resolution

---

## [1.2.0] - 2026-01-25

### Removed

**Space Weather Sensors**
- Kp Index, Ap Index, Sunspot Count sensors removed
- WSPR.live ClickHouse database does not have weather tables (`weather_kp_ap`, `weather_eisn`)
- For space weather data, use a dedicated Home Assistant integration (e.g., Space Weather from HACS)

### Changed

- Updated dashboard generator (removed `--no-weather` option)
- Updated documentation to remove space weather references
- Sensor count reduced from 95+ to ~90 sensors

---

## [1.0.0] - 2026-01-25

### Added

**Dual Deployment Architecture**
- **HACS Integration** - Native Home Assistant custom component with ConfigFlow UI
- **Docker Container** - External bridge with MQTT publishing for advanced users

**90+ Sensors**

*Activity Sensors:*
- Total Spots, Unique Stations, Spots/Hour, Spots (Last Hour)
- Most Active Band, Most Active Mode
- Min/Avg/Max Distance, Min/Avg/Max SNR
- Farthest Station, DX Ratio, Propagation Score
- Average TX Power (dBm and Watts)

*Global Network Sensors:*
- Global Spots (15 min window)
- Global Max/Avg Distance
- Unique Transmitters, Unique Receivers
- Network-wide Most Active Band/Mode

*Per-Band Sensors (11 bands × 5 metrics = 55 sensors):*
- Bands: 160m, 80m, 60m, 40m, 30m, 20m, 17m, 15m, 12m, 10m, 6m
- Metrics per band: Spots, Avg SNR, Max Distance, Unique Stations, Avg Power

*Health Sensors:*
- Feed Status (healthy/low_activity/stale)
- Feed Latency, Total Fetches, Fetch Errors

**WSPR-Specific Features**
- Mode tracking (WSPR-2, WSPR-15, FST4W-120/300/900/1800)
- Power levels in dBm with automatic Watts conversion
- Frequency drift tracking (Hz/min)

**Filtering Options**
- Distance filtering (min/max km)
- Band selection (multi-select)
- Callsign allow/block lists
- Country allow/block lists (DXCC codes)

**Dashboard Generator**
- CLI tool to generate customized Lovelace dashboards
- Template-based YAML generation
- Support for single or dual callsign comparison views
- Optional sections: global stats, per-band breakdown

**Documentation**
- Comprehensive wiki with Dashboard Examples, WSPR Data Guide, Troubleshooting
- Dashboard generator documentation
- Architecture diagrams

### Technical Details

- **Data Source**: WSPR.live ClickHouse database (2.7B+ spots)
- **Polling Model**: HTTP polling (150 second default interval)
- **Rate Limiting**: ~0.4 requests/minute (well under 20/min limit)
- **Data Latency**: 2-3 minutes from transmission to availability

### Comparison with pskr-ha-bridge

| Feature | pskr-ha-bridge | wspr-ha-bridge |
|---------|----------------|----------------|
| Data Source | mqtt.pskreporter.info | db1.wspr.live |
| Data Model | Push (MQTT subscription) | Pull (HTTP polling) |
| Latency | Sub-second | 2-3 minutes |
| Modes | FT8, FT4, CW, etc. | WSPR, FST4W |
| Extra Data | — | Power (dBm/W), drift |
| Deployment | HACS + Docker | HACS + Docker |
