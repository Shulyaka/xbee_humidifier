"""Test tosr lib."""

import importlib
from unittest.mock import MagicMock, patch

import pytest
from mock_time import sleep_ms

from tests import mock_micropython

with mock_micropython():
    import tosr
    from lib.mainloop import main_loop
    from tosr import TosrSwitch, TosrTemp, tosr_switch, tosr_temp
    from tosr0x import mock_temperature, mock_tosr


def test_tosr_import_error(caplog):
    """Test tosr import error on exception in tosr0x.Tosr0x init."""
    with (
        mock_micropython(),
        patch(
            "tosr0x.Tosr0x", side_effect=RuntimeError("Test exception on Tosr0x")
        ) as mock_tosr_2,
        pytest.raises(RuntimeError) as excinfo,
    ):
        importlib.reload(tosr)
    assert "Test exception on Tosr0x" in str(excinfo.value)
    assert "RuntimeError: Test exception on Tosr0x" in caplog.text
    mock_tosr_2.tosr0x_reset.assert_called_once_with()


def test_tosr_switch():
    """Test TosrSwitch class."""
    main_loop.reset()
    mock_tosr.get_relay_state.return_value = True
    tosr_switch[0].update()
    assert tosr_switch[0].state

    mock_tosr.get_relay_state.return_value = False
    tosr_switch[0].update()
    assert not tosr_switch[0].state

    mock_tosr.get_relay_state.reset_mock()
    mock_tosr.update.reset_mock()
    tosr_switch_2 = TosrSwitch(2)
    mock_tosr.get_relay_state.assert_not_called()
    mock_tosr.update.assert_not_called()
    main_loop.run_once()
    assert mock_tosr.get_relay_state.call_count == 1
    assert mock_tosr.update.call_count == 1
    sleep_ms(30000)
    main_loop.run_once()
    assert mock_tosr.get_relay_state.call_count == 2
    assert not tosr_switch_2.state
    assert mock_tosr.get_relay_state.call_count == 2
    assert mock_tosr.update.call_count == 2

    mock_tosr.get_relay_state.reset_mock()
    mock_tosr.update.reset_mock()
    callback = MagicMock()
    tosr_switch_2.subscribe(callback)
    sleep_ms(30000)
    main_loop.run_once()
    assert mock_tosr.update.call_count == 1
    assert mock_tosr.get_relay_state.call_count == 1
    assert callback.call_count == 0

    mock_tosr.get_relay_state.reset_mock()
    mock_tosr.update.reset_mock()
    mock_tosr.get_relay_state.return_value = True
    sleep_ms(30000)
    main_loop.run_once()
    assert mock_tosr.update.call_count == 1
    assert mock_tosr.get_relay_state.call_count == 1
    callback.assert_called_once_with(True)


def test_tosr_temp():
    """Test TosrTemp class."""
    main_loop.reset()
    mock_temperature.return_value = 42
    tosr_temp.update()
    assert tosr_temp.state == 42

    # Set up the test
    mock_temperature.reset_mock()
    mock_temperature.return_value = 10
    sensor = TosrTemp(period=500, lowpass=2500)
    callback = MagicMock()
    sensor.subscribe(callback)
    mock_temperature.assert_not_called()

    # Read the first sample on the first loop iteration.
    main_loop.run_once()
    callback.assert_called_once_with(10)
    mock_temperature.assert_called_once_with()
    assert sensor.state == 10

    # Test that sensor is not read too often
    callback.reset_mock()
    mock_temperature.reset_mock()
    main_loop.run_once()
    assert callback.call_count == 0
    assert mock_temperature.call_count == 0

    # Test that sensor is read after 500 ms
    sleep_ms(500)
    main_loop.run_once()
    callback.assert_not_called()
    assert sensor.state == 10
    mock_temperature.assert_called_once_with()

    # Test that callback is called if the change is above lowpass threshold
    callback.reset_mock()
    mock_temperature.reset_mock()
    mock_temperature.return_value = 15
    sleep_ms(500)
    main_loop.run_once()
    callback.assert_called_once_with(15)
    assert sensor.state == 15
    mock_temperature.assert_called_once_with()

    # Test that callback is not called if the change is below the lowpass threshold
    # but state returns the correct value
    callback.reset_mock()
    mock_temperature.reset_mock()
    mock_temperature.return_value = 15.0625
    sleep_ms(500)
    main_loop.run_once()
    assert callback.call_count == 0
    assert sensor.state == 15.0625
    mock_temperature.assert_called_once_with()

    # Test that the lowpass threshold is ignored on manual update
    mock_temperature.reset_mock()
    sensor.update()
    callback.assert_called_once_with(15.0625)
    assert sensor.state == 15.0625
    mock_temperature.assert_called_once_with()

    # Test that manual override is disabled
    sensor.state = 20
    assert sensor.state == 15.0625


@pytest.mark.parametrize("valid_temperature", [-55, -0.0625, 125])
def test_temperature_retry(monkeypatch, valid_temperature):
    """Accept an in-range sample after two out-of-range readings."""
    mock_temperature.reset_mock()
    monkeypatch.setattr(
        mock_temperature, "side_effect", [-55.0625, 125.0625, valid_temperature]
    )
    tosr_temp.update()
    assert tosr_temp.state == valid_temperature
    assert mock_temperature.call_count == 3


def test_temperature_out_of_range(monkeypatch):
    """Keep the last valid temperature when all three readings are out of range."""
    monkeypatch.setattr(mock_temperature, "side_effect", [29, -2033.875, 126, -60])
    tosr_temp.update()
    mock_temperature.reset_mock()
    with pytest.raises(RuntimeError, match="temperature out of range: -60"):
        tosr_temp.update()
    assert mock_temperature.call_count == 3
    assert tosr_temp.state == 29


def test_temperature_transport_error(monkeypatch):
    """Propagate an exhausted transport error without another sensor attempt."""
    mock_temperature.reset_mock()
    monkeypatch.setattr(
        mock_temperature, "side_effect", RuntimeError("Failed to get temperature")
    )
    with pytest.raises(RuntimeError, match="Failed to get temperature"):
        tosr_temp.update()
    mock_temperature.assert_called_once_with()
