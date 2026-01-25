"""Sensor platform for WSPR HA Bridge."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import UnitOfLength
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import CONF_CALLSIGN, DOMAIN, HF_BANDS
from .coordinator import WSPRCoordinator, WSPRData


@dataclass(frozen=True)
class WSPRSensorEntityDescriptionMixin:
    """Mixin for required keys."""

    value_fn: Callable[[WSPRData], Any]


@dataclass(frozen=True)
class WSPRSensorEntityDescription(
    SensorEntityDescription, WSPRSensorEntityDescriptionMixin
):
    """Describes a WSPR sensor entity."""

    attr_fn: Callable[[WSPRData], dict[str, Any]] | None = None


SENSOR_DESCRIPTIONS: tuple[WSPRSensorEntityDescription, ...] = (
    WSPRSensorEntityDescription(
        key="total_spots",
        name="Total Spots",
        icon="mdi:radio-tower",
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda data: data.total_spots,
    ),
    WSPRSensorEntityDescription(
        key="unique_stations",
        name="Unique Stations",
        icon="mdi:account-group",
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda data: data.unique_stations,
    ),
    WSPRSensorEntityDescription(
        key="most_active_band",
        name="Most Active Band",
        icon="mdi:sine-wave",
        value_fn=lambda data: data.most_active_band,
    ),
    WSPRSensorEntityDescription(
        key="most_active_mode",
        name="Most Active Mode",
        icon="mdi:waveform",
        value_fn=lambda data: data.most_active_mode,
    ),
    WSPRSensorEntityDescription(
        key="max_distance",
        name="Max Distance",
        icon="mdi:map-marker-distance",
        native_unit_of_measurement=UnitOfLength.KILOMETERS,
        device_class=SensorDeviceClass.DISTANCE,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda data: data.max_distance_km,
    ),
    WSPRSensorEntityDescription(
        key="avg_distance",
        name="Average Distance",
        icon="mdi:map-marker-distance",
        native_unit_of_measurement=UnitOfLength.KILOMETERS,
        device_class=SensorDeviceClass.DISTANCE,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda data: data.avg_distance_km,
    ),
    WSPRSensorEntityDescription(
        key="avg_snr",
        name="Average SNR",
        icon="mdi:signal",
        native_unit_of_measurement="dB",
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda data: data.avg_snr,
    ),
    WSPRSensorEntityDescription(
        key="min_snr",
        name="Min SNR",
        icon="mdi:signal",
        native_unit_of_measurement="dB",
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda data: data.min_snr,
    ),
    WSPRSensorEntityDescription(
        key="max_snr",
        name="Max SNR",
        icon="mdi:signal",
        native_unit_of_measurement="dB",
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda data: data.max_snr,
    ),
    WSPRSensorEntityDescription(
        key="avg_power",
        name="Average TX Power",
        icon="mdi:flash",
        native_unit_of_measurement="dBm",
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda data: data.avg_power,
    ),
    WSPRSensorEntityDescription(
        key="avg_power_watts",
        name="Average TX Power (Watts)",
        icon="mdi:lightning-bolt",
        native_unit_of_measurement="W",
        device_class=SensorDeviceClass.POWER,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda data: data.avg_power_watts,
    ),
    WSPRSensorEntityDescription(
        key="spots_per_hour",
        name="Spots per Hour",
        icon="mdi:clock-fast",
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda data: data.spots_per_hour,
    ),
    WSPRSensorEntityDescription(
        key="spots_last_hour",
        name="Spots (Last Hour)",
        icon="mdi:history",
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda data: data.spots_last_hour,
    ),
    WSPRSensorEntityDescription(
        key="farthest_station",
        name="Farthest Station",
        icon="mdi:earth",
        value_fn=lambda data: data.farthest_station or "None",
        attr_fn=lambda data: {"distance_km": data.farthest_station_distance},
    ),
    WSPRSensorEntityDescription(
        key="dx_ratio",
        name="DX Ratio",
        icon="mdi:percent",
        native_unit_of_measurement="%",
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda data: data.dx_ratio,
    ),
    WSPRSensorEntityDescription(
        key="propagation_score",
        name="Propagation Score",
        icon="mdi:chart-line",
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda data: data.propagation_score,
    ),
    WSPRSensorEntityDescription(
        key="feed_status",
        name="Feed Status",
        icon="mdi:cloud-check",
        value_fn=lambda data: data.health.feed_status,
        attr_fn=lambda data: {
            "reason": data.health.feed_status_reason,
            "latency": data.health.feed_latency,
            "total_fetches": data.health.total_fetches,
            "fetch_errors": data.health.fetch_errors,
        },
    ),
    # Global network statistics
    WSPRSensorEntityDescription(
        key="global_spots",
        name="Global Spots (15m)",
        icon="mdi:earth",
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda data: data.global_stats.total_spots,
        attr_fn=lambda data: {
            "unique_transmitters": data.global_stats.unique_transmitters,
            "unique_receivers": data.global_stats.unique_receivers,
            "most_active_band": data.global_stats.most_active_band,
            "most_active_mode": data.global_stats.most_active_mode,
        },
    ),
    WSPRSensorEntityDescription(
        key="global_max_distance",
        name="Global Max Distance",
        icon="mdi:map-marker-distance",
        native_unit_of_measurement=UnitOfLength.KILOMETERS,
        device_class=SensorDeviceClass.DISTANCE,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda data: data.global_stats.max_distance_km,
    ),
    WSPRSensorEntityDescription(
        key="global_avg_distance",
        name="Global Avg Distance",
        icon="mdi:map-marker-distance",
        native_unit_of_measurement=UnitOfLength.KILOMETERS,
        device_class=SensorDeviceClass.DISTANCE,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda data: data.global_stats.avg_distance_km,
    ),
    # Space weather
    WSPRSensorEntityDescription(
        key="kp_index",
        name="Kp Index",
        icon="mdi:weather-sunny-alert",
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda data: data.weather.kp_index,
        attr_fn=lambda data: {
            "description": "Geomagnetic activity (0-9 scale)",
            "status": "quiet" if data.weather.kp_index < 4 else "active" if data.weather.kp_index < 6 else "storm",
        },
    ),
    WSPRSensorEntityDescription(
        key="ap_index",
        name="Ap Index",
        icon="mdi:magnet",
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda data: data.weather.ap_index,
        attr_fn=lambda data: {
            "description": "Daily geomagnetic activity",
        },
    ),
    WSPRSensorEntityDescription(
        key="sunspot_count",
        name="Sunspot Count",
        icon="mdi:white-balance-sunny",
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda data: data.weather.sunspot_count,
        attr_fn=lambda data: {
            "description": "International Sunspot Number (ISN)",
        },
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up WSPR sensors from a config entry."""
    coordinator: WSPRCoordinator = hass.data[DOMAIN][entry.entry_id]
    callsign = entry.data.get(CONF_CALLSIGN, "").upper()

    entities: list[SensorEntity] = []

    # Add main sensors
    for description in SENSOR_DESCRIPTIONS:
        entities.append(WSPRSensor(coordinator, description, callsign))

    # Add per-band spot count sensors
    for band in HF_BANDS:
        entities.append(WSPRBandSensor(coordinator, band, callsign))

    async_add_entities(entities)


class WSPRSensor(CoordinatorEntity[WSPRCoordinator], SensorEntity):
    """Representation of a WSPR sensor."""

    entity_description: WSPRSensorEntityDescription
    _attr_has_entity_name = True

    def __init__(
        self,
        coordinator: WSPRCoordinator,
        description: WSPRSensorEntityDescription,
        callsign: str,
    ) -> None:
        """Initialize the sensor."""
        super().__init__(coordinator)
        self.entity_description = description
        self._callsign = callsign
        self._attr_unique_id = f"{DOMAIN}_{callsign}_{description.key}".lower()

    @property
    def device_info(self) -> DeviceInfo:
        """Return device info."""
        return DeviceInfo(
            identifiers={(DOMAIN, self._callsign)},
            name=f"WSPR {self._callsign}",
            manufacturer="WSPR.live",
            model="WSPR Monitor",
            sw_version="1.0.0",
            configuration_url="https://wspr.live",
        )

    @property
    def native_value(self) -> Any:
        """Return the state of the sensor."""
        return self.entity_description.value_fn(self.coordinator.data)

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """Return extra state attributes."""
        if self.entity_description.attr_fn:
            return self.entity_description.attr_fn(self.coordinator.data)
        return None


class WSPRBandSensor(CoordinatorEntity[WSPRCoordinator], SensorEntity):
    """Representation of a per-band WSPR sensor."""

    _attr_has_entity_name = True
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_icon = "mdi:sine-wave"

    def __init__(
        self,
        coordinator: WSPRCoordinator,
        band: str,
        callsign: str,
    ) -> None:
        """Initialize the sensor."""
        super().__init__(coordinator)
        self._band = band
        self._callsign = callsign
        self._attr_unique_id = f"{DOMAIN}_{callsign}_band_{band}".lower()
        self._attr_name = f"{band} Spots"

    @property
    def device_info(self) -> DeviceInfo:
        """Return device info."""
        return DeviceInfo(
            identifiers={(DOMAIN, self._callsign)},
            name=f"WSPR {self._callsign}",
            manufacturer="WSPR.live",
            model="WSPR Monitor",
            sw_version="1.0.0",
            configuration_url="https://wspr.live",
        )

    @property
    def native_value(self) -> int:
        """Return the spot count for this band."""
        band_stats = self.coordinator.data.band_stats.get(self._band)
        return band_stats.spots if band_stats else 0

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """Return extra state attributes."""
        band_stats = self.coordinator.data.band_stats.get(self._band)
        if not band_stats or band_stats.spots == 0:
            return None
        return {
            "unique_stations": band_stats.unique_stations,
            "avg_snr": band_stats.avg_snr,
            "min_snr": band_stats.min_snr,
            "max_snr": band_stats.max_snr,
            "avg_distance_km": band_stats.avg_distance_km,
            "max_distance_km": band_stats.max_distance_km,
            "avg_power_dbm": band_stats.avg_power,
        }
