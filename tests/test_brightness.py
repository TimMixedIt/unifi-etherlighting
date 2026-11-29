from __future__ import annotations

import asyncio
from copy import deepcopy
import json
from pathlib import Path
from typing import Any
from unittest.mock import AsyncMock

import pytest

from custom_components.unifi_etherlighting import brightness as brightness_module
from custom_components.unifi_etherlighting.api.errors import (
    DeviceNotFoundError,
    UniFiTransportError,
    UnsupportedCompatibilityError,
    VerificationError,
    WriteBlockedError,
    WriteCapabilityUnavailableError,
)
from custom_components.unifi_etherlighting.brightness import (
    DeviceControlService,
    WriteOutcome,
    build_behavior_write_payload,
    build_brightness_write_payload,
    build_etherlighting_write_payload,
    build_mode_write_payload,
)
from custom_components.unifi_etherlighting.compatibility import (
    LCM_WRITE_FIELDS,
    device_contract_mismatches,
    device_write_contract_is_supported,
)
from custom_components.unifi_etherlighting.color import _device_preserved

FIXTURES = Path(__file__).parent / "fixtures"


def device(brightness: int = 30) -> dict[str, Any]:
    value = json.loads((FIXTURES / "device_read_brightness_30.json").read_text())
    value["ether_lighting"]["brightness"] = brightness
    return value


def complete_write_source(brightness: int = 30) -> dict[str, Any]:
    """Add only the value observed in the confirmed UI write request."""
    value = device(brightness)
    value["lcm_night_mode_enabled"] = False
    return value


def variant_device(*, dhcp: bool, lcd: bool, brightness: int = 30) -> dict[str, Any]:
    """Synthetic reported shapes, not a claimed live hardware capture."""
    value = device(brightness)
    if dhcp:
        value["config_network"] = {"type": "dhcp", "bonding_enabled": False}
    if not lcd:
        value["model"] = "USWED76"
        for field in LCM_WRITE_FIELDS:
            value.pop(field)
    return value


@pytest.mark.parametrize("dhcp,lcd", [(True, True), (False, False), (True, False)])
@pytest.mark.parametrize(
    "field,target", [("brightness", 31), ("behavior", "breath"), ("mode", "speed")]
)
def test_reported_shapes_preserve_fields_without_inventing_defaults(
    dhcp, lcd, field, target
):
    current = variant_device(dhcp=dhcp, lcd=lcd)
    snapshot = deepcopy(current)
    assert device_write_contract_is_supported(current)
    assert device_contract_mismatches(current) == ()
    payload = build_etherlighting_write_payload(current, {field: target})
    assert payload["config_network"] == current["config_network"]
    expected_ether = {**current["ether_lighting"], field: target}
    assert payload["ether_lighting"] == expected_ether
    for key, value in payload.items():
        if key not in ("ether_lighting", "lcm_night_mode_enabled"):
            assert value == current[key]
    if not lcd:
        assert not any(key.startswith("lcm_") for key in payload)
    assert current == snapshot


def test_dhcp_preserves_present_companion_fields_and_rejects_unknown_mode():
    current = variant_device(dhcp=True, lcd=False)
    current["config_network"]["dns1"] = "redacted"
    assert (
        build_brightness_write_payload(current, 31)["config_network"]
        == current["config_network"]
    )
    for mode in ("unknown", None, [], {}):
        current["config_network"]["type"] = mode
        assert not device_write_contract_is_supported(current)
        assert "config_network.type" in device_contract_mismatches(current)
        with pytest.raises(VerificationError):
            build_brightness_write_payload(current, 31)


def test_partial_lcd_group_and_missing_dhcp_core_fields_remain_blocked():
    for field in LCM_WRITE_FIELDS:
        current = variant_device(dhcp=True, lcd=False)
        current[field] = device()[field]
        assert not device_write_contract_is_supported(current)
        assert device_contract_mismatches(current)
        with pytest.raises(VerificationError):
            build_brightness_write_payload(current, 31)
    for field in ("type", "bonding_enabled"):
        current = variant_device(dhcp=True, lcd=False)
        current["config_network"].pop(field)
        assert not device_write_contract_is_supported(current)
        assert device_contract_mismatches(current)
        with pytest.raises(VerificationError):
            build_brightness_write_payload(current, 31)


@pytest.mark.parametrize("field", LCM_WRITE_FIELDS)
@pytest.mark.parametrize("value", [None, True, False, 0, "0", "22:00"])
def test_established_lcd_companion_values_are_preserved(field, value):
    current = device()
    current[field] = value
    assert device_write_contract_is_supported(current)
    assert device_contract_mismatches(current) == ()
    assert build_brightness_write_payload(current, 31)[field] == value


@pytest.mark.parametrize("field", ["type", "bonding_enabled"])
@pytest.mark.parametrize("value", [None, False, 0, "0", "static", "dhcp"])
def test_established_complete_network_source_remains_accepted(field, value):
    current = device()
    current["config_network"][field] = value
    assert device_write_contract_is_supported(current)
    assert device_contract_mismatches(current) == ()
    assert build_brightness_write_payload(current, 31)["config_network"] == current["config_network"]


@pytest.mark.parametrize("dhcp,lcd", [(True, True), (False, False), (True, False)])
def test_reported_shapes_write_read_back_and_restore(dhcp, lcd):
    before = variant_device(dhcp=dhcp, lcd=lcd)
    after = variant_device(dhcp=dhcp, lcd=lcd, brightness=31)
    devices = FakeDevices([before, after, after, before])
    service = DeviceControlService(FakeAuth(), FakeController("11.0.81"), devices)
    result = asyncio.run(service.async_set_brightness("site_001", "device_001", 31))
    assert result.outcome is WriteOutcome.APPLIED
    devices.response_brightness = 30
    restored = asyncio.run(service.async_set_brightness("site_001", "device_001", 30))
    assert restored.outcome is WriteOutcome.APPLIED
    assert len(devices.writes) == 2


@pytest.mark.parametrize(
    "field",
    ["config_network", "mgmt_network_id", "snmp_contact", "lcm_night_mode_enabled"],
)
def test_companion_state_change_blocks_further_writes(field):
    before = complete_write_source()
    after = complete_write_source(31)
    if field == "config_network":
        after[field]["type"] = "dhcp"
    else:
        after[field] = True if field == "lcm_night_mode_enabled" else "changed"
    assert not _device_preserved(before, after)
    devices = FakeDevices([before, after, after])
    service = DeviceControlService(FakeAuth(), FakeController(), devices)
    result = asyncio.run(service.async_set_brightness("site_001", "device_001", 31))
    assert result.outcome is WriteOutcome.INDETERMINATE
    assert service.is_write_blocked("device_001")
    assert len(devices.writes) == 1


class FakeAuth:
    def __init__(self) -> None:
        self.logins = 0

    async def async_ensure_authenticated(self) -> None:
        return None

    def async_invalidate(self) -> None:
        return None

    async def async_login(self) -> None:
        self.logins += 1


class FakeController:
    def __init__(self, version: str = "10.5.62") -> None:
        self.version = version

    async def async_read_network_application_version(self) -> str:
        return self.version


class FakeDevices:
    def __init__(
        self,
        reads: list[dict[str, Any]],
        *,
        write_error: Exception | None = None,
        response_brightness: int = 31,
    ) -> None:
        self.reads = reads
        self.write_error = write_error
        self.response_brightness = response_brightness
        self.writes: list[dict[str, Any]] = []

    async def async_read_device(self, site: str, device_id: str) -> dict[str, Any]:
        return deepcopy(self.reads.pop(0))

    async def async_write_device(
        self, site: str, device_id: str, payload: dict[str, Any]
    ) -> dict[str, Any]:
        self.writes.append(deepcopy(payload))
        if self.write_error:
            raise self.write_error
        ether_lighting = deepcopy(payload["ether_lighting"])
        ether_lighting["brightness"] = self.response_brightness
        return {
            "meta": {"rc": "ok"},
            "data": [{"ether_lighting": ether_lighting}],
        }


class ConcurrentDevices:
    def __init__(self) -> None:
        self.state = complete_write_source()
        self.active_writes = 0
        self.max_active_writes = 0

    async def async_read_device(self, site: str, device_id: str) -> dict[str, Any]:
        return deepcopy(self.state)

    async def async_write_device(
        self, site: str, device_id: str, payload: dict[str, Any]
    ) -> dict[str, Any]:
        self.active_writes += 1
        self.max_active_writes = max(self.max_active_writes, self.active_writes)
        await asyncio.sleep(0)
        self.state.update(deepcopy(payload))
        self.active_writes -= 1
        return {
            "meta": {"rc": "ok"},
            "data": [{"ether_lighting": deepcopy(payload["ether_lighting"])}],
        }


def test_payload_builder_projects_exact_ui_shape_and_preserves_original() -> None:
    original = complete_write_source()
    snapshot = deepcopy(original)
    payload = build_brightness_write_payload(original, 31)
    assert original == snapshot
    assert payload["ether_lighting"]["brightness"] == 31
    assert payload["ether_lighting"]["mode"] == "network"
    assert payload["ether_lighting"]["behavior"] == "steady"
    assert payload["ether_lighting"]["led_mode"] == "etherlighting"
    assert set(payload) == {
        "config_network",
        "ether_lighting",
        "lcm_brightness",
        "lcm_brightness_override",
        "lcm_night_mode_begins",
        "lcm_night_mode_enabled",
        "lcm_night_mode_ends",
        "lcm_orientation_override",
        "mgmt_network_id",
        "name",
        "snmp_contact",
        "snmp_location",
        "stp_priority",
    }
    assert "_id" not in payload
    assert "flowctrl_enabled" not in payload


def test_payload_builder_rejects_missing_fields_paths_and_limits() -> None:
    for mutation in ("name", "config_network", "ether_lighting"):
        current = complete_write_source()
        current.pop(mutation)
        with pytest.raises(VerificationError):
            build_brightness_write_payload(current, 31)
    current = complete_write_source()
    current["ether_lighting"].pop("brightness")
    with pytest.raises(VerificationError):
        build_brightness_write_payload(current, 31)
    for value in (0, 101, 1.5, True):
        with pytest.raises(ValueError):
            build_brightness_write_payload(
                complete_write_source(),
                value,  # type: ignore[arg-type]
            )


def test_live_read_uses_confirmed_ui_default_for_missing_night_mode() -> None:
    payload = build_brightness_write_payload(device(), 31)
    assert payload["lcm_night_mode_enabled"] is False


def test_present_night_mode_value_is_preserved_and_validated() -> None:
    current = complete_write_source()
    current["lcm_night_mode_enabled"] = True
    assert build_brightness_write_payload(current, 31)["lcm_night_mode_enabled"] is True

    current["lcm_night_mode_enabled"] = None
    with pytest.raises(VerificationError):
        build_brightness_write_payload(current, 31)


def test_behavior_and_mode_payloads_change_exactly_one_field() -> None:
    current = complete_write_source()
    behavior = build_behavior_write_payload(current, "breath")
    assert behavior["ether_lighting"] == {
        "mode": "network",
        "brightness": 30,
        "behavior": "breath",
        "led_mode": "etherlighting",
    }
    mode = build_mode_write_payload(current, "speed")
    assert mode["ether_lighting"] == {
        "mode": "speed",
        "brightness": 30,
        "behavior": "steady",
        "led_mode": "etherlighting",
    }
    assert current == complete_write_source()


def test_control_payload_rejects_unconfirmed_values_and_multiple_changes() -> None:
    current = complete_write_source()
    for changes in (
        {"behavior": "pulse"},
        {"mode": "color"},
        {"led_mode": "off"},
        {"mode": "speed", "behavior": "breath"},
        {},
    ):
        with pytest.raises(ValueError):
            build_etherlighting_write_payload(current, changes)


def test_successful_write_is_sent_once_and_read_back(monkeypatch) -> None:
    monkeypatch.setattr(brightness_module, "WRITE_CAPABILITY_ENABLED", True)
    devices = FakeDevices([device(30), device(31)])
    service = DeviceControlService(FakeAuth(), FakeController(), devices)  # type: ignore[arg-type]
    result = asyncio.run(service.async_set_brightness("site_001", "device_001", 31))
    assert result.outcome is WriteOutcome.APPLIED
    assert result.observed == 31
    assert len(devices.writes) == 1
    assert devices.writes[0]["ether_lighting"]["brightness"] == 31
    assert devices.writes[0]["lcm_night_mode_enabled"] is False
    assert service.last_verified_write is not None


@pytest.mark.parametrize(
    ("method", "field", "before_value", "target_value"),
    (
        ("async_set_behavior", "behavior", "steady", "breath"),
        ("async_set_mode", "mode", "network", "speed"),
    ),
)
async def test_behavior_and_mode_write_once_and_read_back(
    monkeypatch, method, field, before_value, target_value
) -> None:
    monkeypatch.setattr(brightness_module, "WRITE_CAPABILITY_ENABLED", True)
    before = complete_write_source()
    after = complete_write_source()
    before["ether_lighting"][field] = before_value
    after["ether_lighting"][field] = target_value
    devices = FakeDevices([before, after], response_brightness=30)
    service = DeviceControlService(FakeAuth(), FakeController(), devices)  # type: ignore[arg-type]

    result = await getattr(service, method)("site_001", "device_001", target_value)

    assert result.outcome is WriteOutcome.APPLIED
    assert result.field == field
    assert result.observed == target_value
    assert len(devices.writes) == 1
    assert devices.writes[0]["ether_lighting"][field] == target_value
    unchanged = {"brightness", "behavior", "mode"} - {field}
    for unchanged_field in unchanged:
        assert (
            devices.writes[0]["ether_lighting"][unchanged_field]
            == before["ether_lighting"][unchanged_field]
        )


async def test_noop_control_does_not_write(monkeypatch) -> None:
    monkeypatch.setattr(brightness_module, "WRITE_CAPABILITY_ENABLED", True)
    devices = FakeDevices([complete_write_source()])
    service = DeviceControlService(FakeAuth(), FakeController(), devices)  # type: ignore[arg-type]
    result = await service.async_set_mode("site_001", "device_001", "network")
    assert result.outcome is WriteOutcome.APPLIED
    assert devices.writes == []


async def test_concurrent_controls_are_serialized_without_lost_updates(
    monkeypatch,
) -> None:
    monkeypatch.setattr(brightness_module, "WRITE_CAPABILITY_ENABLED", True)
    devices = ConcurrentDevices()
    service = DeviceControlService(
        FakeAuth(),
        FakeController(),
        devices,  # type: ignore[arg-type]
    )

    brightness, mode = await asyncio.gather(
        service.async_set_brightness("site_001", "device_001", 31),
        service.async_set_mode("site_001", "device_001", "speed"),
    )

    assert brightness.outcome is WriteOutcome.APPLIED
    assert mode.outcome is WriteOutcome.APPLIED
    assert devices.max_active_writes == 1
    assert devices.state["ether_lighting"]["brightness"] == 31
    assert devices.state["ether_lighting"]["mode"] == "speed"


def test_older_network_api_generation_blocks_before_write(monkeypatch) -> None:
    monkeypatch.setattr(brightness_module, "WRITE_CAPABILITY_ENABLED", True)
    devices = FakeDevices([complete_write_source(30)])
    service = DeviceControlService(
        FakeAuth(),
        FakeController("10.5.61"),
        devices,  # type: ignore[arg-type]
    )
    with pytest.raises(UnsupportedCompatibilityError):
        asyncio.run(service.async_set_brightness("site_001", "device_001", 31))
    assert devices.writes == []


@pytest.mark.parametrize("requested", (30, 31))
def test_incomplete_device_write_contract_blocks_noop_and_write(
    monkeypatch, requested: int
) -> None:
    """A readable v11 Device must never be treated as a verified write."""
    monkeypatch.setattr(brightness_module, "WRITE_CAPABILITY_ENABLED", True)
    read_only = complete_write_source(30)
    read_only["ether_lighting"]["led_mode"] = "off"
    devices = FakeDevices([read_only])
    service = DeviceControlService(
        FakeAuth(),
        FakeController("11.0.81"),
        devices,  # type: ignore[arg-type]
    )

    with pytest.raises(UnsupportedCompatibilityError):
        asyncio.run(service.async_set_brightness("site_001", "device_001", requested))

    assert devices.writes == []
    assert service.last_verified_write is None


@pytest.mark.parametrize(
    "readback_led_mode,expected",
    [
        (None, WriteOutcome.APPLIED),
        ("etherlighting", WriteOutcome.APPLIED),
        ("off", WriteOutcome.INDETERMINATE),
    ],
)
async def test_missing_led_mode_uses_network_ui_default(
    readback_led_mode, expected
) -> None:
    before = device()
    before["version"] = "7.6.11.17272"
    before["ether_lighting"].pop("led_mode")
    after = deepcopy(before)
    after["ether_lighting"]["brightness"] = 31
    if readback_led_mode is not None:
        after["ether_lighting"]["led_mode"] = readback_led_mode
    devices = FakeDevices([before, after, after])
    service = DeviceControlService(
        FakeAuth(),
        FakeController("11.1.58"),
        devices,  # type: ignore[arg-type]
    )

    assert device_contract_mismatches(before) == ()
    result = await service.async_set_brightness("site_001", "device_001", 31)

    assert result.outcome is expected
    assert service.is_write_blocked("device_001") == (
        expected is WriteOutcome.INDETERMINATE
    )
    assert len(devices.writes) == 1
    assert devices.writes[0]["ether_lighting"] == {
        **before["ether_lighting"],
        "brightness": 31,
        "led_mode": "etherlighting",
    }


def test_patch_update_uses_same_verified_write_contract(monkeypatch) -> None:
    monkeypatch.setattr(brightness_module, "WRITE_CAPABILITY_ENABLED", True)
    devices = FakeDevices(
        [complete_write_source(30), complete_write_source(31)],
        response_brightness=31,
    )
    service = DeviceControlService(
        FakeAuth(),
        FakeController("10.5.66"),
        devices,  # type: ignore[arg-type]
    )

    result = asyncio.run(service.async_set_brightness("site_001", "device_001", 31))

    assert result.outcome is WriteOutcome.APPLIED
    assert len(devices.writes) == 1


def test_timeout_is_not_retried_and_is_classified_by_read(monkeypatch) -> None:
    monkeypatch.setattr(brightness_module, "WRITE_CAPABILITY_ENABLED", True)
    devices = FakeDevices(
        [complete_write_source(30), complete_write_source(31)],
        write_error=UniFiTransportError("timeout", request_may_have_been_sent=True),
    )
    service = DeviceControlService(FakeAuth(), FakeController(), devices)  # type: ignore[arg-type]
    result = asyncio.run(service.async_set_brightness("site_001", "device_001", 31))
    assert result.outcome is WriteOutcome.APPLIED
    assert result.error_code is None
    assert service.last_error_code is None
    assert len(devices.writes) == 1


def test_unchanged_state_is_not_applied_and_mixed_state_blocks_writes(
    monkeypatch,
) -> None:
    monkeypatch.setattr(brightness_module, "WRITE_CAPABILITY_ENABLED", True)
    unchanged = FakeDevices(
        [complete_write_source(30), complete_write_source(30)],
        write_error=UniFiTransportError("timeout", request_may_have_been_sent=True),
    )
    service = DeviceControlService(FakeAuth(), FakeController(), unchanged)  # type: ignore[arg-type]
    result = asyncio.run(service.async_set_brightness("site_001", "device_001", 31))
    assert result.outcome is WriteOutcome.NOT_APPLIED
    assert result.error_code == "write_not_applied"
    assert service.last_error_code == "write_not_applied"

    mixed = complete_write_source(30)
    mixed["ether_lighting"]["behavior"] = "changed"
    uncertain = FakeDevices(
        [complete_write_source(30), mixed],
        write_error=UniFiTransportError("timeout", request_may_have_been_sent=True),
    )
    blocked = DeviceControlService(FakeAuth(), FakeController(), uncertain)  # type: ignore[arg-type]
    result = asyncio.run(blocked.async_set_brightness("site_001", "device_001", 31))
    assert result.outcome is WriteOutcome.INDETERMINATE
    assert result.error_code == "write_verification_failed"
    assert blocked.last_error_code == "write_verification_failed"
    with pytest.raises(WriteBlockedError):
        asyncio.run(blocked.async_set_brightness("site_001", "device_001", 31))
    assert len(uncertain.writes) == 1


async def test_central_write_gate_stops_before_every_network_operation(
    monkeypatch,
) -> None:
    monkeypatch.setattr(brightness_module, "WRITE_CAPABILITY_ENABLED", False)
    auth = AsyncMock()
    controller = AsyncMock()
    devices = AsyncMock()
    payload_builder = AsyncMock()
    monkeypatch.setattr(
        brightness_module, "build_etherlighting_write_payload", payload_builder
    )
    service = DeviceControlService(auth, controller, devices)

    with pytest.raises(WriteCapabilityUnavailableError) as caught:
        await service.async_set_brightness("site_001", "device_001", 31)

    assert caught.value.reason == "confirmed_write_configuration_incomplete"
    assert str(caught.value) == (
        "Etherlighting writes are temporarily disabled because the "
        "complete confirmed write configuration is unavailable."
    )
    assert service.last_error_code == "confirmed_write_configuration_incomplete"
    auth.async_ensure_authenticated.assert_not_awaited()
    auth.async_login.assert_not_awaited()
    controller.async_read_network_application_version.assert_not_awaited()
    devices.async_read_device.assert_not_awaited()
    devices.async_write_device.assert_not_awaited()
    payload_builder.assert_not_awaited()
    assert not any(
        method in repr(devices.mock_calls).upper()
        for method in ("PUT", "PATCH", "POST")
    )


@pytest.mark.parametrize("bonding", [None, 0, "0", "false"])
def test_sparse_dhcp_requires_boolean_bonding_flag(bonding):
    current = variant_device(dhcp=True, lcd=False)
    current["config_network"]["bonding_enabled"] = bonding
    assert not device_write_contract_is_supported(current)
    assert "config_network.bonding_enabled" in device_contract_mismatches(current)
    with pytest.raises(VerificationError):
        build_brightness_write_payload(current, 31)


def test_sparse_static_network_remains_blocked():
    sparse = variant_device(dhcp=True, lcd=False)
    sparse["config_network"]["type"] = "static"
    assert not device_write_contract_is_supported(sparse)
    assert "config_network.type" in device_contract_mismatches(sparse)
    with pytest.raises(VerificationError):
        build_brightness_write_payload(sparse, 31)


class VanishingDevices(FakeDevices):
    """Lose the Device from the read response right after the PUT."""

    async def async_read_device(self, site: str, device_id: str) -> dict[str, Any]:
        if self.writes:
            raise DeviceNotFoundError("Selected Device was not found")
        return await super().async_read_device(site, device_id)


def test_missing_device_after_write_is_indeterminate_and_blocks(monkeypatch):
    monkeypatch.setattr(brightness_module, "WRITE_CAPABILITY_ENABLED", True)
    devices = VanishingDevices([complete_write_source(30)])
    service = DeviceControlService(FakeAuth(), FakeController(), devices)  # type: ignore[arg-type]

    result = asyncio.run(service.async_set_brightness("site_001", "device_001", 31))

    assert result.outcome is WriteOutcome.INDETERMINATE
    assert service.last_error_code == "write_verification_failed"
    assert service.is_write_blocked("device_001")
    assert len(devices.writes) == 1
