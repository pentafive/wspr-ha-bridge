# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [1.0.0] - 2026-01-25

### Added

**Dual Deployment Architecture**
- **HACS Integration** - Native Home Assistant custom component with ConfigFlow UI
- **Docker Container** - External bridge with MQTT publishing for advanced users

**95+ Sensors**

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

*Space Weather Sensors:*
- Kp Index (geomagnetic activity, 0-9 scale)
- Ap Index (daily geomagnetic activity)
- Sunspot Count (International Sunspot Number)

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
- Optional sections: global stats, space weather, per-band breakdown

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
| Space Weather | — | Kp, Ap, Sunspots |
| Deployment | HACS + Docker | HACS + Docker |
