"""Constants for WSPR HA Bridge integration."""

from typing import Final

DOMAIN: Final = "wspr"
VERSION: Final = "1.3.1"
ATTRIBUTION: Final = "Data sourced from WSPRnet via WSPR.live"

# Configuration keys
CONF_CALLSIGN: Final = "callsign"
CONF_DIRECTION: Final = "direction"
CONF_POLL_INTERVAL: Final = "poll_interval"
CONF_MIN_DISTANCE: Final = "min_distance"
CONF_MAX_DISTANCE: Final = "max_distance"
CONF_BAND_FILTER: Final = "band_filter"
CONF_CALLSIGN_ALLOW: Final = "callsign_allow"
CONF_CALLSIGN_BLOCK: Final = "callsign_block"
CONF_COUNTRY_ALLOW: Final = "country_allow"
CONF_COUNTRY_BLOCK: Final = "country_block"
CONF_ENABLE_GLOBAL_STATS: Final = "enable_global_stats"

# Direction options
DIRECTION_RX: Final = "rx"
DIRECTION_TX: Final = "tx"
DIRECTION_DUAL: Final = "dual"

# Defaults
DEFAULT_POLL_INTERVAL: Final = 150  # seconds (2.5 minutes)
DEFAULT_DIRECTION: Final = DIRECTION_RX
DEFAULT_STATS_WINDOW: Final = 900  # 15 minutes
DEFAULT_SPOT_TTL: Final = 3600  # 1 hour

# WSPR.live configuration
WSPR_LIVE_URL: Final = "https://db1.wspr.live/"
WSPR_QUERY_MINUTES: Final = 5  # Query last 5 minutes of spots

# Update interval for HA coordinator
UPDATE_INTERVAL: Final = 30  # seconds

# DX threshold for propagation metrics
DX_THRESHOLD_KM: Final = 5000

# WSPR band frequency (MHz) to name mapping
# Based on wspr.live documentation
WSPR_BAND_NAMES: Final = {
    -1: "LF",
    0: "MF",
    1: "160m",
    3: "80m",
    5: "60m",
    7: "40m",
    10: "30m",
    14: "20m",
    18: "17m",
    21: "15m",
    24: "12m",
    28: "10m",
    50: "6m",
    70: "4m",
    144: "2m",
    432: "70cm",
    1296: "23cm",
}

# WSPR mode code mapping: the wsprnet.org "code" in use since 2023-01-16,
# from the mode table at https://wspr.live
WSPR_MODE_NAMES: Final = {
    1: "WSPR-2",
    2: "WSPR-15",
    3: "FST4W-120",
    4: "FST4W-300",
    5: "FST4W-900",
    8: "FST4W-1800",
}

# HF bands for per-band statistics
HF_BANDS: Final = ["160m", "80m", "60m", "40m", "30m", "20m", "17m", "15m", "12m", "10m", "6m"]

# Health thresholds
FEED_HEALTHY_THRESHOLD: Final = 300  # 5 minutes (WSPR is slow)
FEED_STALE_THRESHOLD: Final = 600  # 10 minutes

# Default feature flags
DEFAULT_ENABLE_GLOBAL_STATS: Final = True
