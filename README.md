<p align="center">
  <img src="https://raw.githubusercontent.com/pentafive/wspr-ha-bridge/main/images/logo.png" alt="WSPR HA Bridge" width="400">
</p>

<p align="center">
  <a href="https://github.com/hacs/integration"><img src="https://img.shields.io/badge/HACS-Custom-41BDF5.svg" alt="HACS Custom"></a>
  <a href="https://github.com/pentafive/wspr-ha-bridge/releases"><img src="https://img.shields.io/github/v/release/pentafive/wspr-ha-bridge" alt="GitHub Release"></a>
  <a href="https://github.com/pentafive/wspr-ha-bridge/blob/main/LICENSE"><img src="https://img.shields.io/github/license/pentafive/wspr-ha-bridge" alt="License"></a>
</p>

Bridge WSPR (Weak Signal Propagation Reporter) spot data from [WSPR.live](https://wspr.live) to Home Assistant for monitoring amateur radio propagation conditions.

## Features

- **Real-time WSPR monitoring** - Track your WSPR transmissions and receptions
- **Dual deployment** - Install via HACS (native integration) or Docker (external bridge)
- **Rich statistics** - Per-band metrics, distance stats, propagation scores
- **Global network stats** - Network-wide activity and max distances
- **Space weather data** - Kp index, Ap index, and sunspot count from WSPR.live
- **Mode tracking** - WSPR-2, WSPR-15, and FST4W mode detection
- **Flexible filtering** - Filter by callsign, band, country, or distance
- **WSPR-specific data** - Includes power levels (dBm/Watts) and frequency drift (Hz/min)
- **Dashboard generator** - Create custom Lovelace dashboards for your callsign

## Installation

### Option A: HACS Integration (Recommended)

Native Home Assistant integration with UI-based configuration.

1. Open HACS in Home Assistant
2. Click the menu (⋮) → Custom repositories
3. Add `https://github.com/pentafive/wspr-ha-bridge` as Integration
4. Click Install
5. Restart Home Assistant
6. Go to Settings → Devices & Services → Add Integration → WSPR

### Option B: Docker Container

External bridge that publishes to Home Assistant via MQTT.

```bash
git clone https://github.com/pentafive/wspr-ha-bridge.git
cd wspr-ha-bridge
cp .env.example .env
# Edit .env with your callsign and MQTT broker
docker compose up -d
```

## Documentation

- **[Wiki Home](docs/wiki/Home.md)** - Overview and architecture
- **[WSPR Data Guide](docs/wiki/WSPR-Data.md)** - Understanding WSPR fields (SNR, power, drift)
- **[Dashboard Examples](docs/wiki/Dashboard-Examples.md)** - Home Assistant dashboard YAML
- **[Troubleshooting](docs/wiki/Troubleshooting.md)** - Common issues and solutions

## Architecture

```
                ┌──────────────────┐
                │   WSPR.live      │
                │ (ClickHouse DB)  │
                │  2.7B+ spots     │
                └────────┬─────────┘
                         │ HTTP Poll (150s)
                         ▼
        ┌────────────────────────────────┐
        │         wspr-ha-bridge         │
        │  ┌─────────────┬─────────────┐ │
        │  │ HACS        │ Docker      │ │
        │  │ Integration │ Container   │ │
        │  │ (native)    │ (MQTT)      │ │
        │  └─────────────┴─────────────┘ │
        └────────────────┬───────────────┘
                         │
                         ▼
                ┌──────────────────┐
                │  Home Assistant  │
                │  • Sensors       │
                │  • Dashboards    │
                │  • Automations   │
                └──────────────────┘
```

## Deployment Comparison

| Feature | HACS Integration | Docker Container |
|---------|------------------|------------------|
| Installation | HACS UI | docker compose |
| Configuration | Home Assistant UI | Environment variables |
| Updates | HACS automatic | Manual pull |
| Resource usage | Inside HA | Separate container |
| MQTT required | No | Yes |
| Best for | Most users | Separate hardware, advanced users |

## Direction Modes

- **RX Mode** (`rx`): Monitor who received your signal (you're transmitting)
- **TX Mode** (`tx`): Monitor who you received (you're receiving)
- **Dual Mode** (`dual`): Monitor both directions

## Sensors Created

### Statistics Sensors
- Total spots, Unique stations
- Most active band, Most active mode
- Distance (min/avg/max)
- SNR (min/avg/max)
- Average TX power (dBm and Watts)
- Spots per hour
- DX ratio, Propagation score
- Feed status (health monitoring)

### Global Network Sensors
- Global spots (last 15 min)
- Global max/avg distance
- Network-wide unique transmitters/receivers

### Space Weather Sensors
- Kp Index (geomagnetic activity)
- Ap Index (daily geomagnetic activity)
- Sunspot count

### Per-Band Sensors
- Spot count for each HF band (160m through 6m)
- Includes per-band SNR, distance, and power averages

## Data Source

This bridge uses the [WSPR.live](https://wspr.live) public ClickHouse database:
- **Database**: `http://db1.wspr.live/`
- **Data latency**: ~2-3 minutes from real-time
- **Rate limit**: 20 requests/minute (this bridge uses ~0.4 req/min)
- **Historical data**: 2.7+ billion spots

## Test Mode (Docker)

Verify WSPR.live connectivity without requiring MQTT:

```bash
export MY_CALLSIGN=W1ABC
export SCRIPT_DIRECTION=tx
python wspr-ha-bridge.py --test
```

## Dashboard Generator

Generate custom Lovelace dashboards for your callsign:

```bash
cd examples/dashboards
python generate_dashboard.py W1ABC -o my-dashboard.yaml
```

Options:
- `--no-global` - Exclude global network statistics
- `--no-weather` - Exclude space weather section
- `--no-bands` - Exclude per-band breakdown
- `-o FILE` - Save to file instead of stdout

Requires: mushroom cards, mini-graph-card, apexcharts-card (HACS Frontend)

## Comparison with pskr-ha-bridge

| Feature | pskr-ha-bridge | wspr-ha-bridge |
|---------|----------------|----------------|
| Data Source | mqtt.pskreporter.info | db1.wspr.live |
| Data Model | Push (MQTT subscription) | Pull (HTTP polling) |
| Latency | Sub-second | 2-3 minutes |
| Modes | FT8, FT4, CW, etc. | WSPR, FST4W |
| Extra Data | — | Power (dBm/W), drift |
| Space Weather | — | Kp, Ap, Sunspots |
| Global Stats | Yes | Yes |
| Deployment | HACS + Docker | HACS + Docker |

## WSPR Ecosystem

### Data Sources
- **[WSPR.live](https://wspr.live)** - Primary data source (2.7B+ spots, Grafana GUI)
- **[WSPRnet](https://wsprnet.org)** - Official WSPR network
- **[wspr.rocks](https://wspr.rocks)** - Enhanced visualization

### Analysis Tools
- **[WSPR Watch](https://apps.apple.com/us/app/wspr-watch/id532487317)** - iOS app
- **[DXplorer](https://dxplorer.net)** - Propagation analysis

### Software
- **[WSPRdaemon](https://www.wsprdaemon.org)** - Multi-channel decoder
- **[WSJT-X](https://wsjt.sourceforge.io/)** - Original WSPR software

### Related Bridges
- **[pskr-ha-bridge](https://github.com/pentafive/pskr-ha-bridge)** - PSKReporter bridge

## License

This project is licensed under the Apache License 2.0 - see the [LICENSE](LICENSE) file for details.

## Contributing

Contributions are welcome! Please read [CONTRIBUTING.md](CONTRIBUTING.md) for guidelines.
