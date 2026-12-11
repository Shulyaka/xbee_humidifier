"""Test core lib."""

from unittest import mock

import pytest
from mock_time import sleep_ms

from tests import mock_micropython

with mock_micropython():
    from lib import core


def test_subscription(caplog):
    """Test Sensor class subscriptions."""
    entity = core.Sensor()
    assert entity._triggers == []

    callback = mock.MagicMock()
    unsubscribe = entity.subscribe(callback)
    entity.state = 42

    callback.assert_called_once_with(42)

    callback.reset_mock()
    entity.unsubscribe(unsubscribe)
    assert entity._triggers == []

    entity.state = 21
    assert callback.call_count == 0

    with pytest.raises(ValueError) as excinfo:
        entity.unsubscribe(unsubscribe)

    assert str(excinfo.value) == "list.remove(x): x not in list"

    def callback_exception(value):
        raise RuntimeError("Test callback exception")

    entity.subscribe(callback_exception)
    entity.state = 84

    assert "Test callback exception" in caplog.text


def test_virtual_switch():
    """Test Switch class."""

    assert not core.Switch().state
    assert core.Switch(True).state
    assert not core.Switch(False).state
    assert core.Switch(1).state
    assert core.Switch(3).state

    switch = core.Switch(False)

    callback = mock.MagicMock()
    switch.subscribe(callback)

    switch.state = True
    assert switch.state
    callback.assert_called_once_with(True)


def test_virtual_sensor():
    """Test Sensor class."""

    assert core.Sensor().state is None
    assert core.Sensor(True).state
    assert not core.Sensor(False).state
    assert core.Sensor(1).state == 1
    assert core.Sensor(3).state == 3

    core.main_loop.reset()
    sensor = core.Sensor(0)
    callback = mock.MagicMock()
    sensor.subscribe(callback)
    assert core.main_loop.next_run is None
    callback.assert_not_called()

    sensor.state = 123
    assert sensor.state == 123
    callback.assert_called_once_with(123)

    callback.reset_mock()
    sensor.update()
    callback.assert_called_once_with(123)


def test_scheduled_read_recovery(caplog):
    """Failed reads leave the cache alone and polling continues."""

    class Probe(core.Sensor):
        _get = mock.Mock(
            side_effect=[RuntimeError("Bad read"), 27, RuntimeError("Bad read"), 28]
        )

    core.main_loop.reset()
    probe = Probe(period=500)
    callback = mock.Mock()
    probe.subscribe(callback)
    probe._get.assert_not_called()

    core.main_loop.run_once()
    assert "Bad read" in caplog.text
    assert probe.state is None
    callback.assert_not_called()

    for expected in (27, 27, 28):
        sleep_ms(500)
        core.main_loop.run_once()
        assert probe.state == expected
    assert callback.call_args_list == [mock.call(27), mock.call(28)]


def test_one_shot_sensor():
    """Disabling polling still schedules one initial hardware read."""

    class Probe(core.Sensor):
        _period = 500
        _get = mock.Mock(return_value=27)

    core.main_loop.reset()
    probe = Probe(period=0)
    assert probe.state is None
    probe._get.assert_not_called()
    assert core.main_loop.run_once() is None
    assert probe.state == 27
    sleep_ms(500)
    core.main_loop.run_once()
    probe._get.assert_called_once_with()
