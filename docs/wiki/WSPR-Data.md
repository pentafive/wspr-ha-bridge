# Understanding WSPR Data

This guide explains the data fields available from WSPR spots and how to interpret them for propagation analysis.

## What is WSPR?

**WSPR** (Weak Signal Propagation Reporter, pronounced "whisper") is a digital radio protocol designed to probe radio propagation paths using low-power transmissions.

### Key Characteristics

- Uses extremely low power (typically 0.5W to 5W)
- Transmits for exactly 110.6 seconds every 2 minutes
- Can be decoded at signal-to-noise ratios as low as -28 dB
- Uses 4-FSK modulation within a ~6 Hz bandwidth
- Ideal for antenna testing and propagation research

## Spot Data Fields

### Core Fields

| Field | Type | Description |
|-------|------|-------------|
| `tx_sign` | string | Transmitting station callsign |
| `rx_sign` | string | Receiving station callsign |
| `tx_loc` | string | Transmitter Maidenhead grid (4 or 6 char) |
| `rx_loc` | string | Receiver Maidenhead grid (4 or 6 char) |
| `time` | timestamp | UTC time of reception |

### Signal Quality

| Field | Type | Range | Description |
|-------|------|-------|-------------|
| `snr` | integer | -30 to +20 dB | Signal-to-noise ratio (2500 Hz reference) |
| `frequency` | float | varies | Dial frequency + audio offset (Hz) |
| `drift` | integer | -4 to +4 Hz/min | Frequency drift during transmission |

### Power & Distance

| Field | Type | Description |
|-------|------|-------------|
| `power` | integer | TX power in dBm |
| `distance` | integer | Path distance in kilometers |
| `band` | integer | Band in MHz (7, 14, 21, etc.) |
| `code` | integer | Mode code (1=WSPR-2, 3=FST4W, etc.) |

## Signal-to-Noise Ratio (SNR)

WSPR's SNR is measured in a 2500 Hz reference bandwidth.

### SNR Interpretation

| SNR Range | Quality | Notes |
|-----------|---------|-------|
| > 0 dB | Excellent | Strong signal, reliable decode |
| -10 to 0 dB | Good | Normal propagation |
| -20 to -10 dB | Fair | Marginal conditions |
| -28 to -20 dB | Weak | Near decode threshold |
| < -28 dB | No decode | Below WSPR sensitivity limit |

**Key insight:** WSPR can decode signals 10+ dB weaker than human ears can perceive. A -24 dB signal is completely inaudible but decodes reliably.

## Power Levels

WSPR power is reported in dBm (decibels relative to 1 milliwatt).

### Common Power Levels

| dBm | Watts | Typical Use |
|-----|-------|-------------|
| 0 | 1 mW | Lab/test equipment |
| 10 | 10 mW | QRPp experiments |
| 20 | 100 mW | QRP portable |
| 23 | 200 mW | Common WSPR setting |
| 27 | 500 mW | Popular choice |
| 30 | 1 W | Standard WSPR |
| 33 | 2 W | Moderate power |
| 37 | 5 W | Maximum recommended |

### Conversion Formula

The bridge converts dBm to Watts using:
```
Watts = 10^(dBm/10) / 1000
```

**Best practice:** Lower power provides more interesting propagation data. A -24 dB spot at 200 mW tells you more than +10 dB at 5W.

## WSPR Modes

WSPR.live tracks multiple WSPR variants via the `code` field:

| Code | Mode | Duration | Use Case |
|------|------|----------|----------|
| 1 | WSPR-2 | 110.6s | Standard WSPR (most common) |
| 2 | WSPR-15 | 15 min | Legacy long-duration mode |
| 3 | FST4W-120 | 120s | New mode, better weak signal |
| 4 | FST4W-300 | 300s | Very weak signal testing |
| 6 | FST4W-900 | 900s | Extreme weak signal |
| 8 | FST4W-1800 | 1800s | LF/MF propagation studies |

**Note:** FST4W modes are part of WSJT-X and offer improved performance on LF/MF bands.

## Frequency Drift

The drift field measures transmitter frequency stability in Hz per minute.

| Drift | Interpretation |
|-------|----------------|
| 0 Hz/min | Excellent stability (GPSDO, OCXO) |
| ±1 Hz/min | Good stability (TCXO) |
| ±2 Hz/min | Acceptable (crystal, temperature-controlled) |
| ±3-4 Hz/min | Poor stability (unstable oscillator) |

**Use case:** Drift data helps identify:
- Equipment quality issues
- Temperature effects on oscillators
- Doppler shift from ionospheric movement

## Band Frequencies

WSPR operates in specific frequency windows within amateur bands:

| Band | Dial Frequency | TX Window |
|------|----------------|-----------|
| 2200m | 136.0 kHz | 136.000 - 136.006 |
| 630m | 474.2 kHz | 474.200 - 474.206 |
| 160m | 1.836.6 MHz | 1.836.600 - 1.836.806 |
| 80m | 3.568.6 MHz | 3.568.600 - 3.568.806 |
| 60m | 5.287.2 MHz | 5.287.200 - 5.287.406 |
| 40m | 7.038.6 MHz | 7.038.600 - 7.038.806 |
| 30m | 10.138.7 MHz | 10.138.700 - 10.138.906 |
| 20m | 14.095.6 MHz | 14.095.600 - 14.095.806 |
| 17m | 18.104.6 MHz | 18.104.600 - 18.104.806 |
| 15m | 21.094.6 MHz | 21.094.600 - 21.094.806 |
| 12m | 24.924.6 MHz | 24.924.600 - 24.924.806 |
| 10m | 28.124.6 MHz | 28.124.600 - 28.124.806 |
| 6m | 50.293.0 MHz | 50.293.000 - 50.293.206 |
| 2m | 144.489.0 MHz | 144.489.000 - 144.489.206 |

## Space Weather Data

WSPR.live also provides space weather data that affects HF propagation.

### Kp Index

The Kp index measures geomagnetic activity on a 0-9 scale:

| Kp | Condition | HF Effect |
|----|-----------|-----------|
| 0-2 | Quiet | Normal propagation |
| 3-4 | Unsettled | Slightly degraded |
| 5 | Minor storm | Polar path absorption |
| 6-7 | Moderate storm | Significant degradation |
| 8-9 | Severe storm | HF blackouts possible |

### Ap Index

The Ap index is a daily average of geomagnetic activity:
- **< 10:** Quiet
- **10-20:** Unsettled
- **> 30:** Active/Disturbed

### Sunspot Count

The International Sunspot Number (ISN) correlates with solar activity:
- **Higher sunspots:** Better high-band propagation (10m, 12m, 15m)
- **Lower sunspots:** Better low-band propagation (40m, 80m, 160m)

## Direction Modes

### RX Mode
- **Question:** "Who heard my signal?"
- **Use case:** Evaluate your transmitter and antenna
- **Query:** `WHERE tx_sign = 'YOUR_CALL'`

### TX Mode
- **Question:** "Who can I hear?"
- **Use case:** Evaluate your receiver sensitivity
- **Query:** `WHERE rx_sign = 'YOUR_CALL'`

### Dual Mode
- Monitors both directions
- Creates statistics for each direction separately

## WSPR.live Database

wspr-ha-bridge queries the WSPR.live ClickHouse database:

- **2.7+ billion spots** from wsprnet.org history
- **Real-time updates** (2-3 minute delay)
- **SQL query interface** via HTTP
- **Rate limit:** 20 queries/minute (bridge uses ~0.4/min)
- **Tables:** `rx` (spots), `weather_kp_ap`, `weather_eisn`

### Query Optimization

The bridge uses efficient queries with:
- Time-based filtering (`time > now() - INTERVAL 5 MINUTE`)
- Single column in WHERE clause (tx_sign or rx_sign)
- No JOINs (as recommended by WSPR.live)

## Analysis Tips

### Antenna Performance
Compare your spots against a reference station at similar distance. Differences in SNR indicate relative antenna efficiency.

### Band Conditions
Track spot counts per band over time. Low spot counts on typically-active bands indicate poor propagation.

### Path Analysis
Group spots by distance to understand ionospheric skip zones. WSPR is excellent for gray-line propagation research.

### Seasonal Trends
WSPR data over weeks/months reveals:
- Seasonal propagation patterns
- Solar cycle effects
- Antenna degradation over time

### Power Efficiency
Compare SNR at different power levels. A 3 dB improvement in antenna gain equals doubling your power.

## External Resources

### Data Sources
- [WSPR.live](https://wspr.live) - Primary database, Grafana visualizations
- [WSPRnet.org](https://wsprnet.org) - Official WSPR network
- [wspr.rocks](https://wspr.rocks) - Enhanced visualization

### Software
- [WSJT-X](https://wsjt.sourceforge.io/) - Original WSPR software by K1JT
- [WSPRdaemon](https://www.wsprdaemon.org) - Multi-channel decoder
- [WSPR Watch](https://apps.apple.com/us/app/wspr-watch/id532487317) - iOS app

### Documentation
- [WSPR Protocol](https://wsjt.sourceforge.io/wspr/wspr-main.html) - Technical specification
- [Maidenhead Locator](https://en.wikipedia.org/wiki/Maidenhead_Locator_System) - Grid square system
