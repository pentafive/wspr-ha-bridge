# Dashboard Examples

This directory provides tools and templates for creating Home Assistant dashboards for the WSPR integration.

## Dashboard Generator (Recommended)

The easiest way to create a dashboard is to use the generator:

### Command Line

```bash
# Single callsign - full dashboard with all 31 sensors
python3 generate_dashboard.py W1ABC

# Two callsigns (comparison view)
python3 generate_dashboard.py W1ABC K2DEF

# Save to file
python3 generate_dashboard.py W1ABC -o my-dashboard.yaml

# Options
python3 generate_dashboard.py W1ABC --no-global   # Without global network stats
python3 generate_dashboard.py W1ABC --no-bands    # Without per-band breakdown
```

### One-liner (curl)

```bash
curl -sL https://raw.githubusercontent.com/pentafive/wspr-ha-bridge/main/examples/dashboards/generate_dashboard.py | python3 - W1ABC
```

## Installing the Generated Dashboard

1. Copy the generated YAML
2. In Home Assistant: **Settings > Dashboards > Add Dashboard**
3. Create a new dashboard
4. Click the menu > **Edit Dashboard** > menu > **Raw configuration editor**
5. Paste the YAML and save

## Complete Example

For a ready-to-use dashboard, copy `wspr-insights-complete.yaml`:

1. Open the file and replace all instances of `w1abc` with your callsign (lowercase)
2. Replace `W1ABC` with your callsign (uppercase) for display headings
3. Copy the contents to Home Assistant's raw configuration editor
4. Save and enjoy

This complete example includes ALL 31 sensors available in v1.2.0:
- 20 main sensors (activity, SNR, distance, power, propagation, global)
- 11 per-band sensors (160m, 80m, 60m, 40m, 30m, 20m, 17m, 15m, 12m, 10m, 6m)

## Directory Contents

```
dashboards/
├── generate_dashboard.py             # CLI dashboard generator
├── wspr-insights-complete.yaml       # Ready-to-use complete dashboard (all 31 sensors)
├── README.md                         # This file
└── templates/                        # YAML templates (used by generator)
    ├── header.yaml                   # Dashboard title card
    ├── callsign-section.yaml         # Station stats with graphs
    ├── global-section.yaml           # Global network statistics
    ├── power-section.yaml            # TX Power (dBm and Watts)
    ├── band-breakdown.yaml           # All 11 bands with HF/Low split
    ├── signal-analysis-section.yaml  # SNR and distance analysis
    └── comparison-section.yaml       # Two-callsign comparison
```

## Entity Naming Patterns

| Sensor Type | Entity Pattern | Example |
|-------------|----------------|---------|
| Activity | `sensor.wspr_{call}_*` | `sensor.wspr_w1abc_total_spots` |
| Per-Band | `sensor.wspr_{call}_{band}_spots` | `sensor.wspr_w1abc_20m_spots` |
| Global Stats | `sensor.wspr_{call}_global_*` | `sensor.wspr_w1abc_global_spots_15m` |
| Power | `sensor.wspr_{call}_average_tx_power*` | `sensor.wspr_w1abc_average_tx_power_watts` |

Replace `{call}` with your callsign in lowercase.

## Available Sensors (31 Total)

### Main Sensors (20)

| Sensor | Description |
|--------|-------------|
| `total_spots` | Total WSPR spots received |
| `unique_stations` | Number of unique stations heard |
| `most_active_band` | Band with most activity |
| `most_active_mode` | Mode with most activity (WSPR-2, FST4W, etc.) |
| `spots_per_hour` | Calculated hourly spot rate |
| `spots_last_hour` | Actual spots in last 60 minutes |
| `max_distance` | Maximum distance achieved |
| `average_distance` | Average distance of spots |
| `average_snr` | Average signal-to-noise ratio |
| `min_snr` | Minimum SNR |
| `max_snr` | Maximum SNR |
| `average_tx_power` | Average transmit power (dBm) |
| `average_tx_power_watts` | Average transmit power (Watts) |
| `farthest_station` | Callsign of farthest station |
| `dx_ratio` | Percentage of long-distance contacts |
| `propagation_score` | Overall propagation quality score |
| `feed_status` | Health status (healthy/low_activity/stale) |
| `global_spots_15m` | Global WSPR network spots (15 min) |
| `global_max_distance` | Global network max distance |
| `global_avg_distance` | Global network average distance |

### Per-Band Sensors (11)

Each band has a `{band}_spots` sensor counting activity:

| Band | Frequency | Sensor |
|------|-----------|--------|
| 160m | 1.8 MHz | `sensor.wspr_{call}_160m_spots` |
| 80m | 3.5 MHz | `sensor.wspr_{call}_80m_spots` |
| 60m | 5.3 MHz | `sensor.wspr_{call}_60m_spots` |
| 40m | 7 MHz | `sensor.wspr_{call}_40m_spots` |
| 30m | 10 MHz | `sensor.wspr_{call}_30m_spots` |
| 20m | 14 MHz | `sensor.wspr_{call}_20m_spots` |
| 17m | 18 MHz | `sensor.wspr_{call}_17m_spots` |
| 15m | 21 MHz | `sensor.wspr_{call}_15m_spots` |
| 12m | 24 MHz | `sensor.wspr_{call}_12m_spots` |
| 10m | 28 MHz | `sensor.wspr_{call}_10m_spots` |
| 6m | 50 MHz | `sensor.wspr_{call}_6m_spots` |

## Dashboard Sections

The complete dashboard includes these sections:

### Station Section
- Activity overview (total spots, unique stations, spots/hour, spots last hour)
- Propagation metrics (propagation score, DX ratio)
- Farthest station display
- Feed status indicator
- 24-hour trend graphs for each metric

### Global Network Section
- Global spots (last 15 minutes)
- Global max/average distances
- 24-hour trend graphs

### TX Power Section
- Average power in dBm and Watts
- 24-hour power trend graph

### Band Breakdown Section
- HF Bands graph (20m, 40m, 30m, 17m, 15m, 12m, 10m)
- Low Bands graph (160m, 80m, 60m, 6m)
- All 11 bands in glance card format

### Signal Analysis Section
- SNR cards (min/avg/max)
- SNR range 24-hour graph
- Distance cards (avg/max)
- Distance 24-hour graph

### Comparison Section (Two Callsigns)
- Side-by-side ApexCharts comparing:
  - Spot activity
  - SNR quality
  - Propagation score

## Required HACS Frontend Cards

Install from HACS > Frontend:

- **[Mushroom](https://github.com/piitaya/lovelace-mushroom)** - Modern entity cards and chips
- **[Mini Graph Card](https://github.com/kalkih/mini-graph-card)** - Trend charts with color thresholds
- **[ApexCharts Card](https://github.com/RomRider/apexcharts-card)** - Comparison charts (optional)

Basic entity cards work without any custom cards.

## Template Placeholders

The templates use these placeholders:

| Placeholder | Description | Example |
|-------------|-------------|---------|
| `${CALLSIGN}` | Uppercase callsign | W1ABC |
| `${CALL_LOWER}` | Lowercase callsign | w1abc |
| `${COLOR}` | Theme color for callsign | #1E88E5 |

## WSPR-Specific Features

WSPR dashboards include:

- **TX Power**: Power levels in both dBm and Watts
- **Mode Tracking**: WSPR-2, WSPR-15, and FST4W mode identification
- **All 11 HF Bands**: Complete band coverage from 160m to 6m
- **Longer Time Windows**: WSPR's 2-minute transmission cycle means data updates every 150 seconds

**Note:** For space weather data (Kp index, sunspots), use a dedicated Home Assistant integration like [Space Weather](https://github.com/nagyrobi/home-assistant-custom-components-space-weather) which provides more reliable data.

## Modifying Templates

To customize the dashboard layout:

1. Edit files in `templates/`
2. Run the generator to test changes
3. Templates are referenced by the generator at runtime

## Example Output

Running `python3 generate_dashboard.py W1ABC` produces a complete Lovelace dashboard YAML with:

- Title card with callsign
- Mushroom entity cards for all 20 main metrics
- Mini-graph-cards for 24-hour trends
- Two band graphs (HF + Low bands)
- Glance card for all 11 bands
- Global network statistics
- TX Power section with dBm and Watts
- Signal analysis with SNR and distance graphs

See `docs/wiki/Dashboard-Examples.md` for more card configurations and automations.
