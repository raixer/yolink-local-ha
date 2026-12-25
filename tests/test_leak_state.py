"""Leak states: what counts as wet, dry or unknown, and how Home Assistant classes it."""

from __future__ import annotations

import pytest
from homeassistant.components.binary_sensor import BinarySensorDeviceClass
from homeassistant.helpers.entity import EntityCategory
from yolink_test_helpers import make_coordinator, make_device

from custom_components.yolocal.binary_sensor import (
    YoLocalBinarySensor,
    YoLocalWaterMeterAlarmSensor,
)


def _coordinator_with(device, payload: dict):
    """Return a coordinator that holds one device and one getState reply."""
    coordinator = make_coordinator()
    coordinator._devices[device.device_id] = device
    coordinator._states[device.device_id] = coordinator._normalize_http_state(payload, device)
    return coordinator


def test_only_the_leak_alarm_is_a_moisture_sensor() -> None:
    """A valve's leak is shown with the leak sensors; its other alarms stay diagnostics."""
    coordinator = make_coordinator()
    device = make_device(device_type="WaterMeterController")
    entities = {
        key: YoLocalWaterMeterAlarmSensor(coordinator, device, key, key)
        for key in (
            "leak",
            "overrunAmount24H",
            "overrunDurationOnce",
            "overrunTimes24H",
            "reminder",
            "valveError",
        )
    }

    leak = entities.pop("leak")
    assert leak._attr_device_class == BinarySensorDeviceClass.MOISTURE
    assert leak._attr_entity_category is None
    # The unique ID decides which entity Home Assistant keeps: it must not change.
    assert leak.unique_id == f"{device.device_id}_alarm_leak"
    for entity in entities.values():
        assert entity._attr_device_class == BinarySensorDeviceClass.PROBLEM
        assert entity._attr_entity_category == EntityCategory.DIAGNOSTIC


@pytest.mark.parametrize(
    ("state", "wet"), [("normal", False), ("alert", True), ("full", True), (None, None)]
)
def test_leak_sensor_reads_alert_and_full_as_wet(state, wet) -> None:
    """Both states the cloud integration reads as wet are wet here."""
    device = make_device(device_type="LeakSensor")
    sensor = YoLocalBinarySensor(_coordinator_with(device, {"state": {"state": state}}), device)
    assert sensor.is_on is wet


@pytest.mark.parametrize("device_type", ["DoorSensor", "MotionSensor", "VibrationSensor"])
def test_full_means_nothing_on_other_sensors(device_type) -> None:
    """The extra wet state belongs to the leak sensor only."""
    device = make_device(device_type=device_type)
    sensor = YoLocalBinarySensor(_coordinator_with(device, {"state": {"state": "full"}}), device)
    assert sensor.is_on is False


@pytest.mark.parametrize(
    ("state", "alarm_state", "available"),
    [
        ("normal", {"detectorError": False}, True),
        ("normal", {"detectorError": True}, False),
        ("alert", {"detectorError": True}, True),
        ("full", {"detectorError": True}, True),
        ("normal", {"freezeError": True}, True),
        ("normal", None, True),
    ],
)
def test_leak_sensor_with_a_broken_detector_is_not_shown_as_dry(
    state, alarm_state, available
) -> None:
    """A dry report counts only from a working detector; a wet one always does."""
    device = make_device(device_type="LeakSensor")
    payload = {"online": True, "state": {"state": state}}
    if alarm_state is not None:
        payload["state"]["alarmState"] = alarm_state
    sensor = YoLocalBinarySensor(_coordinator_with(device, payload), device)
    assert sensor.available is available


def test_offline_leak_sensor_stays_unavailable() -> None:
    """A wet report does not make an offline sensor available."""
    device = make_device(device_type="LeakSensor")
    payload = {"online": False, "state": {"state": "alert", "alarmState": {"detectorError": True}}}
    assert YoLocalBinarySensor(_coordinator_with(device, payload), device).available is False
