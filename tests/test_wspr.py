"""The filters, the global figures and the setup form, through the integration's own code."""

from __future__ import annotations

import importlib.util
import json
import sys
import time
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace

import aiohttp
import pytest
from homeassistant.config_entries import SOURCE_USER
from homeassistant.data_entry_flow import FlowResultType
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.wspr import config_flow, coordinator
from custom_components.wspr.const import DOMAIN
from custom_components.wspr.sensor import SENSOR_DESCRIPTIONS

ME = "W1ABC"
# What pyhamtools returns: the DXCC number is an int
COUNTRIES = {
    "W1ABC": (291, "United States"),
    "K2XYZ": (291, "United States"),
    "DL1ABC": (230, "Fed. Rep. of Germany"),
    "JA1ABC": (339, "Japan"),
    "EA8/DL1ABC": (29, "Canary Islands"),
    "DL1ABC/MM": (999, "MARITIME MOBILE"),
    "DL1ABC/AM": (998, "AIRCAFT MOBILE"),
}
GLOBAL = {"total_spots": 5000, "unique_tx": 900, "unique_rx": 700, "max_dist": 18000, "avg_dist": 2100.5}


class FakeCallinfo:
    def get_all(self, callsign):
        adif, country = COUNTRIES[callsign]  # KeyError for unknown calls, like pyhamtools
        return {"adif": adif, "country": country, "continent": "XX"}


class Wspr:
    """Stands in for WSPR.live."""

    def __init__(self):
        self.spots, self.global_ok, self.queries = [], True, []

    def add(self, tx, rx, age=60):
        when = datetime.fromtimestamp(time.time() - age, UTC).strftime("%Y-%m-%d %H:%M:%S")
        self.spots.append({
            "tx_sign": tx, "rx_sign": rx, "tx_loc": "FN42", "rx_loc": "JO62", "snr": -20, "power": 23,
            "frequency": 14097100, "drift": 0, "distance": 6000, "band": 14, "code": 1, "time": when,
        })

    def answer(self, query):
        self.queries.append(query)
        if "tx_loc" in query:
            return self.spots
        if "cnt" in query:
            return [{"cnt": 3}]
        if not self.global_ok:
            raise aiohttp.ClientConnectionError("down")
        return [GLOBAL] if "uniqExact" in query else [{"band": 7, "code": 1, "c": 9}]


@pytest.fixture
def wspr(monkeypatch):
    live = Wspr()

    class Session:
        @asynccontextmanager
        async def get(self, _url, params, timeout):
            rows = live.answer(params["query"])

            async def body():
                return {"data": rows}

            yield SimpleNamespace(raise_for_status=lambda: None, json=body)

    # Home Assistant's shared session, never one of our own
    for module in (coordinator, config_flow):
        monkeypatch.setattr(module, "async_get_clientsession", lambda _hass: Session())
    monkeypatch.setattr(coordinator, "HAS_PYHAMTOOLS", True)
    monkeypatch.setattr(coordinator.WSPRCoordinator, "_setup_dxcc", staticmethod(FakeCallinfo))
    return live


async def _run(hass, direction="rx", **options):
    entry = MockConfigEntry(domain=DOMAIN, data={"callsign": ME, "direction": direction}, options=options)
    entry.add_to_hass(hass)
    coord = coordinator.WSPRCoordinator(hass, entry)
    await coord.async_refresh()
    assert coord.last_update_success
    return coord


# ---------------------------------------------------------------- country filters
@pytest.mark.parametrize(
    ("options", "heard_by"),
    [
        ({}, {"DL1ABC", "JA1ABC", "K2XYZ", "XX9XX"}),
        ({"country_allow": ["JAPAN"]}, {"JA1ABC"}),
        ({"country_allow": ["Japan", "230"]}, {"JA1ABC", "DL1ABC"}),
        ({"country_allow": ["0339"]}, {"JA1ABC"}),
        ({"country_block": ["FED. REP. OF GERMANY"]}, {"JA1ABC", "K2XYZ", "XX9XX"}),
        ({"country_block": ["339"]}, {"DL1ABC", "K2XYZ", "XX9XX"}),
        # The user's own country: only the other station counts
        ({"country_allow": ["UNITED STATES"]}, {"K2XYZ"}),
        ({"country_block": ["291"]}, {"DL1ABC", "JA1ABC", "XX9XX"}),
        # Block wins, and a station whose country is unknown is not on an allow list
        ({"country_allow": ["JAPAN", "230"], "country_block": ["JAPAN"]}, {"DL1ABC"}),
    ],
)
@pytest.mark.parametrize("direction", ["rx", "tx"])
async def test_country_filters(hass, wspr, options, heard_by, direction) -> None:
    for other in ("DL1ABC", "JA1ABC", "K2XYZ", "XX9XX"):
        wspr.add(*((ME, other) if direction == "rx" else (other, ME)))
    coord = await _run(hass, direction, **options)
    others = {s.rx_callsign if direction == "rx" else s.tx_callsign for s in coord.data.spots}
    assert others == heard_by


async def test_old_country_codes_are_pointed_out(hass, wspr, caplog) -> None:
    await _run(hass, country_allow=["US", "JAPAN"], country_block=["DEU", "230"])
    messages = [r.getMessage() for r in caplog.records if r.levelname == "WARNING"]
    assert any("country filters contain DEU, US, which cannot match" in m for m in messages)


async def test_valid_filters_give_no_warning(hass, wspr, caplog) -> None:
    await _run(hass, country_allow=["JAPAN", "1"], country_block=["CUBA"])
    assert "cannot match" not in caplog.text


async def test_country_filter_in_both_directions(hass, wspr) -> None:
    for other in ("JA1ABC", "DL1ABC", "K2XYZ"):
        wspr.add(ME, other)
        wspr.add(other, ME)
    coord = await _run(hass, "dual", country_block=["291", "JAPAN"])
    pairs = {(s.tx_callsign, s.rx_callsign) for s in coord.data.spots}
    assert pairs == {(ME, "DL1ABC"), ("DL1ABC", ME)}


async def test_spots_from_before_the_country_file_are_filtered_again(hass, wspr, monkeypatch) -> None:
    lookups = iter([LookupError(), FakeCallinfo()])

    def flaky():
        found = next(lookups)
        if isinstance(found, Exception):
            raise found
        return found

    monkeypatch.setattr(coordinator.WSPRCoordinator, "_setup_dxcc", staticmethod(flaky))
    wspr.add(ME, "JA1ABC")
    wspr.add("DL1ABC", ME)
    coord = await _run(hass, "dual", country_block=["JAPAN"])
    assert len(coord.data.spots) == 2, "unknown countries are not blocked"
    coord._last_poll_time = 0
    await coord.async_refresh()
    (spot,) = coord.data.spots
    assert (spot.tx_country, spot.tx_dxcc, spot.tx_continent) == ("Fed. Rep. of Germany", "230", "XX")
    assert (spot.rx_country, spot.rx_dxcc) == ("United States", "291")


async def test_the_country_file_is_tried_again(hass, wspr, caplog, monkeypatch) -> None:
    attempts = []

    def flaky():
        attempts.append(1)
        if len(attempts) < 3:
            raise LookupError  # what pyhamtools raises, without any text
        return FakeCallinfo()

    monkeypatch.setattr(coordinator.WSPRCoordinator, "_setup_dxcc", staticmethod(flaky))
    wspr.add(ME, "JA1ABC")
    coord = await _run(hass, country_allow=["JAPAN"])
    assert coord.data.spots == []
    await coord.async_refresh()
    assert len(attempts) == 1, "only together with a poll"
    for _ in range(3):
        coord._last_poll_time = 0
        wspr.add(ME, "JA1ABC", age=60 + 120 * len(wspr.spots))
        await coord.async_refresh()
    assert len(attempts) == 3, "and not again once it worked"
    assert coord.data.spots and {s.rx_country for s in coord.data.spots} == {"Japan"}
    warnings = [r.getMessage() for r in caplog.records if r.levelname == "WARNING"]
    assert [w for w in warnings if "country file" in w] == [
        "Could not download the country file (LookupError), so countries are unknown for now. Trying again at every poll"
    ]


# ---------------------------------------------------------------- global figures
def _state(coord, key):
    return next(d for d in SENSOR_DESCRIPTIONS if d.key == key).value_fn(coord.data)


def _global(coord):
    return [_state(coord, k) for k in ("global_spots", "global_max_distance", "global_avg_distance")]


@pytest.mark.parametrize("age", [None, 1800, 60], ids=["no spots", "only old spots", "recent spots"])
async def test_global_figures_do_not_depend_on_your_spots(hass, wspr, age) -> None:
    if age:
        wspr.add(ME, "DL1ABC", age)
    coord = await _run(hass)
    assert _state(coord, "total_spots") == (1 if age else 0)
    assert _global(coord) == [5000, 18000, 2100.5]


async def test_global_figures_are_unknown_until_there_are_any(hass, wspr) -> None:
    wspr.global_ok = False
    coord = await _run(hass)
    assert _global(coord) == [None, None, None]


async def test_global_figures_survive_a_failed_fetch(hass, wspr) -> None:
    coord = await _run(hass)
    wspr.global_ok = False
    coord._last_global_poll_time = 0
    await coord.async_refresh()
    assert _global(coord) == [5000, 18000, 2100.5]


async def test_global_distances_are_unknown_without_any_spots(hass, wspr, caplog) -> None:
    coord = await _run(hass)
    # What WSPR.live answers when it has nothing for the last 15 minutes
    nothing = {"total_spots": 0, "unique_tx": 0, "unique_rx": 0, "max_dist": 0, "avg_dist": None}
    real = wspr.answer
    wspr.answer = lambda query: [nothing] if "uniqExact" in query else real(query)
    coord._last_global_poll_time = 0
    await coord.async_refresh()
    assert _global(coord) == [0, None, None]
    assert "Failed to fetch" not in caplog.text


async def test_global_figures_are_unknown_when_switched_off(hass, wspr) -> None:
    coord = await _run(hass, enable_global_stats=False)
    assert _global(coord) == [None, None, None]


# ---------------------------------------------------------------- forms
@pytest.fixture
def forms(hass, wspr, enable_custom_integrations, monkeypatch):
    async def fake_setup(_hass, _entry):
        return True

    monkeypatch.setattr("custom_components.wspr.async_setup_entry", fake_setup)
    return hass.config_entries


@pytest.mark.parametrize("callsign", ["W1ABC", " w1abc/p ", "EA8/DL1ABC", "VE6JY-1", "SDR_W1ABC", "3Y0J"])
async def test_callsigns_that_are_accepted(forms, wspr, callsign) -> None:
    form = await forms.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    result = await forms.flow.async_configure(form["flow_id"], {"callsign": callsign, "direction": "rx"})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"]["callsign"] == callsign.strip().upper()
    assert len(wspr.queries) == 1


@pytest.mark.parametrize(
    "callsign", ["X' OR '1'='1", "W1ABC'", "W1ABC\\", "W1 ABC", "W1ABC;", "/W1ABC", "W1ABC/", "W1ABC\nA", "Ä1ABC", "A" * 21]
)
async def test_callsigns_that_are_refused_are_never_sent(forms, wspr, callsign) -> None:
    form = await forms.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    result = await forms.flow.async_configure(form["flow_id"], {"callsign": callsign, "direction": "rx"})
    assert result["errors"] == {"base": "invalid_callsign"}
    assert not wspr.queries


async def _options(hass, forms, user_input, **existing):
    entry = MockConfigEntry(domain=DOMAIN, data={"callsign": ME}, options=existing)
    entry.add_to_hass(hass)
    form = await forms.options.async_init(entry.entry_id)
    return form, await forms.options.async_configure(form["flow_id"], user_input)


async def test_options_take_names_and_numbers(hass, forms) -> None:
    _form, result = await _options(hass, forms, {"country_allow": "United States, 230 ,", "country_block": "Japan"})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"]["country_allow"] == ["UNITED STATES", "230"]
    assert result["data"]["country_block"] == ["JAPAN"]


async def test_options_refuse_country_codes(hass, forms) -> None:
    _form, result = await _options(hass, forms, {"country_allow": "Japan", "country_block": "US, Japan", "poll_interval": 200})
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"country_block": "country_code"}
    shown = {str(key): key for key in result["data_schema"].schema}
    assert shown["country_block"].description == {"suggested_value": "US, JAPAN"}
    assert shown["poll_interval"].default() == 200


async def test_an_old_filter_can_be_cleared(hass, forms) -> None:
    form, result = await _options(hass, forms, {}, country_allow=["US"], callsign_block=["K1A"])
    shown = {str(key): key for key in form["data_schema"].schema}
    assert shown["country_allow"].description == {"suggested_value": "US"}
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert not result["data"].get("country_allow") and not result["data"].get("callsign_block")


def test_every_error_has_a_text() -> None:
    base = Path(config_flow.__file__).parent
    texts = [json.loads((base / n).read_text()) for n in ("strings.json", "translations/en.json")]
    assert texts[0] == texts[1]
    assert "invalid_callsign" in texts[0]["config"]["error"]
    assert "country_code" in texts[0]["options"]["error"]


# ---------------------------------------------------------------- Docker bridge
@pytest.fixture
def bridge(monkeypatch):
    """Load the Docker script itself, without MQTT and lookups."""
    root = Path(__file__).parent.parent

    def load(**env):
        for key, value in {"MY_CALLSIGN": ME, "HA_MQTT_BROKER": "127.0.0.1", **env}.items():
            monkeypatch.setenv(key, value)
        client = SimpleNamespace(Client=object)
        lookups = SimpleNamespace(LookupLib=lambda **_: None, Callinfo=lambda _lib: FakeCallinfo())
        locator = SimpleNamespace(
            calculate_distance=lambda *_: 6000, calculate_heading=lambda *_: 45, locator_to_latlong=lambda _: (0, 0)
        )
        for name, module in {
            "paho": SimpleNamespace(mqtt=SimpleNamespace(client=client)), "paho.mqtt": SimpleNamespace(client=client),
            "paho.mqtt.client": client, "pyhamtools": lookups, "pyhamtools.locator": locator,
        }.items():
            monkeypatch.setitem(sys.modules, name, module)
        monkeypatch.delitem(sys.modules, "config", raising=False)
        monkeypatch.syspath_prepend(str(root))
        spec = importlib.util.spec_from_file_location("wspr_bridge", root / "wspr-ha-bridge.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        module.ha_client = SimpleNamespace(is_connected=lambda: False)
        return module

    yield load
    sys.modules.pop("config", None)


@pytest.mark.parametrize(
    ("env", "shown"),
    [
        ({}, {"DL1ABC", "JA1ABC", "K2XYZ"}),
        ({"SPOT_ALLOW_COUNTRIES": "339, fed. rep. of germany"}, {"JA1ABC", "DL1ABC"}),
        ({"SPOT_ALLOW_COUNTRIES": "291"}, {"K2XYZ"}),
        ({"SPOT_FILTERED_COUNTRIES": "United States"}, {"DL1ABC", "JA1ABC"}),
    ],
)
@pytest.mark.parametrize("direction", ["rx", "tx"])
def test_docker_country_filters(bridge, wspr, env, shown, direction) -> None:
    module = bridge(**env)
    for other in ("DL1ABC", "JA1ABC", "K2XYZ"):
        wspr.add(*((ME, other) if direction == "rx" else (other, ME)))
    for spot in wspr.spots:
        module.process_spot(spot, direction)
    key = "receiver" if direction == "rx" else "sender"
    assert {s[key] for s in module.spot_session_stats.values()} == shown


def test_docker_country_file_is_tried_again(bridge, wspr, monkeypatch) -> None:
    module = bridge(SPOT_ALLOW_COUNTRIES="Japan", SCRIPT_DIRECTION="rx")
    attempts = []

    def flaky(**_):
        attempts.append(1)
        if len(attempts) == 1:
            raise LookupError

    monkeypatch.setattr(module, "LookupLib", flaky)
    monkeypatch.setattr(module, "fetch_wspr_spots", lambda *_, **__: wspr.spots)
    monkeypatch.setattr(module.threading, "Timer", lambda *_: SimpleNamespace(start=lambda: None))
    module.callinfo, module.pyhamtools_lookups_ok = None, False
    # Asked once per poll, and once more for each spot that passes the filters
    connected = iter([True, True, False, True, False])
    module.ha_client = SimpleNamespace(is_connected=lambda: next(connected))
    shown = []
    for minute in (2, 4, 6):
        wspr.spots = []
        wspr.add(ME, "JA1ABC", age=minute * 60)
        module.poll_wspr_live()
        shown.append(len(module.spot_session_stats))
    assert shown == [0, 1, 1]
    assert len(attempts) == 2


@pytest.mark.parametrize(("country", "shown"), [("Canary Islands", 1), ("230", 0)])
def test_docker_portable_station_counts_where_it_operates(bridge, wspr, country, shown) -> None:
    module = bridge(SPOT_ALLOW_COUNTRIES=country)
    wspr.add(ME, "EA8/DL1ABC")
    wspr.add("EA8/DL1ABC", ME)
    for spot, direction in zip(wspr.spots, ("rx", "tx"), strict=True):
        module.process_spot(spot, direction)
    assert len(module.spot_session_stats) == 2 * shown


@pytest.mark.parametrize("direction", ["rx", "tx"])
def test_docker_country_count(bridge, wspr, monkeypatch, direction) -> None:
    module = bridge(SCRIPT_DIRECTION=direction)
    for other in ("JA1ABC", "K2XYZ", "EA8/DL1ABC", "DL1ABC/MM", "DL1ABC/AM", "XX9XX"):
        wspr.add(*((ME, other) if direction == "rx" else (other, ME)))
    for spot in wspr.spots:
        module.process_spot(spot, direction)
    published = {}
    monkeypatch.setattr(module, "publish_mqtt", lambda _c, topic, payload, **_: published.update({topic: payload}))
    monkeypatch.setattr(module.threading, "Timer", lambda *_: SimpleNamespace(start=lambda: None))
    monkeypatch.setattr(module.time, "sleep", lambda _s: None)
    module.ha_client = SimpleNamespace(is_connected=lambda: True)
    module.update_band_stats_task()
    counts = {t: p for t, p in published.items() if "countr" in t and t.endswith("state")}
    assert counts and {str(p) for p in counts.values()} == {"3"}, published


def test_docker_country_lookup(bridge) -> None:
    module = bridge()
    assert module.lookup_country("DL1ABC/QRP") == (230, "Fed. Rep. of Germany", "XX")  # falls back
    assert module.lookup_country("XX9XX") == module.lookup_country(None) == (None, None, None)
    module.callinfo = None
    assert module.lookup_country("DL1ABC") == (None, None, None)
