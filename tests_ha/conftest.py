"""Global fixtures for xbee_humidifier integration."""

import json
import logging
from collections.abc import Iterator
from functools import partial
from unittest.mock import DEFAULT, MagicMock, patch

import pytest
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import device_registry as dr
from pytest_homeassistant.common import MockConfigEntry

from custom_components.xbee_humidifier.const import DOMAIN

from .const import IEEE, MOCK_CONFIG, MOCK_OPTIONS


@pytest.fixture(autouse=True)
def zha_device(
    hass: HomeAssistant, device_registry: dr.DeviceRegistry
) -> Iterator[dr.DeviceEntry]:
    """Provide the physical XBee device owned by a loaded ZHA config entry."""
    entry = MockConfigEntry(
        domain="zha", entry_id="test_zha", state=ConfigEntryState.LOADED
    )
    entry.add_to_hass(hass)
    # ZHA setup must not replace our simulated command service with a real gateway.
    with patch("homeassistant.components.zha.async_setup", return_value=True):
        yield device_registry.async_get_or_create(
            config_entry_id=entry.entry_id, identifiers={("zha", IEEE)}, name="XBee"
        )
    entry.mock_state(hass, ConfigEntryState.NOT_LOADED)


# This fixture enables loading custom integrations in all tests.
# Remove to enable selective use of this fixture
@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(recorder_mock, enable_custom_integrations):
    """Enable custom integrations and suppress unwanted logging."""
    for name in ["sqlalchemy.engine.Engine", "homeassistant.components.recorder"]:
        logging.getLogger(name).setLevel(logging.ERROR)
    yield


# This fixture is used to prevent HomeAssistant from attempting to create and dismiss
# persistent notifications. These calls would fail without this fixture since the
# persistent_notification integration is never loaded during a test.
@pytest.fixture(name="skip_notifications", autouse=True)
def skip_notifications_fixture():
    """Skip notification calls."""
    with patch("homeassistant.components.persistent_notification.async_create"), patch(
        "homeassistant.components.persistent_notification.async_dismiss"
    ):
        yield


# This is used to access calls and configure command responses
calls = []
cached_values = {}


_NO_ARGS = "no args"


def _cmd_handler(cmd, args=_NO_ARGS):
    number = None
    if isinstance(args, list):
        if args and isinstance(args[0], int):
            number = args[0]
            args = args[1:]
        if len(args) == 1:
            args = args[0]
        elif not args:
            args = _NO_ARGS
    elif isinstance(args, dict):
        if "number" in args:
            number = args.pop("number")
        if len(args) == 1:
            args = args.values()[0]
        elif not args:
            args = _NO_ARGS
    elif isinstance(args, int) and cmd in (
        "sav_hum",
        "available",
        "hum",
        "target_hum",
        "mode",
        "cur_hum",
        "valve",
        "zone",
    ):
        number = args
        args = _NO_ARGS

    if args == _NO_ARGS:
        if number is not None and cmd in cached_values and number in cached_values[cmd]:
            return cached_values[cmd][number]
        return DEFAULT

    if number is not None:
        cached_values.setdefault(cmd, {})[number] = args
    else:
        commands[cmd].return_value = args
    return "OK"


commands = {
    "sav_hum": MagicMock(side_effect=partial(_cmd_handler, "sav_hum")),
    "available": MagicMock(),
    "hum": MagicMock(side_effect=partial(_cmd_handler, "hum")),
    "target_hum": MagicMock(side_effect=partial(_cmd_handler, "target_hum")),
    "mode": MagicMock(side_effect=partial(_cmd_handler, "mode")),
    "cur_hum": MagicMock(side_effect=partial(_cmd_handler, "cur_hum")),
    "atcmd": MagicMock(),
    "pump_temp": MagicMock(),
    "pressure_in": MagicMock(),
    "valve": MagicMock(side_effect=partial(_cmd_handler, "valve")),
    "pump": MagicMock(side_effect=partial(_cmd_handler, "pump")),
    "pump_block": MagicMock(side_effect=partial(_cmd_handler, "pump_block")),
    "fan": MagicMock(side_effect=partial(_cmd_handler, "fan")),
    "aux_led": MagicMock(side_effect=partial(_cmd_handler, "aux_led")),
    "pump_speed": MagicMock(side_effect=partial(_cmd_handler, "pump_speed")),
    "uptime": MagicMock(side_effect=partial(_cmd_handler, "uptime")),
    "reset_cause": MagicMock(),
    "zone": MagicMock(side_effect=partial(_cmd_handler, "zone")),
}

nonce = 1


# This fixture enables two-way communication with the device. The calls are logged
# in the calls array. The command responses can be configured with command dict.
@pytest.fixture(name="data_from_device")
def data_from_device_fixture(hass: HomeAssistant):
    """Configure fake two-way communication."""
    for x in commands.values():
        x.reset_mock()

    cached_values.clear()

    commands["atcmd"].return_value = (
        "XBee3-PRO Zigbee 3.0 TH RELE: 1014\rBuild: Jan 15 2025 16:42:26\r"
        "HV: 4247\rBootloader: 1B2 Compiler: 9020004\rStack: 7250\rOK\x00"
    )
    commands["sav_hum"].return_value = 35
    commands["available"].return_value = False
    commands["hum"].return_value = False
    commands["target_hum"].return_value = 50
    commands["mode"].return_value = "normal"
    commands["cur_hum"].return_value = None
    commands["pump_temp"].return_value = 31
    commands["pressure_in"].return_value = 3879
    commands["valve"].return_value = False
    commands["pump"].return_value = False
    commands["pump_block"].return_value = False
    commands["fan"].return_value = False
    commands["aux_led"].return_value = False
    commands["pump_speed"].return_value = 252
    commands["uptime"].return_value = -10
    commands["reset_cause"].return_value = 6
    commands["zone"].return_value = False

    def data_from_device(hass, ieee, data):
        """Simulate receiving data from device."""
        # ZHA emits lowercase IEEE addresses regardless of the request's casing.
        ieee = ieee.lower()
        hass.bus.async_fire(
            "zha_event",
            {
                "device_ieee": ieee,
                "unique_id": ieee + ":232:0x0008",
                "device_id": "abcdef01234567899876543210fedcba",
                "endpoint_id": 232,
                "cluster_id": 8,
                "command": "receive_data",
                "args": {"data": json.dumps(data)},
            },
        )

    @callback
    def log_call(call):
        """Log service calls."""
        calls.append(call)
        data = json.loads(call.data["params"]["data"])
        cmd = data["cmd"]
        if cmd not in commands:
            commands[cmd] = MagicMock(return_value="OK")
        if "args" in data:
            response = commands[cmd](data["args"])
        else:
            response = commands[cmd]()
        data_from_device(
            hass, call.data["ieee"], {cmd + "_resp": response, "nonce": nonce}
        )

    hass.services.async_register("zha", "issue_zigbee_cluster_command", log_call)

    calls.clear()

    yield data_from_device

    hass.services.async_remove("zha", "issue_zigbee_cluster_command")


# This fixture loads and unloads the test config entry
@pytest.fixture
async def test_config_entry(hass: HomeAssistant):
    """Load and unload hass config entry."""

    config_entry = MockConfigEntry(
        domain=DOMAIN, data=MOCK_CONFIG, options=MOCK_OPTIONS, entry_id="test"
    )

    await hass.config_entries.async_add(config_entry)
    await hass.async_block_till_done()

    yield config_entry

    await hass.config_entries.async_remove(config_entry.entry_id)
    await hass.async_block_till_done()
