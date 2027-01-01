#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
WSPR to Home Assistant MQTT Bridge

Fetches WSPR spot data from WSPR.live ClickHouse database and publishes
to Home Assistant via MQTT for monitoring amateur radio propagation.

Unlike PSKReporter which provides a push MQTT feed, WSPRnet data is only
available via HTTP polling from the WSPR.live database.
"""

import paho.mqtt.client as mqtt
import json
import time
import datetime
import os
import statistics
import threading
from collections import deque, defaultdict
import sys
import traceback
import re
import requests
import argparse

# --- Dependency Handling & Notes ---
try:
    from pyhamtools import LookupLib, Callinfo
    from pyhamtools.locator import calculate_distance, calculate_heading, locator_to_latlong
except ImportError as e:
    print(f"ERROR: Missing essential pyhamtools library or component: {e}")
    print("Please ensure pyhamtools is installed correctly in your environment:")
    print("  (Activate venv) pip install pyhamtools")
    sys.exit(1)

# ==============================================================================
# --- Configuration (loaded from environment variables) ---
# ==============================================================================

from config import (
    MY_CALLSIGN,
    DEBUG_MODE,
    WSPR_LIVE_URL,
    POLL_INTERVAL_SECONDS,
    HA_MQTT_BROKER,
    HA_MQTT_PORT,
    HA_MQTT_USER,
    HA_MQTT_PASS,
    SCRIPT_DIRECTION,
    STATS_INTERVAL_WINDOW_SECONDS,
    STATS_UPDATE_INTERVAL_SECONDS,
    ENABLE_SPOT_SENSORS,
    SPOT_FILTER_MIN_DISTANCE_KM,
    SPOT_ALLOW_CALLSIGNS,
    SPOT_FILTERED_CALLSIGNS,
    SPOT_ALLOW_COUNTRIES,
    SPOT_FILTERED_COUNTRIES,
    DEDUP_WINDOW_SECONDS,
    HA_DISCOVERY_PREFIX,
    HA_ENTITY_BASE,
)

# ==============================================================================
# --- Other Global Variables & Constants ---
# ==============================================================================
SCRIPT_VERSION = "1.3.3"
MAX_SPOT_HISTORY = 5000
HTTP_TIMEOUT_SECONDS = 30
HTTP_MAX_RETRIES = 3

# DXCC numbers pyhamtools gives stations in the air (998) and at sea (999)
NO_COUNTRY = {998, 999}

# --- State Variables ---
spot_session_stats = {}
all_spots_history = deque(maxlen=MAX_SPOT_HISTORY)
seen_spots = {}  # Deduplication cache: key -> expiry_time

# --- Initialization for PyHamtools Lookups ---
lookuplib = None
callinfo = None
pyhamtools_lookups_ok = False


def init_lookups():
    """Download the country file. Tried again before every poll until it works."""
    global lookuplib, callinfo, pyhamtools_lookups_ok
    if pyhamtools_lookups_ok:
        return
    try:
        print("INFO: Initializing pyhamtools lookups...")
        lookuplib = LookupLib(lookuptype="countryfile")
        callinfo = Callinfo(lookuplib)
        pyhamtools_lookups_ok = True
        print("INFO: PyHamtools lookups initialized.")
    except Exception as e:
        print(f"WARNING: Failed lookup init: {str(e) or type(e).__name__}. "
              "Countries are unknown until it works.")


init_lookups()


# --- Helper Functions ---
def lookup_country(callsign):
    """Return (DXCC number, country, continent) for a callsign, or three times None.

    The full callsign decides: EA8/DL1ABC is in the Canary Islands, not in Germany.
    """
    for call in (callsign, get_base_callsign(callsign)):
        try:
            info = callinfo.get_all(call)
            return info.get('adif'), info.get('country'), info.get('continent')
        except Exception:
            continue
    return None, None, None


def sanitize_for_mqtt(input_string):
    """Sanitize string for use in MQTT topics."""
    if not isinstance(input_string, str):
        return ""
    safe_str = input_string.replace('.', '-').replace('/', '-').replace('#', '-').replace('+', '-')
    safe_str = ''.join(c for c in safe_str if c.isalnum() or c in ['-', '_'])
    return safe_str.lower()


SAFE_MY_CALLSIGN = sanitize_for_mqtt(MY_CALLSIGN) if MY_CALLSIGN else ""
ALLOW_CALLS_UPPER = {c.upper() for c in SPOT_ALLOW_CALLSIGNS}
FILTERED_CALLS_UPPER = {c.upper() for c in SPOT_FILTERED_CALLSIGNS}


def country_filter(entries):
    """Normalise country filter entries: names in upper case, DXCC numbers without zeros."""
    return {str(int(e)) if e.isdecimal() else e.upper() for e in entries}


def other_country(sender, sender_adif, sender_country, receiver_adif, receiver_country):
    """Return the other station's DXCC number and country name, for the country filters.

    Your own station is one end of every spot. Counting it would make a filter on your
    own country match everything.
    """
    if sender.upper() == MY_CALLSIGN.upper():
        adif, country = receiver_adif, receiver_country
    else:
        adif, country = sender_adif, sender_country
    return {str(adif or ""), (country or "").upper()} - {""}


ALLOW_COUNTRIES_SET = country_filter(SPOT_ALLOW_COUNTRIES)
FILTERED_COUNTRIES_SET = country_filter(SPOT_FILTERED_COUNTRIES)


def get_base_callsign(full_callsign):
    """Extract base callsign from prefixed/suffixed callsign."""
    if not full_callsign or not isinstance(full_callsign, str):
        return None
    call = full_callsign.replace('.', '/')
    parts = call.split('/')
    if len(parts) == 1:
        return call
    if re.search(r'\d', parts[-1]) and len(parts[-1]) > 2:
        if len(parts) == 2 and re.fullmatch(r'[A-Z0-9]+', parts[0]):
            return parts[-1]
    return parts[0]


# WSPR band frequency (MHz) to amateur band name mapping
WSPR_BAND_NAMES = {
    -1: "LF",      # Unknown/LF
    0: "630m",     # MF 630m
    1: "2200m",    # LF 2200m
    3: "160m",     # 1.8 MHz
    5: "80m",      # 3.5 MHz
    7: "40m",      # 7 MHz
    10: "30m",     # 10.1 MHz
    13: "20m",     # 14 MHz (rounded down)
    14: "20m",     # 14 MHz
    18: "17m",     # 18 MHz
    21: "15m",     # 21 MHz
    24: "12m",     # 24 MHz
    28: "10m",     # 28 MHz
    50: "6m",      # 50 MHz
    70: "4m",      # 70 MHz
    144: "2m",     # 144 MHz
    430: "70cm",   # 430 MHz
    432: "70cm",   # 432 MHz
    1296: "23cm",  # 1296 MHz
    2301: "13cm",  # 2.3 GHz
    2400: "13cm",  # 2.4 GHz
}


def get_band_name(band_mhz):
    """Convert WSPR.live band frequency to human-readable band name."""
    if band_mhz is None:
        return None
    return WSPR_BAND_NAMES.get(band_mhz, f"{band_mhz}MHz")


# Device configuration for Home Assistant
DEVICE_NAME_SPOTS = f"WSPR Spots ({MY_CALLSIGN})" if MY_CALLSIGN else "WSPR Spots"
DEVICE_UNIQUE_ID_SPOTS = f"{HA_ENTITY_BASE}_spots_{SAFE_MY_CALLSIGN}" if SAFE_MY_CALLSIGN else f"{HA_ENTITY_BASE}_spots"
DEVICE_NAME_STATS_RX = f"WSPR Stats RX ({MY_CALLSIGN})" if MY_CALLSIGN else "WSPR Stats RX"
DEVICE_UNIQUE_ID_STATS_RX = f"{HA_ENTITY_BASE}_stats_rx_{SAFE_MY_CALLSIGN}" if SAFE_MY_CALLSIGN else f"{HA_ENTITY_BASE}_stats_rx"
DEVICE_NAME_STATS_TX = f"WSPR Stats TX ({MY_CALLSIGN})" if MY_CALLSIGN else "WSPR Stats TX"
DEVICE_UNIQUE_ID_STATS_TX = f"{HA_ENTITY_BASE}_stats_tx_{SAFE_MY_CALLSIGN}" if SAFE_MY_CALLSIGN else f"{HA_ENTITY_BASE}_stats_tx"


def get_spot_device_config():
    """Get device configuration for spot sensors."""
    return {
        "identifiers": [DEVICE_UNIQUE_ID_SPOTS],
        "name": DEVICE_NAME_SPOTS,
        "manufacturer": "WSPRnet.org / Python Script",
        "model": "WSPR.live HTTP Bridge",
        "sw_version": SCRIPT_VERSION
    }


def get_stats_device_config(direction):
    """Get device configuration for statistics sensors."""
    direction_clean = direction.lower()
    if direction_clean == "rx":
        return {
            "identifiers": [DEVICE_UNIQUE_ID_STATS_RX],
            "name": DEVICE_NAME_STATS_RX,
            "manufacturer": "WSPRnet.org / Python Script",
            "model": "WSPR Statistics Aggregator",
            "sw_version": SCRIPT_VERSION
        }
    elif direction_clean == "tx":
        return {
            "identifiers": [DEVICE_UNIQUE_ID_STATS_TX],
            "name": DEVICE_NAME_STATS_TX,
            "manufacturer": "WSPRnet.org / Python Script",
            "model": "WSPR Statistics Aggregator",
            "sw_version": SCRIPT_VERSION
        }
    else:
        print(f"WARNING: Invalid direction '{direction}'. Defaulting to RX stats device.")
        return get_stats_device_config("rx")


def km_to_miles(km):
    """Convert kilometers to miles."""
    km_val = km if isinstance(km, (int, float)) else 0
    return km_val * 0.621371


def safe_mean(data):
    """Calculate mean of numeric data, returning 0.0 for empty input."""
    numeric_data = [x for x in data if isinstance(x, (int, float))]
    return statistics.mean(numeric_data) if numeric_data else 0.0


def safe_min(data):
    """Get minimum of numeric data, returning None for empty input."""
    numeric_data = [x for x in data if isinstance(x, (int, float))]
    return min(numeric_data) if numeric_data else None


def safe_max(data):
    """Get maximum of numeric data, returning None for empty input."""
    numeric_data = [x for x in data if isinstance(x, (int, float))]
    return max(numeric_data) if numeric_data else None


def publish_mqtt(client, topic, payload, retain=False, qos=0):
    """Publish message to MQTT with error handling."""
    if not client or not client.is_connected():
        if DEBUG_MODE:
            print(f"DEBUG: MQTT client not connected. Skip publish to {topic}")
        return False
    try:
        payload_to_send = "" if payload is None else str(payload)
        if DEBUG_MODE:
            print(f"DEBUG: MQTT Publish -> Topic: {topic}")
            payload_info = f"Type: {type(payload_to_send)}, Length: {len(payload_to_send)}" if payload_to_send else "EMPTY Payload"
            print(f"DEBUG: MQTT Publish -> {payload_info}, QoS: {qos}, Retain: {retain}")
        result, mid = client.publish(topic, payload=payload_to_send, qos=qos, retain=retain)
        if result == mqtt.MQTT_ERR_SUCCESS:
            return True
        else:
            print(f"ERROR: Failed to publish to {topic}. Result code: {result}")
            return False
    except Exception as e:
        print(f"ERROR: Unexpected error publishing to {topic}: {e}")
        return False


# ==============================================================================
# --- WSPR.live Data Fetching ---
# ==============================================================================

def fetch_wspr_spots(callsign, direction, since_minutes=5):
    """
    Fetch WSPR spots from WSPR.live ClickHouse database.

    Args:
        callsign: The callsign to query for
        direction: 'rx' (who heard this callsign) or 'tx' (who this callsign heard)
        since_minutes: How many minutes back to query

    Returns:
        List of spot dictionaries or empty list on error
    """
    # Build the SQL query
    if direction == 'rx':
        # RX mode: We are the transmitter, find who received us
        where_clause = f"tx_sign = '{callsign}'"
    else:
        # TX mode: We are the receiver, find who we heard
        where_clause = f"rx_sign = '{callsign}'"

    query = f"""
        SELECT
            tx_sign, rx_sign, tx_loc, rx_loc, snr, power,
            frequency, drift, distance, band, time
        FROM rx
        WHERE {where_clause}
          AND time > now() - INTERVAL {since_minutes} MINUTE
        ORDER BY time DESC
        FORMAT JSON
    """

    params = {'query': query.strip()}
    url = WSPR_LIVE_URL

    if DEBUG_MODE:
        print(f"DEBUG: Fetching WSPR spots from {url}")
        print(f"DEBUG: Query: {query.strip()[:100]}...")

    last_error = None
    for attempt in range(HTTP_MAX_RETRIES):
        try:
            response = requests.get(
                url,
                params=params,
                timeout=HTTP_TIMEOUT_SECONDS
            )
            response.raise_for_status()

            data = response.json()
            spots = data.get('data', [])

            if DEBUG_MODE:
                print(f"DEBUG: Fetched {len(spots)} spots from WSPR.live")

            return spots

        except requests.exceptions.Timeout:
            last_error = f"Request timed out after {HTTP_TIMEOUT_SECONDS}s"
            if attempt < HTTP_MAX_RETRIES - 1:
                wait_time = 2 ** attempt  # Exponential backoff: 1s, 2s, 4s
                print(f"WARNING: WSPR.live timeout (attempt {attempt + 1}/{HTTP_MAX_RETRIES}), retrying in {wait_time}s...")
                time.sleep(wait_time)
        except requests.exceptions.RequestException as e:
            last_error = str(e)
            if attempt < HTTP_MAX_RETRIES - 1:
                wait_time = 2 ** attempt
                print(f"WARNING: WSPR.live request failed (attempt {attempt + 1}/{HTTP_MAX_RETRIES}): {e}, retrying in {wait_time}s...")
                time.sleep(wait_time)
        except json.JSONDecodeError as e:
            # JSON parse errors are not transient, don't retry
            print(f"ERROR: Failed to parse WSPR.live response: {e}")
            return []

    print(f"ERROR: Failed to fetch from WSPR.live after {HTTP_MAX_RETRIES} attempts: {last_error}")
    return []


def is_duplicate(spot):
    """
    Check if a spot has already been processed.
    Uses a time-based expiry to clean old entries.

    Args:
        spot: Dictionary with spot data

    Returns:
        True if duplicate, False if new spot
    """
    global seen_spots

    # Create unique key from timestamp and callsigns
    key = (spot.get('time'), spot.get('tx_sign'), spot.get('rx_sign'))

    current_time = time.time()

    # Clean expired entries
    expired_keys = [k for k, expiry in seen_spots.items() if expiry < current_time]
    for k in expired_keys:
        del seen_spots[k]

    # Check if we've seen this spot
    if key in seen_spots:
        return True

    # Mark as seen with expiry time
    seen_spots[key] = current_time + DEDUP_WINDOW_SECONDS
    return False


# ==============================================================================
# --- Discovery Publishing Functions ---
# ==============================================================================

def publish_spot_discovery(client, sender_call, receiver_call):
    """Publish Home Assistant MQTT discovery for a spot sensor."""
    safe_sender = sanitize_for_mqtt(sender_call)
    safe_receiver = sanitize_for_mqtt(receiver_call)
    if not safe_sender or not safe_receiver:
        return

    unique_id = f"{HA_ENTITY_BASE}_spots_{safe_sender}_{safe_receiver}"
    base_topic = f"{HA_ENTITY_BASE}/spots/{safe_sender}/{safe_receiver}"
    config_topic = f"{HA_DISCOVERY_PREFIX}/sensor/{unique_id}/config"
    name = f"{sender_call} -> {receiver_call}"

    payload = {
        "name": name,
        "state_topic": f"{base_topic}/state",
        "json_attributes_topic": f"{base_topic}/attributes",
        "unique_id": unique_id,
        "icon": "mdi:radio-tower",
        "unit_of_measurement": "dB",
        "device_class": "signal_strength",
        "value_template": "{{ value }}",
        "device": get_spot_device_config()
    }

    if DEBUG_MODE:
        print(f"DEBUG: Publishing Spot Discovery for {name} (ID: {unique_id})")
    publish_mqtt(client, config_topic, json.dumps(payload), retain=True, qos=0)


def publish_stat_discovery(client, direction, metric, unit="", icon="", state_class=None, device_class=None, band=None, extra_attrs=None):
    """Publish Home Assistant MQTT discovery for a statistics sensor."""
    if not isinstance(metric, str):
        print(f"ERROR: Invalid metric type '{type(metric)}' for discovery. Skipping.")
        return
    if not SAFE_MY_CALLSIGN:
        print("ERROR: Cannot publish stat discovery, MY_CALLSIGN not set.")
        return

    safe_band = sanitize_for_mqtt(band) if band else None
    safe_metric = sanitize_for_mqtt(metric)
    period_minutes = STATS_INTERVAL_WINDOW_SECONDS // 60

    name_parts = []
    topic_parts = [HA_ENTITY_BASE, "stats", direction, SAFE_MY_CALLSIGN]
    id_parts = list(topic_parts)

    if band:
        name_parts.append(band)
        topic_parts.append(safe_band)
        id_parts.append(safe_band)

    # WSPR is single-mode, so no mode filtering needed
    metric_name_pretty = metric.replace('_', ' ').title()
    if metric == "unique_senders":
        metric_name_pretty = "Unique Senders"
    elif metric == "unique_receivers":
        metric_name_pretty = "Unique Receivers"
    elif metric == "unique_countries":
        metric_name_pretty = "Unique Countries"
    elif metric == "total_unique_countries":
        metric_name_pretty = "Total Unique Countries"
    elif metric == "total_spots":
        metric_name_pretty = "Total Spots"
    elif metric == "total_unique_stations":
        metric_name_pretty = f"Total Unique {'Senders' if direction == 'rx' else 'Receivers'}"
    elif metric == "avg_dist":
        metric_name_pretty = "Avg Dist"
    elif metric == "min_dist":
        metric_name_pretty = "Min Dist"
    elif metric == "max_dist":
        metric_name_pretty = "Max Dist"
    elif metric == "avg_power":
        metric_name_pretty = "Avg Power"

    name_parts.append(f"{metric_name_pretty}")
    id_parts.append(safe_metric)
    topic_parts.append(safe_metric)

    unique_id = "_".join(id_parts)
    base_topic = "/".join(topic_parts)
    name = " ".join(name_parts)
    config_topic = f"{HA_DISCOVERY_PREFIX}/sensor/{unique_id}/config"

    payload = {
        "name": name,
        "state_topic": f"{base_topic}/state",
        "unique_id": unique_id,
        "device": get_stats_device_config(direction)
    }
    if unit:
        payload["unit_of_measurement"] = unit
    if icon:
        payload["icon"] = icon
    if state_class:
        payload["state_class"] = state_class
    if device_class:
        payload["device_class"] = device_class
    payload["attributes"] = {
        "direction": direction.upper(),
        "metric": metric,
        "measurement_period_minutes": period_minutes
    }
    if band:
        payload["attributes"]["band"] = band
    if extra_attrs:
        payload["attributes"].update(extra_attrs)

    if DEBUG_MODE:
        print(f"DEBUG: Publishing Stat Discovery for {name} (ID: {unique_id})")
    publish_mqtt(client, config_topic, json.dumps(payload), retain=True, qos=0)


def publish_most_active_discovery(client, direction, metric_type):
    """Publish discovery for most active band sensor."""
    if not SAFE_MY_CALLSIGN:
        return
    metric = f"most_active_{metric_type}"
    safe_metric = sanitize_for_mqtt(metric)
    unique_id = f"{HA_ENTITY_BASE}_stats_{direction}_{SAFE_MY_CALLSIGN}_{safe_metric}"
    base_topic = f"{HA_ENTITY_BASE}/stats/{direction}/{SAFE_MY_CALLSIGN}/{safe_metric}"
    config_topic = f"{HA_DISCOVERY_PREFIX}/sensor/{unique_id}/config"
    attributes_topic = f"{base_topic}/attributes"
    period_minutes = STATS_INTERVAL_WINDOW_SECONDS // 60
    name = f"Most Active {metric_type.capitalize()}"
    icon = "mdi:chart-bar"

    payload = {
        "name": name,
        "state_topic": f"{base_topic}/state",
        "unique_id": unique_id,
        "icon": icon,
        "json_attributes_topic": attributes_topic,
        "device": get_stats_device_config(direction),
        "attributes": {
            "direction": direction.upper(),
            "metric": metric,
            "measurement_period_minutes": period_minutes
        }
    }

    if DEBUG_MODE:
        print(f"DEBUG: Publishing Most Active Discovery for {name} (ID: {unique_id})")
    publish_mqtt(client, config_topic, json.dumps(payload), retain=True, qos=0)


def publish_global_country_discovery(client, direction):
    """Publish discovery for global country count sensor."""
    publish_stat_discovery(
        client=client,
        direction=direction,
        metric="total_unique_countries",
        unit="countries",
        icon="mdi:map-marker-multiple",
        state_class="measurement"
    )


# ==============================================================================
# --- State Update Publishing Functions ---
# ==============================================================================

def publish_spot_update(client, sender_call, receiver_call, current_snr, attributes_payload):
    """Publish spot sensor state and attributes."""
    safe_sender = sanitize_for_mqtt(sender_call)
    safe_receiver = sanitize_for_mqtt(receiver_call)
    if not safe_sender or not safe_receiver:
        return

    base_topic = f"{HA_ENTITY_BASE}/spots/{safe_sender}/{safe_receiver}"
    state_topic = f"{base_topic}/state"
    attributes_topic = f"{base_topic}/attributes"

    if DEBUG_MODE:
        print(f"DEBUG: Updating spot state for {sender_call}->{receiver_call}: {current_snr}")
    publish_mqtt(client, state_topic, current_snr, qos=1)

    try:
        attributes_payload_clean = {k: v for k, v in attributes_payload.items() if v is not None}
        json_attributes = json.dumps(attributes_payload_clean)
        if DEBUG_MODE:
            print(f"DEBUG: Updating spot attributes for {sender_call}->{receiver_call}")
        publish_mqtt(client, attributes_topic, json_attributes, qos=0)
    except Exception as e:
        print(f"ERROR: publishing spot attributes for {sender_call}->{receiver_call}: {e}")


def publish_stat_update(client, direction, metric, value, band=None):
    """Publish statistics sensor state update."""
    safe_band = sanitize_for_mqtt(band) if band else None
    safe_metric = sanitize_for_mqtt(metric)
    if not SAFE_MY_CALLSIGN:
        return

    topic_parts = [HA_ENTITY_BASE, "stats", direction, SAFE_MY_CALLSIGN]
    if band:
        topic_parts.append(safe_band)
    topic_parts.append(safe_metric)
    state_topic = "/".join(topic_parts) + "/state"

    if DEBUG_MODE:
        print(f"DEBUG: Updating stat state: {state_topic} = {value}")
    publish_mqtt(client, state_topic, value if value is not None else 0, qos=0)


def publish_most_active_sensor(client, direction, metric_type, state_value, count_value):
    """Publish most active band/mode sensor state."""
    if not SAFE_MY_CALLSIGN:
        return
    metric = f"most_active_{metric_type}"
    safe_metric = sanitize_for_mqtt(metric)
    base_topic = f"{HA_ENTITY_BASE}/stats/{direction}/{SAFE_MY_CALLSIGN}/{safe_metric}"
    state_topic = f"{base_topic}/state"
    attributes_topic = f"{base_topic}/attributes"

    state_to_publish = state_value if state_value else "None"
    attributes_payload = {"spot_count": count_value if count_value is not None else 0}

    if DEBUG_MODE:
        print(f"DEBUG: Updating Most Active {metric_type.capitalize()} state: {state_topic} = {state_to_publish}")
        print(f"DEBUG: Updating Most Active {metric_type.capitalize()} attributes: {attributes_topic} = {attributes_payload}")
    publish_mqtt(client, state_topic, state_to_publish, qos=0)
    publish_mqtt(client, attributes_topic, json.dumps(attributes_payload), qos=0)


# ==============================================================================
# --- Periodic Stats Calculation Task ---
# ==============================================================================

state_lock = threading.Lock()
stats_timer = None
poll_timer = None
stop_event = threading.Event()


def update_band_stats_task():
    """Calculate and publish interval-based statistics. Runs periodically."""
    global stats_timer

    if stop_event.is_set():
        return
    if not SAFE_MY_CALLSIGN:
        print("ERROR: Cannot run stats update without MY_CALLSIGN set.")
        return

    current_time = time.time()
    interval_cutoff_time = current_time - STATS_INTERVAL_WINDOW_SECONDS

    with state_lock:
        history_snapshot = list(all_spots_history)

    spots_in_interval = [spot for spot in history_snapshot if spot[0] >= interval_cutoff_time]
    if DEBUG_MODE:
        print(f"DEBUG: Found {len(spots_in_interval)} spots in the {STATS_INTERVAL_WINDOW_SECONDS}s interval for stats calculation.")

    directions_to_process = []
    if SCRIPT_DIRECTION.lower() in ["rx", "dual"]:
        directions_to_process.append("rx")
    if SCRIPT_DIRECTION.lower() in ["tx", "dual"]:
        directions_to_process.append("tx")

    if not directions_to_process:
        print("ERROR: Invalid SCRIPT_DIRECTION.")
        return

    for direction in directions_to_process:
        if direction == "rx":
            # RX: We are transmitter, others received us
            dir_spots_interval = [s for s in spots_in_interval if s[4] == MY_CALLSIGN]
            _ = 5  # receiver callsign index (used in aggregator loop below)
            unique_station_metric = "unique_receivers"
        else:
            # TX: We are receiver, we heard others
            dir_spots_interval = [s for s in spots_in_interval if s[5] == MY_CALLSIGN]
            _ = 4  # sender callsign index (used in aggregator loop below)
            unique_station_metric = "unique_senders"

        if DEBUG_MODE:
            print(f"DEBUG: [{direction.upper()}] Processing {len(dir_spots_interval)} spots for this direction.")

        # Aggregators
        agg_band = defaultdict(lambda: {'distances': [], 'snrs': [], 'powers': [], 'stations': set()})
        agg_band_counts = defaultdict(int)
        band_adif_codes = defaultdict(set)
        global_adif_codes = set()
        global_stations = set()
        global_distances = []
        global_snrs = []
        global_powers = []

        # Aggregate data
        # Tuple format: (ts, band, dist, snr, sender, receiver, power, drift, s_adif, r_adif)
        for ts, band, dist, snr, sender, receiver, power, drift, s_adif, r_adif in dir_spots_interval:
            if not band:
                continue

            stats_band = agg_band[band]
            agg_band_counts[band] += 1

            if dist is not None and dist > 0:
                stats_band['distances'].append(dist)
                global_distances.append(dist)
            if snr is not None:
                stats_band['snrs'].append(snr)
                global_snrs.append(snr)
            if power is not None:
                stats_band['powers'].append(power)
                global_powers.append(power)

            station = receiver if direction == 'rx' else sender
            stats_band['stations'].add(station)
            global_stations.add(station)

            adif_code = r_adif if direction == 'rx' else s_adif
            if adif_code and adif_code not in NO_COUNTRY:
                global_adif_codes.add(adif_code)
                band_adif_codes[band].add(adif_code)

        # Calculate Final Statistics
        global_total_spots = len(dir_spots_interval)
        global_total_unique_stations = len(global_stations)
        global_total_unique_countries = len(global_adif_codes)
        global_min_dist = safe_min(global_distances)
        global_avg_dist = safe_mean(global_distances)
        global_max_dist = safe_max(global_distances)
        global_min_snr = safe_min(global_snrs)
        global_avg_snr = safe_mean(global_snrs)
        global_max_snr = safe_max(global_snrs)
        global_avg_power = safe_mean(global_powers)

        counts_per_band = dict(agg_band_counts)
        most_active_band = max(counts_per_band, key=counts_per_band.get) if counts_per_band else None
        most_active_band_count = counts_per_band.get(most_active_band, 0)

        # --- Publish Global Stats ---
        if ha_client.is_connected():
            # Publish discovery first
            publish_global_country_discovery(ha_client, direction)
            publish_stat_discovery(ha_client, direction=direction, metric="total_spots", unit="spots", icon="mdi:counter", state_class="measurement")
            time.sleep(0.05)
            publish_stat_discovery(ha_client, direction=direction, metric=f"total_{unique_station_metric}", unit="stations", icon="mdi:account-multiple", state_class="measurement")
            time.sleep(0.05)
            publish_stat_discovery(ha_client, direction=direction, metric="total_min_dist", unit="km", icon="mdi:arrow-collapse-right", state_class="measurement", device_class="distance")
            time.sleep(0.05)
            publish_stat_discovery(ha_client, direction=direction, metric="total_avg_dist", unit="km", icon="mdi:map-marker-distance", state_class="measurement", device_class="distance")
            time.sleep(0.05)
            publish_stat_discovery(ha_client, direction=direction, metric="total_max_dist", unit="km", icon="mdi:arrow-expand-left", state_class="measurement", device_class="distance")
            time.sleep(0.05)
            publish_stat_discovery(ha_client, direction=direction, metric="total_min_snr", unit="dB", icon="mdi:signal-cellular-1", state_class="measurement", device_class="signal_strength")
            time.sleep(0.05)
            publish_stat_discovery(ha_client, direction=direction, metric="total_avg_snr", unit="dB", icon="mdi:signal", state_class="measurement", device_class="signal_strength")
            time.sleep(0.05)
            publish_stat_discovery(ha_client, direction=direction, metric="total_max_snr", unit="dB", icon="mdi:signal-cellular-3", state_class="measurement", device_class="signal_strength")
            time.sleep(0.05)
            publish_stat_discovery(ha_client, direction=direction, metric="total_avg_power", unit="dBm", icon="mdi:flash", state_class="measurement")
            time.sleep(0.05)
            publish_stat_discovery(ha_client, direction=direction, metric="active_bands", unit="bands", icon="mdi:chart-bell-curve", state_class="measurement")
            time.sleep(0.05)
            publish_most_active_discovery(ha_client, direction, "band")
            time.sleep(0.05)

            # Publish updates for globals
            publish_stat_update(ha_client, direction=direction, metric="total_unique_countries", value=global_total_unique_countries)
            publish_stat_update(ha_client, direction=direction, metric="total_spots", value=global_total_spots)
            publish_stat_update(ha_client, direction=direction, metric=f"total_{unique_station_metric}", value=global_total_unique_stations)
            publish_stat_update(ha_client, direction=direction, metric="total_min_dist", value=round(global_min_dist, 1) if global_min_dist is not None else None)
            publish_stat_update(ha_client, direction=direction, metric="total_avg_dist", value=round(global_avg_dist, 1))
            publish_stat_update(ha_client, direction=direction, metric="total_max_dist", value=round(global_max_dist, 1) if global_max_dist is not None else None)
            publish_stat_update(ha_client, direction=direction, metric="total_min_snr", value=global_min_snr)
            publish_stat_update(ha_client, direction=direction, metric="total_avg_snr", value=round(global_avg_snr, 1))
            publish_stat_update(ha_client, direction=direction, metric="total_max_snr", value=global_max_snr)
            publish_stat_update(ha_client, direction=direction, metric="total_avg_power", value=round(global_avg_power, 1))
            publish_stat_update(ha_client, direction=direction, metric="active_bands", value=len(counts_per_band))
            publish_most_active_sensor(ha_client, direction, "band", most_active_band, most_active_band_count)

        if not ha_client.is_connected():
            continue

        # Process and Publish Per-Band Stats
        active_bands_this_direction = set(agg_band.keys()) | set(agg_band_counts.keys()) | set(band_adif_codes.keys())
        for band in active_bands_this_direction:
            band_stats = agg_band[band]
            band_unique_country_count = len(band_adif_codes[band])
            spot_count = agg_band_counts[band]
            avg_dist = safe_mean(band_stats['distances'])
            avg_snr = safe_mean(band_stats['snrs'])
            avg_power = safe_mean(band_stats['powers'])
            unique_stations = len(band_stats['stations'])

            # Publish Discovery
            publish_stat_discovery(ha_client, direction=direction, metric="unique_countries", unit="countries", icon="mdi:map-marker", state_class="measurement", band=band)
            time.sleep(0.05)
            publish_stat_discovery(ha_client, direction=direction, metric="count", unit="spots", icon="mdi:counter", state_class="measurement", band=band)
            time.sleep(0.05)
            publish_stat_discovery(ha_client, direction=direction, metric="avg_dist", unit="km", icon="mdi:map-marker-distance", state_class="measurement", device_class="distance", band=band)
            time.sleep(0.05)
            publish_stat_discovery(ha_client, direction=direction, metric="avg_snr", unit="dB", icon="mdi:signal", state_class="measurement", device_class="signal_strength", band=band)
            time.sleep(0.05)
            publish_stat_discovery(ha_client, direction=direction, metric="avg_power", unit="dBm", icon="mdi:flash", state_class="measurement", band=band)
            time.sleep(0.05)
            publish_stat_discovery(ha_client, direction=direction, metric=unique_station_metric, unit="stations", icon="mdi:account-multiple", state_class="measurement", band=band)
            time.sleep(0.05)

            # Publish Updates
            publish_stat_update(ha_client, direction=direction, metric="unique_countries", value=band_unique_country_count, band=band)
            publish_stat_update(ha_client, direction=direction, metric="count", value=spot_count, band=band)
            publish_stat_update(ha_client, direction=direction, metric="avg_dist", value=round(avg_dist, 1), band=band)
            publish_stat_update(ha_client, direction=direction, metric="avg_snr", value=round(avg_snr, 1), band=band)
            publish_stat_update(ha_client, direction=direction, metric="avg_power", value=round(avg_power, 1), band=band)
            publish_stat_update(ha_client, direction=direction, metric=unique_station_metric, value=unique_stations, band=band)

    # Schedule the next update
    if not stop_event.is_set():
        stats_timer = threading.Timer(STATS_UPDATE_INTERVAL_SECONDS, update_band_stats_task)
        stats_timer.daemon = True
        stats_timer.start()


# ==============================================================================
# --- Spot Processing ---
# ==============================================================================

def process_spot(spot, direction):
    """
    Process a single WSPR spot and publish to Home Assistant.

    Args:
        spot: Dictionary with spot data from WSPR.live
        direction: 'rx' or 'tx' indicating the mode
    """
    try:
        # Extract fields from WSPR.live response
        sender_call_orig = spot.get("tx_sign")
        receiver_call_orig = spot.get("rx_sign")
        raw_sender_loc = spot.get("tx_loc")
        raw_receiver_loc = spot.get("rx_loc")
        snr = spot.get("snr")
        power = spot.get("power")  # WSPR-specific: TX power in dBm
        drift = spot.get("drift")  # WSPR-specific: frequency drift
        frequency = spot.get("frequency")
        band_mhz = spot.get("band")  # Raw band in MHz from WSPR.live
        band = get_band_name(band_mhz)  # Convert to human-readable name (e.g., "40m")
        distance = spot.get("distance")  # Pre-calculated by WSPR.live

        # Parse timestamp - WSPR.live returns "YYYY-MM-DD HH:MM:SS" in UTC
        timestamp_str = spot.get("time")
        if timestamp_str:
            try:
                if isinstance(timestamp_str, str):
                    # WSPR.live format: "2026-01-25 03:28:00" (UTC, no timezone)
                    # Replace space with T for fromisoformat, add UTC timezone
                    ts_normalized = timestamp_str.replace(' ', 'T')
                    if 'Z' not in ts_normalized and '+' not in ts_normalized:
                        ts_normalized += '+00:00'
                    else:
                        ts_normalized = ts_normalized.replace('Z', '+00:00')
                    dt = datetime.datetime.fromisoformat(ts_normalized)
                    timestamp_unix = dt.timestamp()
                else:
                    timestamp_unix = float(timestamp_str)
            except (ValueError, TypeError) as e:
                if DEBUG_MODE:
                    print(f"DEBUG: Failed to parse timestamp '{timestamp_str}': {e}")
                timestamp_unix = time.time()
        else:
            timestamp_unix = time.time()

        # Validate required fields
        if not all([sender_call_orig, receiver_call_orig, isinstance(snr, (int, float)), band]):
            if DEBUG_MODE:
                print("DEBUG: Skipping spot with missing required fields")
            return

        # Determine spot direction based on callsign
        is_rx_spot = (sender_call_orig == MY_CALLSIGN)  # We transmitted, they received
        _ = (receiver_call_orig == MY_CALLSIGN)  # is_tx_spot: They transmitted, we received

        # Geo calculations
        dist_km = distance  # WSPR.live provides distance
        bearing = None

        sender_loc_for_calc = raw_sender_loc[:6] if raw_sender_loc and len(raw_sender_loc) >= 4 else None
        receiver_loc_for_calc = raw_receiver_loc[:6] if raw_receiver_loc and len(raw_receiver_loc) >= 4 else None

        # Calculate bearing if we have both locators
        if sender_loc_for_calc and receiver_loc_for_calc:
            try:
                my_loc = sender_loc_for_calc if is_rx_spot else receiver_loc_for_calc
                other_loc = receiver_loc_for_calc if is_rx_spot else sender_loc_for_calc
                bearing = calculate_heading(my_loc, other_loc)
                # Use our calculation if WSPR.live didn't provide distance
                if dist_km is None:
                    dist_km = calculate_distance(my_loc, other_loc)
            except Exception:
                pass

        # Get lat/lon for locators
        sender_lat, sender_lon, receiver_lat, receiver_lon = None, None, None, None
        sender_loc_for_latlon = raw_sender_loc[:8] if raw_sender_loc else None
        receiver_loc_for_latlon = raw_receiver_loc[:8] if raw_receiver_loc else None

        try:
            if sender_loc_for_latlon:
                sender_lat, sender_lon = locator_to_latlong(sender_loc_for_latlon)
        except Exception:
            pass
        try:
            if receiver_loc_for_latlon:
                receiver_lat, receiver_lon = locator_to_latlong(receiver_loc_for_latlon)
        except Exception:
            pass

        # Country lookups
        sender_adif, sender_country, sender_continent = lookup_country(sender_call_orig)
        receiver_adif, receiver_country, receiver_continent = lookup_country(receiver_call_orig)

        # Update History (Always)
        # Tuple: (ts, band, dist, snr, sender, receiver, power, drift, s_adif, r_adif)
        with state_lock:
            all_spots_history.append((
                timestamp_unix, band, dist_km, snr,
                sender_call_orig, receiver_call_orig,
                power, drift, sender_adif, receiver_adif
            ))

        # Apply Spot Sensor Filtering
        allow_spot_sensor = True
        far_country = other_country(
            sender_call_orig, sender_adif, sender_country, receiver_adif, receiver_country
        )
        if not ENABLE_SPOT_SENSORS:
            allow_spot_sensor = False
        else:
            if SPOT_FILTER_MIN_DISTANCE_KM > 0:
                if dist_km is None or dist_km <= SPOT_FILTER_MIN_DISTANCE_KM:
                    allow_spot_sensor = False
            if allow_spot_sensor and SPOT_FILTERED_CALLSIGNS:
                if sender_call_orig.upper() in FILTERED_CALLS_UPPER or receiver_call_orig.upper() in FILTERED_CALLS_UPPER:
                    allow_spot_sensor = False
            if allow_spot_sensor and SPOT_FILTERED_COUNTRIES:
                if far_country & FILTERED_COUNTRIES_SET:
                    allow_spot_sensor = False
            if allow_spot_sensor and SPOT_ALLOW_CALLSIGNS:
                if not (sender_call_orig.upper() in ALLOW_CALLS_UPPER or receiver_call_orig.upper() in ALLOW_CALLS_UPPER):
                    allow_spot_sensor = False
            if allow_spot_sensor and SPOT_ALLOW_COUNTRIES:
                if not far_country & ALLOW_COUNTRIES_SET:
                    allow_spot_sensor = False

        if DEBUG_MODE:
            print(f"DEBUG: Spot {sender_call_orig}->{receiver_call_orig}: Filter decision = {allow_spot_sensor}")

        # Update/Publish Spot Sensor (Only if Allowed)
        if allow_spot_sensor:
            needs_discovery = False
            session_data_for_publish = {}

            with state_lock:
                spot_key = f"{sender_call_orig}->{receiver_call_orig}"
                if spot_key not in spot_session_stats:
                    spot_session_stats[spot_key] = {
                        'sender': sender_call_orig,
                        'receiver': receiver_call_orig,
                        'snrs': [],
                        'powers': [],
                        'timestamps': [],
                        'first_seen': timestamp_unix,
                        'last_seen': timestamp_unix,
                        'count': 0,
                        'config_published': False
                    }
                    needs_discovery = True

                session = spot_session_stats[spot_key]
                session['snrs'].append(snr)
                if power is not None:
                    session['powers'].append(power)
                session['timestamps'].append(timestamp_unix)
                session['last_seen'] = timestamp_unix
                session['count'] += 1
                session['sender_loc'] = raw_sender_loc
                session['receiver_loc'] = raw_receiver_loc

                session_data_for_publish = {
                    'snrs': list(session['snrs']),
                    'powers': list(session['powers']),
                    'count': session.get('count', 0),
                    'first_seen': session.get('first_seen'),
                    'last_seen': session.get('last_seen')
                }

            if ha_client.is_connected():
                if needs_discovery:
                    publish_spot_discovery(ha_client, sender_call_orig, receiver_call_orig)
                    time.sleep(0.5)

                avg_snr = round(safe_mean(session_data_for_publish['snrs']), 1)
                min_snr = safe_min(session_data_for_publish['snrs'])
                max_snr = safe_max(session_data_for_publish['snrs'])
                avg_power = round(safe_mean(session_data_for_publish['powers']), 1) if session_data_for_publish['powers'] else None
                dist_miles = round(km_to_miles(dist_km), 1) if dist_km is not None else None

                attributes_payload = {
                    "sender_callsign": sender_call_orig,
                    "receiver_callsign": receiver_call_orig,
                    "sender_locator": raw_sender_loc,
                    "receiver_locator": raw_receiver_loc,
                    "sender_latitude": sender_lat,
                    "sender_longitude": sender_lon,
                    "receiver_latitude": receiver_lat,
                    "receiver_longitude": receiver_lon,
                    "sender_country": sender_country,
                    "sender_continent": sender_continent,
                    "receiver_country": receiver_country,
                    "receiver_continent": receiver_continent,
                    "frequency": frequency,
                    "band": band,
                    "mode": "WSPR",
                    "power_dbm": power,
                    "drift": drift,
                    "distance_km": round(dist_km, 1) if dist_km is not None else None,
                    "distance_miles": dist_miles,
                    "bearing": round(bearing, 1) if bearing is not None else None,
                    "session_spot_count": session_data_for_publish.get('count', 0),
                    "session_snr_avg": avg_snr,
                    "session_snr_min": min_snr,
                    "session_snr_max": max_snr,
                    "session_power_avg": avg_power,
                    "session_first_heard_utc": datetime.datetime.fromtimestamp(
                        session_data_for_publish.get('first_seen', 0),
                        tz=datetime.timezone.utc
                    ).isoformat() if session_data_for_publish.get('first_seen') else None,
                    "session_last_heard_utc": datetime.datetime.fromtimestamp(
                        session_data_for_publish.get('last_seen', 0),
                        tz=datetime.timezone.utc
                    ).isoformat() if session_data_for_publish.get('last_seen') else None,
                    "script_last_updated": datetime.datetime.now(tz=datetime.timezone.utc).isoformat()
                }

                attributes_payload_clean = {k: v for k, v in attributes_payload.items() if v is not None}
                publish_spot_update(ha_client, sender_call_orig, receiver_call_orig, snr, attributes_payload_clean)

    except Exception as e:
        print(f"ERROR: An unexpected error occurred processing spot: {e}")
        traceback.print_exc()


# ==============================================================================
# --- Polling Task ---
# ==============================================================================

def poll_wspr_live():
    """Poll WSPR.live for new spots. Runs periodically."""
    global poll_timer

    if stop_event.is_set():
        return

    if not ha_client.is_connected():
        print("WARNING: HA MQTT not connected, skipping poll")
    else:
        directions_to_poll = []
        if SCRIPT_DIRECTION.lower() in ["rx", "dual"]:
            directions_to_poll.append("rx")
        if SCRIPT_DIRECTION.lower() in ["tx", "dual"]:
            directions_to_poll.append("tx")

        init_lookups()  # does nothing once it has worked

        # Query for more time than poll interval to ensure we catch everything
        query_minutes = max(5, (POLL_INTERVAL_SECONDS // 60) + 3)

        for direction in directions_to_poll:
            spots = fetch_wspr_spots(MY_CALLSIGN, direction, since_minutes=query_minutes)
            new_spots = 0

            for spot in spots:
                if not is_duplicate(spot):
                    process_spot(spot, direction)
                    new_spots += 1

            if DEBUG_MODE or new_spots > 0:
                print(f"INFO: [{direction.upper()}] Processed {new_spots} new spots (of {len(spots)} fetched)")

    # Schedule next poll
    if not stop_event.is_set():
        poll_timer = threading.Timer(POLL_INTERVAL_SECONDS, poll_wspr_live)
        poll_timer.daemon = True
        poll_timer.start()


# ==============================================================================
# --- MQTT Callbacks ---
# ==============================================================================

def on_connect_ha(client, userdata, flags, rc, properties=None):
    """Handle connection to Home Assistant MQTT broker."""
    if rc == 0:
        print(f"INFO: Connected successfully to Home Assistant Broker ({HA_MQTT_BROKER}).")
        print("INFO: Re-publishing discovery for known Spot sensors...")
        with state_lock:
            spot_keys_snapshot = list(spot_session_stats.keys())
        for key in spot_keys_snapshot:
            try:
                parts = key.split('->')
                sender, receiver = (parts[0], parts[1]) if len(parts) == 2 else (None, None)
                if sender and receiver:
                    publish_spot_discovery(client, sender, receiver)
                    time.sleep(0.02)
            except Exception as e:
                print(f"ERROR: Failed during spot rediscovery for key {key}: {e}")
        print("INFO: Finished re-publishing Spot discovery.")
    else:
        print(f"ERROR: Connection to Home Assistant Broker failed with code {rc}.")


def on_disconnect_ha(client, userdata, flags, rc, properties=None):
    """Handle disconnection from Home Assistant MQTT broker."""
    if rc != 0:
        print(f"WARNING: Unexpected disconnection from Home Assistant Broker! Result code: {rc}. Will attempt to reconnect.")
    else:
        print("INFO: Disconnected from Home Assistant Broker normally.")


# ==============================================================================
# --- Test Mode ---
# ==============================================================================

def run_test_mode():
    """
    Test mode: Fetch and display WSPR spots without MQTT connection.
    Useful for verifying WSPR.live connectivity and data processing.
    """
    print("=" * 70)
    print("WSPR-HA-BRIDGE TEST MODE")
    print("=" * 70)
    print(f"Callsign: {MY_CALLSIGN}")
    print(f"Direction: {SCRIPT_DIRECTION.upper()}")
    print(f"Data Source: {WSPR_LIVE_URL}")
    print("=" * 70)

    # Determine query direction
    if SCRIPT_DIRECTION.lower() == "dual":
        directions = ["rx", "tx"]
    elif SCRIPT_DIRECTION.lower() == "tx":
        directions = ["tx"]
    else:
        directions = ["rx"]

    for direction in directions:
        print(f"\n--- Fetching spots ({direction.upper()} mode) ---")
        if direction == "rx":
            print(f"Query: WHERE tx_sign = '{MY_CALLSIGN}' (who received your signal)")
        else:
            print(f"Query: WHERE rx_sign = '{MY_CALLSIGN}' (who you received)")

        spots = fetch_wspr_spots(MY_CALLSIGN, direction, since_minutes=30)

        if not spots:
            print(f"No spots found in last 30 minutes for {direction.upper()} mode.")
            continue

        print(f"\nFound {len(spots)} spots:\n")

        # Display header
        print(f"{'Time (UTC)':<20} {'TX Call':<12} {'RX Call':<12} {'Band':<6} {'SNR':>5} {'Power':>6} {'Dist':>7} {'Country':<15}")
        print("-" * 95)

        # Process and display each spot
        for spot in spots[:20]:  # Limit to 20 for readability
            tx_call = spot.get('tx_sign', '?')
            rx_call = spot.get('rx_sign', '?')
            band_mhz = spot.get('band', 0)
            band_name = get_band_name(band_mhz)
            snr = spot.get('snr', 0)
            power = spot.get('power', 0)
            distance = spot.get('distance', 0)
            timestamp = spot.get('time', '')

            # Get country for the remote station
            remote_call = rx_call if direction == "rx" else tx_call
            country = (lookup_country(remote_call)[1] or "Unknown")[:15]

            print(f"{timestamp:<20} {tx_call:<12} {rx_call:<12} {band_name:<6} {snr:>5} {power:>5}dBm {distance:>6}km {country:<15}")

        if len(spots) > 20:
            print(f"\n... and {len(spots) - 20} more spots")

        # Summary stats
        print(f"\n--- Summary ({direction.upper()}) ---")
        snrs = [s.get('snr', 0) for s in spots]
        distances = [s.get('distance', 0) for s in spots]
        bands = [get_band_name(s.get('band', 0)) for s in spots]

        print(f"Total spots: {len(spots)}")
        print(f"SNR range: {min(snrs)} to {max(snrs)} dB (avg: {sum(snrs)/len(snrs):.1f})")
        print(f"Distance range: {min(distances)} to {max(distances)} km")
        print(f"Bands: {', '.join(sorted(set(bands)))}")

        # Unique stations
        if direction == "rx":
            unique = set(s.get('rx_sign', '') for s in spots)
        else:
            unique = set(s.get('tx_sign', '') for s in spots)
        print(f"Unique stations: {len(unique)}")

    print("\n" + "=" * 70)
    print("TEST COMPLETE - WSPR.live connectivity verified")
    print("=" * 70)


# ==============================================================================
# --- Main Execution ---
# ==============================================================================

if __name__ == "__main__":
    # Parse command line arguments
    parser = argparse.ArgumentParser(
        description="WSPR to Home Assistant MQTT Bridge",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python wspr-ha-bridge.py              # Normal operation (requires MQTT)
  python wspr-ha-bridge.py --test       # Test mode (no MQTT required)
  python wspr-ha-bridge.py -t           # Short form of --test
        """
    )
    parser.add_argument(
        '-t', '--test',
        action='store_true',
        help='Test mode: fetch and display spots without MQTT connection'
    )
    args = parser.parse_args()

    # Run test mode if requested
    if args.test:
        run_test_mode()
        sys.exit(0)

    print("--- WSPRnet to Home Assistant MQTT Bridge ---")
    print(f"INFO: Script Version {SCRIPT_VERSION}")
    print(f"INFO: Monitoring for callsign: {MY_CALLSIGN}")
    print(f"INFO: Script Direction Mode: {SCRIPT_DIRECTION.upper()}")
    print(f"INFO: Data Source: {WSPR_LIVE_URL}")
    print(f"INFO: Poll Interval: {POLL_INTERVAL_SECONDS}s ({POLL_INTERVAL_SECONDS//60}min)")
    print(f"INFO: HA MQTT Broker: {HA_MQTT_BROKER}:{HA_MQTT_PORT}")
    print(f"INFO: Statistics Interval: {STATS_INTERVAL_WINDOW_SECONDS}s ({STATS_INTERVAL_WINDOW_SECONDS//60}min)")
    print(f"INFO: Statistics Update Frequency: {STATS_UPDATE_INTERVAL_SECONDS}s ({STATS_UPDATE_INTERVAL_SECONDS//60}min)")
    print(f"INFO: Deduplication Window: {DEDUP_WINDOW_SECONDS}s ({DEDUP_WINDOW_SECONDS//60}min)")
    print(f"INFO: Spot Sensors Enabled: {ENABLE_SPOT_SENSORS}")
    if ENABLE_SPOT_SENSORS:
        print(f"INFO: Spot Filter Allow Calls: {'Any' if not SPOT_ALLOW_CALLSIGNS else SPOT_ALLOW_CALLSIGNS}")
        print(f"INFO: Spot Filter Filtered Calls: {'None' if not SPOT_FILTERED_CALLSIGNS else SPOT_FILTERED_CALLSIGNS}")
        print(f"INFO: Spot Filter Allow Countries (ADIF): {'Any' if not SPOT_ALLOW_COUNTRIES else SPOT_ALLOW_COUNTRIES}")
        print(f"INFO: Spot Filter Filtered Countries (ADIF): {'None' if not SPOT_FILTERED_COUNTRIES else SPOT_FILTERED_COUNTRIES}")
        print(f"INFO: Spot Filter Min Distance (Km): {'Disabled' if SPOT_FILTER_MIN_DISTANCE_KM <= 0 else SPOT_FILTER_MIN_DISTANCE_KM}")
    print(f"INFO: Debug Mode Enabled: {DEBUG_MODE}")

    # Create HA MQTT client
    ha_client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=f"ha_wspr_bridge_{MY_CALLSIGN}_{os.getpid()}")
    ha_client.on_connect = on_connect_ha
    ha_client.on_disconnect = on_disconnect_ha
    if HA_MQTT_USER and HA_MQTT_PASS:
        ha_client.username_pw_set(HA_MQTT_USER, HA_MQTT_PASS)
        print("INFO: Using username/password for HA MQTT connection.")
    ha_client.reconnect_delay_set(min_delay=5, max_delay=120)

    try:
        print(f"INFO: Attempting to connect to Home Assistant Broker ({HA_MQTT_BROKER}:{HA_MQTT_PORT})...")
        ha_client.connect(HA_MQTT_BROKER, HA_MQTT_PORT, 60)
    except Exception as e:
        print(f"FATAL: Could not initiate connection to MQTT broker: {e}")
        traceback.print_exc()
        sys.exit(1)

    ha_client.loop_start()

    print("INFO: Waiting for initial MQTT connection...")
    initial_connect_timeout = 30
    start_wait = time.time()
    while time.time() - start_wait < initial_connect_timeout:
        if ha_client.is_connected():
            print("INFO: HA MQTT client connected.")
            break
        if stop_event.is_set():
            print("INFO: Shutdown requested during initial connection wait.")
            sys.exit(1)
        time.sleep(0.5)
    else:
        print("FATAL: Timed out waiting for initial MQTT connection.")
        stop_event.set()
        sys.exit(1)

    # Test WSPR.live connectivity
    print("INFO: Testing WSPR.live connectivity...")
    test_spots = fetch_wspr_spots(MY_CALLSIGN, "rx" if SCRIPT_DIRECTION.lower() in ["rx", "dual"] else "tx", since_minutes=5)
    if test_spots is not None:
        print(f"INFO: WSPR.live connection successful. Found {len(test_spots)} recent spots.")
    else:
        print("WARNING: WSPR.live test returned None. Will retry during normal operation.")

    # Schedule initial poll
    print(f"INFO: Starting WSPR.live polling every {POLL_INTERVAL_SECONDS} seconds...")
    poll_timer = threading.Timer(1, poll_wspr_live)  # Start first poll in 1 second
    poll_timer.daemon = True
    poll_timer.start()

    # Schedule stats update
    print(f"INFO: Scheduling first stats update in {STATS_UPDATE_INTERVAL_SECONDS} seconds.")
    stats_timer = threading.Timer(STATS_UPDATE_INTERVAL_SECONDS, update_band_stats_task)
    stats_timer.daemon = True
    stats_timer.start()

    try:
        while not stop_event.is_set():
            time.sleep(5)
    except KeyboardInterrupt:
        print("\nINFO: KeyboardInterrupt received. Shutting down gracefully...")
    except Exception as e:
        print(f"ERROR: An unexpected error occurred in main loop: {e}")
        traceback.print_exc()
    finally:
        print("INFO: Setting stop event for threads...")
        stop_event.set()

        print("INFO: Stopping periodic timers...")
        if stats_timer and stats_timer.is_alive():
            stats_timer.cancel()
        if poll_timer and poll_timer.is_alive():
            poll_timer.cancel()

        print("INFO: Stopping MQTT loop (this may take a moment)...")
        ha_client.loop_stop()

        print("INFO: Disconnecting MQTT client...")
        try:
            if ha_client.is_connected():
                ha_client.disconnect()
        except Exception as de:
            print(f"Error disconnecting HA client: {de}")

        print("INFO: Script finished.")

# --- End of Script ---
