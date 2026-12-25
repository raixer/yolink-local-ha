"""Signal strength of every device and the YS5018-UC temperature."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from yolink_test_helpers import make_coordinator, make_device

from custom_components.yolocal.sensor import (
    YoLocalSignalStrengthSensor,
    YoLocalTemperatureSensor,
    build_sensor_entities,
)

CAPTURES = Path(__file__).resolve().parents[1] / "captures/devices"


def _coordinator_with(device, payload: dict):
    """Return a coordinator that holds one device and one getState reply."""
    coordinator = make_coordinator()
    coordinator._devices[device.device_id] = device
    coordinator._states[device.device_id] = coordinator._normalize_http_state(payload, device)
    return coordinator


def _capture(name: str) -> dict:
    return json.loads((CAPTURES / name).read_text())["response"]["data"]


def _temperature_sensors(device, payload: dict) -> list[YoLocalTemperatureSensor]:
    return [
        entity
        for entity in build_sensor_entities(_coordinator_with(device, payload), device)
        if isinstance(entity, YoLocalTemperatureSensor)
    ]


def test_ys5018_temperature_from_the_capture() -> None:
    """The YS5018-UC sends its temperature next to `state`, in Celsius."""
    device = make_device(device_type="WaterMeterController", model="YS5018-UC")
    [sensor] = _temperature_sensors(device, _capture("WaterMeterController-2/http_initial.json"))
    assert sensor.unique_id == f"{device.device_id}_temperature"
    assert sensor.native_value == 25.2


@pytest.mark.parametrize("model", ["YS5009-UC", None])
def test_other_water_meters_have_no_temperature(model) -> None:
    """No other water meter is known to send one."""
    device = make_device(device_type="WaterMeterController", model=model)
    payload = _capture("WaterMeterController-1/http_cached_state.json")
    assert _temperature_sensors(device, payload) == []


def _signal(device_type: str, payload: dict, model: str | None = None):
    device = make_device(device_type=device_type, model=model)
    [sensor] = [
        entity
        for entity in build_sensor_entities(_coordinator_with(device, payload), device)
        if isinstance(entity, YoLocalSignalStrengthSensor)
    ]
    assert sensor.unique_id == f"{device.device_id}_signal_strength"
    return sensor.native_value


def test_signal_strength_from_each_payload_shape() -> None:
    """The signal is read wherever the hub puts loraInfo, and 0 is no measurement."""
    flowsmart = _capture("WaterMeterController-2/http_initial.json")
    assert _signal("WaterMeterController", flowsmart, "YS5018-UC") == -38
    # Battery devices answer from the hub's cache, one level down.
    assert _signal("LeakSensor", {"state": {"state": "normal", "loraInfo": {"signal": -46}}}) == -46
    # An outlet's reply is flat.
    assert _signal("Outlet", {"state": "open", "loraInfo": {"signal": -21}}) == -21
    assert _signal("Outlet", _capture("Outlet-1/http_initial.json")) is None


@pytest.mark.parametrize("lora_info", [None, {}, {"signal": None}, {"signal": True}, "x"])
def test_signal_strength_without_a_number_is_unknown(lora_info) -> None:
    """Nothing is guessed from a missing or malformed value."""
    assert _signal("LeakSensor", {"state": {"state": "normal", "loraInfo": lora_info}}) is None
