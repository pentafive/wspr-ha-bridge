# Dashboard Examples

This directory provides tools and templates for creating Home Assistant dashboards for the WSPR integration.

## Dashboard Generator (Recommended)

The easiest way to create a dashboard is to use the generator:

### Command Line

```bash
# Single callsign
python3 generate_dashboard.py W1ABC

# Two callsigns (comparison view)
python3 generate_dashboard.py W1ABC K2DEF

# Save to file
python3 generate_dashboard.py W1ABC -o my-dashboard.yaml

# Options
python3 generate_dashboard.py W1ABC --no-global   # Without global network stats
python3 generate_dashboard.py W1ABC --no-weather  # Without space weather section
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
2. Copy the contents to Home Assistant's raw configuration editor
3. Save and enjoy

This complete example includes all sections: callsign stats, space weather, global network, band breakdown, and signal analysis.

## Directory Contents

```
dashboards/
├── generate_dashboard.py         # CLI dashboard generator
├── wspr-insights-complete.yaml   # Ready-to-use complete dashboard
├── README.md                     # This file
└── templates/                    # YAML templates (used by generator)
    ├── header.yaml
    ├── callsign-section.yaml
    ├── band-breakdown.yaml
    ├── weather-section.yaml
    ├── global-section.yaml
    └── comparison-section.yaml
```

## Entity Naming Patterns

| Sensor Type | Entity Pattern | Example |
|-------------|----------------|---------|
| Activity | `sensor.wspr_{call}_*` | `sensor.wspr_w1abc_total_spots` |
| Per-Band | `sensor.wspr_{call}_{band}_spots` | `sensor.wspr_w1abc_20m_spots` |
| Space Weather | `sensor.wspr_{call}_kp_index` | `sensor.wspr_w1abc_kp_index` |
| Global Stats | `sensor.wspr_{call}_global_spots_15m` | `sensor.wspr_w1abc_global_spots_15m` |

Replace `{call}` with your callsign in lowercase.

## Dashboard Sections

The generator creates these sections:

### Callsign Section
- Activity overview (total spots, unique stations)
- Propagation metrics (distance, SNR, DX ratio)
- Mode and power statistics
- 24-hour trend graphs

### Space Weather Section
- Kp Index (geomagnetic activity)
- Ap Index (daily geomagnetic activity)
- Sunspot count
- Kp trend graph with color thresholds

### Global Network Section
- Global spots (last 15 minutes)
- Max/average distances
- Unique transmitters and receivers

### Per-Band Breakdown
- Spot counts for each HF band (160m-6m)
- Band activity bar chart
- 24-hour band comparison trends

### Comparison Section (Two Callsigns)
- Side-by-side ApexCharts comparing:
  - Spot activity
  - SNR quality
  - Propagation score

## Required HACS Frontend Cards

Install from HACS > Frontend:

- **[Mushroom](https://github.com/piitaya/lovelace-mushroom)** - Modern entity cards and chips
- **[Mini Graph Card](https://github.com/kalkih/mini-graph-card)** - Trend charts with color thresholds
- **[ApexCharts Card](https://github.com/RomRider/apexcharts-card)** - Comparison charts

Basic entity cards work without any custom cards.

## Template Placeholders

The templates use these placeholders:

| Placeholder | Description | Example |
|-------------|-------------|---------|
| `${CALLSIGN}` | Uppercase callsign | W1ABC |
| `${CALL_LOWER}` | Lowercase callsign | w1abc |
| `${COLOR}` | Theme color for callsign | #1E88E5 |

## WSPR-Specific Features

Unlike PSKReporter dashboards, WSPR dashboards include:

- **Space Weather**: Kp/Ap indices and sunspot count for propagation forecasting
- **TX Power**: Power levels in both dBm and Watts
- **Mode Tracking**: WSPR-2, WSPR-15, and FST4W mode identification
- **Longer Time Windows**: WSPR's 2-minute transmission cycle means data updates every 150 seconds

## Modifying Templates

To customize the dashboard layout:

1. Edit files in `templates/`
2. Run the generator to test changes
3. Templates are referenced by the generator at runtime

## Example Output

Running `python3 generate_dashboard.py W1ABC` produces a complete Lovelace dashboard YAML with:

- Title card with callsign
- Mushroom entity cards for key metrics
- Mini-graph-cards for trends
- Gauge cards for DX ratio and propagation score
- Glance cards for band activity
- Space weather monitoring section
- Global network statistics

See `docs/wiki/Dashboard-Examples.md` for more card configurations and automations.
