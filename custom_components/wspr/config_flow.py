"""Config flow for WSPR HA Bridge integration."""

from __future__ import annotations

import logging
import re
from typing import Any

import aiohttp
import voluptuous as vol
from homeassistant.config_entries import ConfigEntry, ConfigFlow, OptionsFlow
from homeassistant.core import HomeAssistant, callback
from homeassistant.data_entry_flow import FlowResult
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import (
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
)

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
    DEFAULT_DIRECTION,
    DEFAULT_ENABLE_GLOBAL_STATS,
    DEFAULT_POLL_INTERVAL,
    DIRECTION_DUAL,
    DIRECTION_RX,
    DIRECTION_TX,
    DOMAIN,
    HF_BANDS,
    WSPR_LIVE_URL,
)
from .coordinator import country_filter, is_country_code

_LOGGER = logging.getLogger(__name__)

# The callsign goes into the query to WSPR.live, so allow only letters, digits, and the
# separators seen there: EA8/W1ABC, W1ABC/P, W1ABC-1 and SDR_W1ABC.
CALLSIGN_REGEX = re.compile(r"[A-Z0-9]+(?:[/_-][A-Z0-9]+)*")
CALLSIGN_MAX_LENGTH = 20

DIRECTION_OPTIONS = {
    DIRECTION_RX: "RX - Who received your signal",
    DIRECTION_TX: "TX - Who you received",
    DIRECTION_DUAL: "Dual - Both directions",
}


async def validate_callsign(hass: HomeAssistant, callsign: str) -> dict[str, Any]:
    """Validate the callsign by checking WSPR.live."""
    callsign = callsign.upper().strip()

    if not callsign:
        return {"error": "callsign_empty"}
    if len(callsign) > CALLSIGN_MAX_LENGTH or not CALLSIGN_REGEX.fullmatch(callsign):
        return {"error": "invalid_callsign"}

    # Test WSPR.live connectivity and check for recent spots
    query = f"""
        SELECT count() as cnt FROM rx
        WHERE (tx_sign = '{callsign}' OR rx_sign = '{callsign}')
          AND time > now() - INTERVAL 7 DAY
        FORMAT JSON
    """

    try:
        async with async_get_clientsession(hass).get(
            WSPR_LIVE_URL,
            params={"query": query.strip()},
            timeout=aiohttp.ClientTimeout(total=15),
        ) as response:
            response.raise_for_status()
            data = await response.json()

        rows = data.get("data", [])
        if rows and rows[0].get("cnt", 0) > 0:
            return {"callsign": callsign, "spots": rows[0]["cnt"]}
        else:
            # No spots found, but callsign format might be valid
            return {"callsign": callsign, "spots": 0, "warning": "no_recent_spots"}

    except aiohttp.ClientError as err:
        _LOGGER.error("WSPR.live connection error: %s", err)
        return {"error": "cannot_connect"}
    except Exception as err:
        _LOGGER.error("Validation error: %s", err)
        return {"error": "unknown"}


class WSPRConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle a config flow for WSPR HA Bridge."""

    VERSION = 1

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        """Handle the initial step."""
        errors: dict[str, str] = {}

        if user_input is not None:
            callsign = user_input.get(CONF_CALLSIGN, "").upper().strip()

            # Check if already configured
            await self.async_set_unique_id(callsign.lower())
            self._abort_if_unique_id_configured()

            # Validate callsign
            result = await validate_callsign(self.hass, callsign)

            if "error" in result:
                errors["base"] = result["error"]
            else:
                # Create entry
                return self.async_create_entry(
                    title=f"WSPR {callsign}",
                    data={
                        CONF_CALLSIGN: callsign,
                        CONF_DIRECTION: user_input.get(CONF_DIRECTION, DEFAULT_DIRECTION),
                    },
                )

        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_CALLSIGN): str,
                    vol.Required(CONF_DIRECTION, default=DEFAULT_DIRECTION): vol.In(
                        DIRECTION_OPTIONS
                    ),
                }
            ),
            errors=errors,
        )

    @staticmethod
    @callback
    def async_get_options_flow(_config_entry: ConfigEntry) -> OptionsFlow:
        """Get the options flow for this handler."""
        return WSPROptionsFlow()


class WSPROptionsFlow(OptionsFlow):
    """Handle options flow for WSPR HA Bridge."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        """Handle options flow."""
        errors: dict[str, str] = {}
        if user_input is not None:
            # Convert comma-separated strings to lists for filters
            processed_input = dict(user_input)
            for key in [CONF_CALLSIGN_ALLOW, CONF_CALLSIGN_BLOCK, CONF_COUNTRY_ALLOW, CONF_COUNTRY_BLOCK]:
                if key in processed_input and isinstance(processed_input[key], str):
                    items = [item.strip().upper() for item in processed_input[key].split(",") if item.strip()]
                    processed_input[key] = items
            for key in (CONF_COUNTRY_ALLOW, CONF_COUNTRY_BLOCK):
                if any(map(is_country_code, country_filter(processed_input.get(key, [])))):
                    errors[key] = "country_code"
            if not errors:
                return self.async_create_entry(title="", data=processed_input)
            options = processed_input
        else:
            options = self.config_entry.options

        # A suggested value, unlike a default, can be cleared
        def text_list(key: str) -> vol.Optional:
            suggested = {"suggested_value": ", ".join(options.get(key, []))}
            return vol.Optional(key, description=suggested)

        # Band filter options
        band_options = [{"value": band, "label": band} for band in HF_BANDS]

        return self.async_show_form(
            step_id="init",
            data_schema=vol.Schema(
                {
                    vol.Optional(
                        CONF_POLL_INTERVAL,
                        default=options.get(CONF_POLL_INTERVAL, DEFAULT_POLL_INTERVAL),
                    ): vol.All(vol.Coerce(int), vol.Range(min=60, max=600)),
                    vol.Optional(
                        CONF_MIN_DISTANCE,
                        default=options.get(CONF_MIN_DISTANCE, 0),
                    ): vol.Coerce(int),
                    vol.Optional(
                        CONF_MAX_DISTANCE,
                        default=options.get(CONF_MAX_DISTANCE, 0),
                    ): vol.Coerce(int),
                    vol.Optional(
                        CONF_BAND_FILTER,
                        default=options.get(CONF_BAND_FILTER, []),
                    ): SelectSelector(
                        SelectSelectorConfig(
                            options=band_options,
                            multiple=True,
                            mode=SelectSelectorMode.DROPDOWN,
                        )
                    ),
                    text_list(CONF_CALLSIGN_ALLOW): str,
                    text_list(CONF_CALLSIGN_BLOCK): str,
                    text_list(CONF_COUNTRY_ALLOW): str,
                    text_list(CONF_COUNTRY_BLOCK): str,
                    vol.Optional(
                        CONF_ENABLE_GLOBAL_STATS,
                        default=options.get(CONF_ENABLE_GLOBAL_STATS, DEFAULT_ENABLE_GLOBAL_STATS),
                    ): bool,
                }
            ),
            errors=errors,
        )
