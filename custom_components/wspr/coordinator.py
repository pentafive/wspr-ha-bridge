"""DataUpdateCoordinator for WSPR HA Bridge."""

from __future__ import annotations

import logging
import time
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import timedelta
from typing import Any

import aiohttp
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

try:
    from pyhamtools import LookupLib, Callinfo
    HAS_PYHAMTOOLS = True
except ImportError:
    HAS_PYHAMTOOLS = False

from .const import (
    CONF_BAND_FILTER,
    CONF_CALLSIGN,
    CONF_CALLSIGN_ALLOW,
    CONF_CALLSIGN_BLOCK,
    CONF_COUNTRY_ALLOW,
    CONF_COUNTRY_BLOCK,
    CONF_DIRECTION,
    CONF_ENABLE_GLOBAL_STATS,
    CONF_MAX_DISTANCE,
    CONF_MIN_DISTANCE,
    CONF_POLL_INTERVAL,
    DEFAULT_ENABLE_GLOBAL_STATS,
    DEFAULT_POLL_INTERVAL,
    DEFAULT_SPOT_TTL,
    DEFAULT_STATS_WINDOW,
    DIRECTION_DUAL,
    DIRECTION_RX,
    DIRECTION_TX,
    DOMAIN,
    DX_THRESHOLD_KM,
    FEED_HEALTHY_THRESHOLD,
    FEED_STALE_THRESHOLD,
    HF_BANDS,
    UPDATE_INTERVAL,
    WSPR_BAND_NAMES,
    WSPR_LIVE_URL,
    WSPR_MODE_NAMES,
    WSPR_QUERY_MINUTES,
)

_LOGGER = logging.getLogger(__name__)


def get_band_name(band_mhz: int) -> str:
    """Convert WSPR.live band frequency to human-readable band name."""
    return WSPR_BAND_NAMES.get(band_mhz, f"{band_mhz}MHz")


def get_mode_name(mode_code: int) -> str:
    """Convert WSPR.live mode code to human-readable mode name."""
    return WSPR_MODE_NAMES.get(mode_code, f"Mode-{mode_code}")


def country_filter(entries: Iterable[str]) -> set[str]:
    """Normalise country filter entries: names in upper case, DXCC numbers without zeros."""
    cleaned = (entry.strip().upper() for entry in entries)
    return {str(int(e)) if e.isdecimal() else e for e in cleaned if e}


def is_country_code(entry: str) -> bool:
    """Tell whether an entry looks like a code such as US or DEU, which cannot match.

    The help text asked for these up to v1.3.1. No DXCC entity has so short a name.
    """
    return len(entry) <= 3 and not entry.isdecimal()


def dbm_to_watts(dbm: float) -> float:
    """Convert dBm to Watts."""
    if dbm == 0:
        return 0.0
    return round(10 ** (dbm / 10) / 1000, 4)


@dataclass
class SpotData:
    """Represent a single WSPR spot."""

    tx_callsign: str
    rx_callsign: str
    tx_locator: str
    rx_locator: str
    frequency: float
    snr: int
    power: int  # dBm
    drift: int  # Hz/min
    distance_km: int
    band: str
    mode: str
    timestamp: float
    tx_dxcc: str = ""
    rx_dxcc: str = ""
    tx_country: str = ""
    rx_country: str = ""
    tx_continent: str = ""
    rx_continent: str = ""


@dataclass
class GlobalStats:
    """Global WSPR network statistics."""

    total_spots: int = 0
    unique_transmitters: int = 0
    unique_receivers: int = 0
    max_distance_km: float | None = 0.0  # None without any spots
    avg_distance_km: float | None = 0.0
    most_active_band: str = "Unknown"
    most_active_mode: str = "Unknown"
    fetched: bool = False  # the figures above are real, not just the starting zeros


@dataclass
class BandStats:
    """Per-band statistics."""

    spots: int = 0
    unique_stations: int = 0
    avg_snr: float = 0.0
    min_snr: int = 0
    max_snr: int = 0
    avg_distance_km: float = 0.0
    max_distance_km: float = 0.0
    avg_power: float = 0.0
    unique_countries: int = 0
    countries_list: list[str] = field(default_factory=list)


@dataclass
class HealthMetrics:
    """Health monitoring metrics."""

    feed_healthy: bool = False
    feed_status: str = "unknown"
    feed_status_reason: str = ""
    last_fetch_time: float = 0.0
    last_spot_time: float = 0.0
    feed_latency: float = 0.0
    total_fetches: int = 0
    fetch_errors: int = 0
    spots_fetched: int = 0


@dataclass
class WSPRData:
    """Data from WSPR.live."""

    spots: list[SpotData] = field(default_factory=list)
    total_spots: int = 0
    unique_stations: int = 0
    most_active_band: str = "Unknown"
    most_active_mode: str = "Unknown"
    max_distance_km: float = 0.0
    avg_snr: float = 0.0
    avg_power: float = 0.0
    avg_power_watts: float = 0.0
    spots_per_hour: float = 0.0
    band_counts: dict[str, int] = field(default_factory=dict)
    last_spot_time: float = 0.0

    # Health metrics
    health: HealthMetrics = field(default_factory=HealthMetrics)

    # Extended stats
    min_distance_km: float = 0.0
    avg_distance_km: float = 0.0
    min_snr: int = 0
    max_snr: int = 0
    unique_countries: int = 0
    countries_list: list[str] = field(default_factory=list)
    farthest_station: str = ""
    farthest_station_distance: float = 0.0

    # Per-band breakdown
    band_stats: dict[str, BandStats] = field(default_factory=dict)

    # Temporal metrics
    spots_last_hour: int = 0

    # Derived metrics
    dx_ratio: float = 0.0
    propagation_score: int = 0

    # Global network stats
    global_stats: GlobalStats = field(default_factory=GlobalStats)


class WSPRCoordinator(DataUpdateCoordinator[WSPRData]):
    """Coordinator for WSPR data."""

    config_entry: ConfigEntry

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        """Initialize the coordinator."""
        super().__init__(
            hass,
            _LOGGER,
            name=DOMAIN,
            update_interval=timedelta(seconds=UPDATE_INTERVAL),
        )
        self.config_entry = entry
        self._callsign = entry.data.get(CONF_CALLSIGN, "").upper()
        self._direction = entry.data.get(CONF_DIRECTION, DIRECTION_RX)
        self._poll_interval = entry.options.get(CONF_POLL_INTERVAL, DEFAULT_POLL_INTERVAL)
        self._min_distance = entry.options.get(CONF_MIN_DISTANCE, 0)
        self._max_distance = entry.options.get(CONF_MAX_DISTANCE, 0)
        self._band_filter = entry.options.get(CONF_BAND_FILTER, [])
        self._callsign_allow = {c.upper() for c in entry.options.get(CONF_CALLSIGN_ALLOW, [])}
        self._callsign_block = {c.upper() for c in entry.options.get(CONF_CALLSIGN_BLOCK, [])}
        self._country_allow = country_filter(entry.options.get(CONF_COUNTRY_ALLOW, []))
        self._country_block = country_filter(entry.options.get(CONF_COUNTRY_BLOCK, []))
        if codes := sorted(filter(is_country_code, self._country_allow | self._country_block)):
            _LOGGER.warning(
                "The country filters contain %s, which cannot match. Use country names "
                "or DXCC entity numbers instead (Configure, on the integration's page)",
                ", ".join(codes),
            )
        self._enable_global_stats = entry.options.get(CONF_ENABLE_GLOBAL_STATS, DEFAULT_ENABLE_GLOBAL_STATS)

        self._spots: list[SpotData] = []
        self._seen_spots: dict[tuple, float] = {}  # Deduplication cache
        self._stats_window = DEFAULT_STATS_WINDOW
        self._spot_ttl = DEFAULT_SPOT_TTL
        self._health = HealthMetrics()
        self._last_poll_time: float = 0
        self._last_global_poll_time: float = 0
        self._startup_time = time.time()
        self._global_stats = GlobalStats()

        # DXCC lookup (initialized on first update via executor)
        self._callinfo: Any = None
        self._dxcc_failed = False

        self.data = WSPRData()

    @property
    def callsign(self) -> str:
        """Return the monitored callsign."""
        return self._callsign

    @property
    def direction(self) -> str:
        """Return the monitoring direction."""
        return self._direction

    async def _async_update_data(self) -> WSPRData:
        """Fetch data from WSPR.live."""
        now = time.time()

        # Only poll WSPR.live at configured interval
        if now - self._last_poll_time >= self._poll_interval:
            # Before every poll until it works: the country lists depend on it
            if HAS_PYHAMTOOLS and self._callinfo is None:
                await self._init_dxcc_lookup()
            await self._fetch_spots()
            self._last_poll_time = now

        # Fetch global stats less frequently (every 5 min)
        if now - self._last_global_poll_time >= 300:
            if self._enable_global_stats:
                await self._fetch_global_stats()
            self._last_global_poll_time = now

        # Always recalculate statistics
        return self._calculate_statistics()

    async def _init_dxcc_lookup(self) -> None:
        """Initialize pyhamtools DXCC lookup in executor (it downloads the country file)."""
        try:
            self._callinfo = await self.hass.async_add_executor_job(
                self._setup_dxcc
            )
            _LOGGER.info("DXCC lookup initialized successfully")
            # Spots from before this worked have no country, so filter those again
            for spot in self._spots:
                spot.tx_dxcc, spot.tx_country, spot.tx_continent = self._resolve_dxcc(spot.tx_callsign)
                spot.rx_dxcc, spot.rx_country, spot.rx_continent = self._resolve_dxcc(spot.rx_callsign)
            self._spots = [spot for spot in self._spots if self._should_include_spot(spot)]
        except Exception as err:
            if not self._dxcc_failed:
                self._dxcc_failed = True
                _LOGGER.warning(
                    "Could not download the country file (%s), so countries are unknown "
                    "for now. Trying again at every poll",
                    str(err) or type(err).__name__,
                )

    @staticmethod
    def _setup_dxcc() -> Any:
        """Set up pyhamtools DXCC lookup (runs in executor)."""
        lookuplib = LookupLib(lookuptype="countryfile")
        return Callinfo(lookuplib)

    def _resolve_dxcc(self, callsign: str) -> tuple[str, str, str]:
        """Resolve callsign to (dxcc_code, country, continent)."""
        if not self._callinfo or not callsign:
            return "", "", ""
        try:
            info = self._callinfo.get_all(callsign)
            return (
                str(info.get("adif", "")),
                info.get("country", ""),
                info.get("continent", ""),
            )
        except Exception:
            return "", "", ""

    async def _fetch_spots(self) -> None:
        """Fetch spots from WSPR.live."""
        self._health.total_fetches += 1

        directions = []
        if self._direction in (DIRECTION_RX, DIRECTION_DUAL):
            directions.append("rx")
        if self._direction in (DIRECTION_TX, DIRECTION_DUAL):
            directions.append("tx")

        for direction in directions:
            try:
                spots = await self._query_wspr_live(direction)
                self._health.spots_fetched += len(spots)

                for spot in spots:
                    if not self._is_duplicate(spot) and self._should_include_spot(spot):
                        self._spots.append(spot)

                self._health.last_fetch_time = time.time()
                _LOGGER.debug("Fetched %d spots for %s mode", len(spots), direction)

            except aiohttp.ClientError as err:
                self._health.fetch_errors += 1
                raise UpdateFailed(
                    f"Cannot connect to WSPR.live ({err.__class__.__name__}): {err}"
                ) from err
            except Exception as err:
                self._health.fetch_errors += 1
                raise UpdateFailed(
                    f"Failed to fetch WSPR data: {err}"
                ) from err

    async def _query_wspr_live(self, direction: str) -> list[SpotData]:
        """Query WSPR.live ClickHouse database."""
        if direction == "rx":
            where_clause = f"tx_sign = '{self._callsign}'"
        else:
            where_clause = f"rx_sign = '{self._callsign}'"

        query = f"""
            SELECT
                tx_sign, rx_sign, tx_loc, rx_loc, snr, power,
                frequency, drift, distance, band, code, time
            FROM rx
            WHERE {where_clause}
              AND time > now() - INTERVAL {WSPR_QUERY_MINUTES} MINUTE
            ORDER BY time DESC
            FORMAT JSON
        """

        url = WSPR_LIVE_URL
        params = {"query": query.strip()}

        async with aiohttp.ClientSession() as session:
            async with session.get(url, params=params, timeout=aiohttp.ClientTimeout(total=30)) as response:
                response.raise_for_status()
                data = await response.json()

        spots = []
        for row in data.get("data", []):
            try:
                # Parse timestamp
                timestamp_str = row.get("time", "")
                # WSPR.live format: "2026-01-25 03:52:00"
                if timestamp_str:
                    ts_normalized = timestamp_str.replace(" ", "T") + "+00:00"
                    from datetime import datetime
                    dt = datetime.fromisoformat(ts_normalized)
                    timestamp = dt.timestamp()
                else:
                    timestamp = time.time()

                band_mhz = row.get("band", 0)
                mode_code = row.get("code", 1)

                tx_call = row.get("tx_sign", "")
                rx_call = row.get("rx_sign", "")
                tx_dxcc, tx_country, tx_continent = self._resolve_dxcc(tx_call)
                rx_dxcc, rx_country, rx_continent = self._resolve_dxcc(rx_call)

                spot = SpotData(
                    tx_callsign=tx_call,
                    rx_callsign=rx_call,
                    tx_locator=row.get("tx_loc", ""),
                    rx_locator=row.get("rx_loc", ""),
                    frequency=float(row.get("frequency", 0)),
                    snr=int(row.get("snr", 0)),
                    power=int(row.get("power", 0)),
                    drift=int(row.get("drift", 0)),
                    distance_km=int(row.get("distance", 0)),
                    band=get_band_name(band_mhz),
                    mode=get_mode_name(mode_code),
                    timestamp=timestamp,
                    tx_dxcc=tx_dxcc,
                    rx_dxcc=rx_dxcc,
                    tx_country=tx_country,
                    rx_country=rx_country,
                    tx_continent=tx_continent,
                    rx_continent=rx_continent,
                )
                spots.append(spot)
            except (KeyError, ValueError, TypeError) as err:
                _LOGGER.debug("Failed to parse spot: %s", err)

        return spots

    async def _fetch_global_stats(self) -> None:
        """Fetch global network statistics from WSPR.live."""
        try:
            # Query for global stats (last 15 minutes)
            query = """
                SELECT
                    count() AS total_spots,
                    uniqExact(tx_sign) AS unique_tx,
                    uniqExact(rx_sign) AS unique_rx,
                    max(distance) AS max_dist,
                    round(avg(distance), 1) AS avg_dist
                FROM rx
                WHERE time > now() - INTERVAL 15 MINUTE
                FORMAT JSON
            """
            url = WSPR_LIVE_URL
            params = {"query": query.strip()}

            async with aiohttp.ClientSession() as session:
                async with session.get(url, params=params, timeout=aiohttp.ClientTimeout(total=30)) as response:
                    response.raise_for_status()
                    data = await response.json()

            rows = data.get("data", [])
            if rows:
                row = rows[0]
                total = int(row.get("total_spots", 0))
                # Without spots the average is null, and a distance means nothing
                self._global_stats.total_spots = total
                self._global_stats.unique_transmitters = int(row.get("unique_tx", 0))
                self._global_stats.unique_receivers = int(row.get("unique_rx", 0))
                self._global_stats.max_distance_km = float(row["max_dist"]) if total else None
                self._global_stats.avg_distance_km = float(row["avg_dist"]) if total else None
                self._global_stats.fetched = True

            # Query for most active band/mode
            query_active = """
                SELECT band, code, count() AS c
                FROM rx
                WHERE time > now() - INTERVAL 15 MINUTE
                GROUP BY band, code
                ORDER BY c DESC
                LIMIT 1
                FORMAT JSON
            """
            params_active = {"query": query_active.strip()}

            async with aiohttp.ClientSession() as session:
                async with session.get(url, params=params_active, timeout=aiohttp.ClientTimeout(total=30)) as response:
                    response.raise_for_status()
                    data_active = await response.json()

            rows_active = data_active.get("data", [])
            if rows_active:
                row_active = rows_active[0]
                self._global_stats.most_active_band = get_band_name(row_active.get("band", 0))
                self._global_stats.most_active_mode = get_mode_name(row_active.get("code", 1))

            _LOGGER.debug("Fetched global stats: %d spots", self._global_stats.total_spots)

        except Exception as err:
            _LOGGER.warning("Failed to fetch global stats: %s", err)

    def _is_duplicate(self, spot: SpotData) -> bool:
        """Check if spot is duplicate."""
        key = (spot.timestamp, spot.tx_callsign, spot.rx_callsign)
        now = time.time()

        # Clean expired entries
        expired = [k for k, exp in self._seen_spots.items() if exp < now]
        for k in expired:
            del self._seen_spots[k]

        if key in self._seen_spots:
            return True

        self._seen_spots[key] = now + 600  # 10 minute expiry
        return False

    def _should_include_spot(self, spot: SpotData) -> bool:
        """Check if spot passes configured filters."""
        # Distance filtering
        if self._min_distance > 0 and spot.distance_km < self._min_distance:
            return False
        if self._max_distance > 0 and spot.distance_km > self._max_distance:
            return False

        # Band filtering
        if self._band_filter and spot.band not in self._band_filter:
            return False

        # Callsign block list
        if self._callsign_block:
            if spot.tx_callsign.upper() in self._callsign_block:
                return False
            if spot.rx_callsign.upper() in self._callsign_block:
                return False

        # Callsign allow list
        if self._callsign_allow:
            if spot.tx_callsign.upper() not in self._callsign_allow:
                if spot.rx_callsign.upper() not in self._callsign_allow:
                    return False

        # Country lists: by name or DXCC entity number
        country = self._other_country(spot)
        if country & self._country_block:
            return False
        return not self._country_allow or bool(country & self._country_allow)

    def _other_country(self, spot: SpotData) -> set[str]:
        """Return the other station's DXCC number and country name.

        Your own station is one end of every spot. Counting it would make a filter on
        your own country match everything.
        """
        if spot.tx_callsign.upper() == self._callsign:
            return {spot.rx_dxcc, spot.rx_country.upper()} - {""}
        return {spot.tx_dxcc, spot.tx_country.upper()} - {""}

    def _cleanup_old_spots(self) -> None:
        """Remove spots older than TTL."""
        cutoff = time.time() - self._spot_ttl
        self._spots = [s for s in self._spots if s.timestamp > cutoff]

    def _calculate_health_metrics(self) -> HealthMetrics:
        """Calculate current health metrics."""
        now = time.time()

        # Feed latency
        if self._health.last_fetch_time > 0:
            self._health.feed_latency = now - self._health.last_fetch_time
        else:
            self._health.feed_latency = now - self._startup_time

        # Determine feed health
        if self._health.last_fetch_time == 0:
            self._health.feed_status = "waiting"
            self._health.feed_status_reason = "Waiting for first fetch"
            self._health.feed_healthy = False
        elif self._health.feed_latency < FEED_HEALTHY_THRESHOLD:
            self._health.feed_status = "healthy"
            self._health.feed_status_reason = "Fetching data normally"
            self._health.feed_healthy = True
        elif self._health.feed_latency < FEED_STALE_THRESHOLD:
            self._health.feed_status = "low_activity"
            self._health.feed_status_reason = f"No new spots for {int(self._health.feed_latency)}s"
            self._health.feed_healthy = True
        else:
            self._health.feed_status = "stale"
            self._health.feed_status_reason = f"No data for {int(self._health.feed_latency)}s"
            self._health.feed_healthy = False

        return self._health

    def _calculate_statistics(self) -> WSPRData:
        """Calculate statistics from current spots."""
        health = self._calculate_health_metrics()
        self._cleanup_old_spots()

        if not self._spots:
            return WSPRData(health=health, global_stats=self._global_stats)

        stats_cutoff = time.time() - self._stats_window
        recent_spots = [s for s in self._spots if s.timestamp > stats_cutoff]

        if not recent_spots:
            return WSPRData(
                spots=self._spots,
                total_spots=len(self._spots),
                health=health,
                global_stats=self._global_stats,
            )

        # Calculate statistics
        unique_stations: set[str] = set()
        countries: set[str] = set()
        band_countries: dict[str, set[str]] = defaultdict(set)
        band_counts: dict[str, int] = defaultdict(int)
        mode_counts: dict[str, int] = defaultdict(int)
        total_snr = 0
        total_power = 0
        max_distance = 0.0
        farthest_spot: SpotData | None = None
        band_spots: dict[str, list[SpotData]] = defaultdict(list)

        for spot in recent_spots:
            # Track unique stations and countries based on direction
            if self._direction == DIRECTION_TX:
                unique_stations.add(spot.tx_callsign)
                if spot.tx_country:
                    countries.add(spot.tx_country)
                    band_countries[spot.band].add(spot.tx_country)
            else:
                unique_stations.add(spot.rx_callsign)
                if spot.rx_country:
                    countries.add(spot.rx_country)
                    band_countries[spot.band].add(spot.rx_country)

            band_counts[spot.band] += 1
            mode_counts[spot.mode] += 1
            total_snr += spot.snr
            total_power += spot.power

            if spot.distance_km > max_distance:
                max_distance = spot.distance_km
                farthest_spot = spot

            band_spots[spot.band].append(spot)

        most_active_band = max(band_counts, key=band_counts.get) if band_counts else "Unknown"
        most_active_mode = max(mode_counts, key=mode_counts.get) if mode_counts else "Unknown"
        avg_snr = total_snr / len(recent_spots) if recent_spots else 0
        avg_power = total_power / len(recent_spots) if recent_spots else 0
        avg_power_watts = dbm_to_watts(avg_power)

        # Calculate spots per hour
        time_range_hours = self._stats_window / 3600
        spots_per_hour = len(recent_spots) / time_range_hours if time_range_hours > 0 else 0

        # Extended distance stats
        distances = [s.distance_km for s in recent_spots if s.distance_km > 0]
        min_distance = min(distances) if distances else 0.0
        avg_distance = sum(distances) / len(distances) if distances else 0.0

        # SNR range
        snrs = [s.snr for s in recent_spots]
        min_snr = min(snrs) if snrs else 0
        max_snr = max(snrs) if snrs else 0

        # Farthest station
        farthest_station = ""
        farthest_distance = 0.0
        if farthest_spot:
            if self._direction == DIRECTION_TX:
                farthest_station = farthest_spot.tx_callsign
            else:
                farthest_station = farthest_spot.rx_callsign
            farthest_distance = farthest_spot.distance_km

        # DX ratio
        dx_spots = sum(1 for s in recent_spots if s.distance_km > DX_THRESHOLD_KM)
        dx_ratio = (dx_spots / len(recent_spots) * 100) if recent_spots else 0.0

        # Spots in last hour
        hour_cutoff = time.time() - 3600
        spots_last_hour = sum(1 for s in self._spots if s.timestamp > hour_cutoff)

        # Propagation score
        propagation_score = int(
            len(recent_spots) * len(unique_stations) * (max_distance / 1000)
        ) if max_distance > 0 else 0

        # Per-band statistics
        band_stats: dict[str, BandStats] = {}
        for band in HF_BANDS:
            spots_in_band = band_spots.get(band, [])
            if not spots_in_band:
                band_stats[band] = BandStats()
                continue

            band_snrs = [s.snr for s in spots_in_band]
            band_distances = [s.distance_km for s in spots_in_band if s.distance_km > 0]
            band_powers = [s.power for s in spots_in_band]
            band_stations: set[str] = set()

            for spot in spots_in_band:
                if self._direction == DIRECTION_TX:
                    band_stations.add(spot.tx_callsign)
                else:
                    band_stations.add(spot.rx_callsign)

            bc = band_countries.get(band, set())
            band_stats[band] = BandStats(
                spots=len(spots_in_band),
                unique_stations=len(band_stations),
                avg_snr=round(sum(band_snrs) / len(band_snrs), 1) if band_snrs else 0.0,
                min_snr=min(band_snrs) if band_snrs else 0,
                max_snr=max(band_snrs) if band_snrs else 0,
                avg_distance_km=round(sum(band_distances) / len(band_distances), 1) if band_distances else 0.0,
                max_distance_km=max(band_distances) if band_distances else 0.0,
                avg_power=round(sum(band_powers) / len(band_powers), 1) if band_powers else 0.0,
                unique_countries=len(bc),
                countries_list=sorted(bc),
            )

        # Update health with last spot time
        if recent_spots:
            health.last_spot_time = max(s.timestamp for s in recent_spots)

        return WSPRData(
            spots=self._spots,
            total_spots=len(recent_spots),
            unique_stations=len(unique_stations),
            most_active_band=most_active_band,
            most_active_mode=most_active_mode,
            max_distance_km=max_distance,
            avg_snr=round(avg_snr, 1),
            avg_power=round(avg_power, 1),
            avg_power_watts=avg_power_watts,
            spots_per_hour=round(spots_per_hour, 2),
            band_counts=dict(band_counts),
            last_spot_time=max(s.timestamp for s in recent_spots) if recent_spots else 0,
            health=health,
            min_distance_km=round(min_distance, 1),
            avg_distance_km=round(avg_distance, 1),
            min_snr=min_snr,
            max_snr=max_snr,
            unique_countries=len(countries),
            countries_list=sorted(countries),
            farthest_station=farthest_station,
            farthest_station_distance=round(farthest_distance, 1),
            band_stats=band_stats,
            spots_last_hour=spots_last_hour,
            dx_ratio=round(dx_ratio, 1),
            propagation_score=propagation_score,
            global_stats=self._global_stats,
        )
