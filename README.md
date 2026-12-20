<p align="center">
  <img src="https://raw.githubusercontent.com/pentafive/wspr-ha-bridge/main/images/logo.png" alt="WSPR HA Bridge" width="400">
</p>

<p align="center">
  <a href="https://www.home-assistant.io/integrations/marketplace"><img src="https://img.shields.io/badge/Home%20Assistant-Marketplace-41BDF5.svg" alt="Home Assistant Marketplace"></a>
  <a href="https://github.com/pentafive/wspr-ha-bridge/releases"><img src="https://img.shields.io/github/v/release/pentafive/wspr-ha-bridge" alt="GitHub Release"></a>
  <a href="https://github.com/pentafive/wspr-ha-bridge/blob/main/LICENSE"><img src="https://img.shields.io/github/license/pentafive/wspr-ha-bridge" alt="License"></a>
  <a href="https://buymeacoffee.com/pentafive"><img src="https://img.shields.io/badge/Buy%20Me%20a%20Coffee-Support-yellow?logo=buymeacoffee" alt="Buy Me a Coffee"></a>
</p>

> Data sourced from [WSPRnet](https://wsprnet.org) via [WSPR.live](https://wspr.live). Both services are volunteer-maintained and free for the amateur radio community.

> **Disclaimer:** This project is independently developed and is not affiliated with, endorsed by, or connected to WSPRnet or WSPR.live.

Bridge WSPR (Weak Signal Propagation Reporter) spot data from [WSPR.live](https://wspr.live) to Home Assistant for monitoring amateur radio propagation conditions.

## Features

- **Real-time WSPR monitoring** - Track your WSPR transmissions and receptions
- **Dual deployment** - Native Home Assistant integration or Docker (external bridge)
- **Rich statistics** - Per-band metrics, distance stats, propagation scores
- **Global network stats** - Network-wide activity and max distances
- **Mode tracking** - WSPR-2, WSPR-15, and FST4W mode detection
- **Flexible filtering** - Filter by callsign, band, country, or distance
- **WSPR-specific data** - Includes power levels (dBm/Watts) and frequency drift (Hz/min)
- **Dashboard generator** - Create custom Lovelace dashboards for your callsign

## Installation

### Option A: Home Assistant Integration (Recommended)

Native Home Assistant integration with UI-based configuration.

<!-- ha-marketplace:exclude-start -->
Install it from the Home Assistant Marketplace:

1. Open **Settings → Marketplace** and select **Add from link**
2. Enter `https://github.com/pentafive/wspr-ha-bridge` and select **Add**
3. Open "WSPR HA Bridge" in the list and select **Install**
4. Restart Home Assistant if asked

On Home Assistant older than 2026.11, use HACS instead: add the same URL under **Custom repositories** as an Integration, install it, and restart.

Then set it up:
<!-- ha-marketplace:exclude-end -->

1. Go to Settings → Devices & Services → Add Integration
2. Search for "WSPR" and configure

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
        │  │ Integration │ Docker      │ │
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

| Feature | Integration | Docker Container |
|---------|------------------|------------------|
| Installation | Marketplace (or HACS) | docker compose |
| Configuration | Home Assistant UI | Environment variables |
| Updates | Offered in Home Assistant | Manual pull |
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

### Per-Band Sensors
- Spot count for each HF band (160m through 6m)
- Includes per-band SNR, distance, and power averages

## Data Source

This bridge uses the [WSPR.live](https://wspr.live) public ClickHouse database:
- **Database**: `https://db1.wspr.live/`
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
- `--no-bands` - Exclude per-band breakdown
- `-o FILE` - Save to file instead of stdout

Requires: mushroom cards, mini-graph-card, apexcharts-card (install from the Marketplace; HACS on older Home Assistant)

## Comparison with pskr-ha-bridge

| Feature | pskr-ha-bridge | wspr-ha-bridge |
|---------|----------------|----------------|
| Data Source | mqtt.pskreporter.info | db1.wspr.live |
| Data Model | Push (MQTT subscription) | Pull (HTTP polling) |
| Latency | Sub-second | 2-3 minutes |
| Modes | FT8, FT4, CW, etc. | WSPR, FST4W |
| Extra Data | — | Power (dBm/W), drift |
| Global Stats | Yes | Yes |
| Deployment | Integration + Docker | Integration + Docker |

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

## Support

If you find this integration useful:
- [Buy Me a Coffee](https://buymeacoffee.com/pentafive) — Support development of this and other HA integrations

### Data Sources

This integration uses data from the [WSPRnet](https://wsprnet.org) network, accessed through the [WSPR.live](https://wspr.live) community database. Both are volunteer-run services that are free for amateur radio operators.

## License

This project is licensed under the Apache License 2.0 - see the [LICENSE](LICENSE) file for details.

## Disclaimer

This project is independently developed and is not affiliated with, endorsed by, or connected to [WSPRnet](https://wsprnet.org) or [WSPR.live](https://wspr.live). WSPR spot data is sourced from the WSPR.live public database and originates from the WSPRnet network.

## Contributing

Contributions are welcome! Please read [CONTRIBUTING.md](CONTRIBUTING.md) for guidelines.
