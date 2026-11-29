from __future__ import annotations

from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import AsyncMock

from homeassistant.exceptions import HomeAssistantError
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.unifi_etherlighting import entity as entity_module
from custom_components.unifi_etherlighting.api.models import CapabilityState
from custom_components.unifi_etherlighting.brightness import WriteOutcome
from custom_components.unifi_etherlighting.const import CONF_SITE, DOMAIN
from custom_components.unifi_etherlighting.coordinator import (
    DiagnosticColor,
    DiagnosticDevice,
)
from custom_components.unifi_etherlighting.number import (
    EtherlightingBrightnessNumber,
    async_setup_entry,
)
from custom_components.unifi_etherlighting.port_display import display_ports


def test_number_uses_confirmed_ui_constraints() -> None:
    entity = object.__new__(EtherlightingBrightnessNumber)
    assert entity.native_min_value == 1
    assert entity.native_max_value == 100
    assert entity.native_step == 1
    assert entity.native_unit_of_measurement == "%"


def _ready_number() -> EtherlightingBrightnessNumber:
    device = DiagnosticDevice(
        identifier="device_001",
        model="USWED72",
        firmware="7.4.1.16850",
        brightness=30,
        brightness_read_supported=True,
        brightness_write_supported=CapabilityState.CONFIRMED,
        brightness_write_ready=True,
        behavior="steady",
        behavior_read_supported=True,
        behavior_write_supported=CapabilityState.CONFIRMED,
        behavior_write_ready=True,
        mode="network",
        mode_read_supported=True,
        mode_write_supported=CapabilityState.CONFIRMED,
        mode_write_ready=True,
        write_blocked=False,
    )
    entity = object.__new__(EtherlightingBrightnessNumber)
    entity._device_id = "device_001"
    entity.coordinator = SimpleNamespace(
        last_update_success=True,
        device=lambda device_id: device if device_id == "device_001" else None,
        async_request_refresh=AsyncMock(),
        last_refresh_error=None,
        data=SimpleNamespace(),
    )
    return entity


def test_number_keeps_read_value_and_exposes_write_readiness() -> None:
    entity = _ready_number()
    assert entity.native_value == 30
    assert entity.available
    assert entity.extra_state_attributes == {
        "brightness_read_supported": True,
        "brightness_write_supported": "confirmed",
        "brightness_write_ready": True,
        "write_capability": "ready",
        "write_block_reason": None,
        "missing_confirmed_fields": [],
        "etherlighting_display": {
            "model": "USWED72",
            "enabled": False,
            "behavior": "steady",
            "mode": "network",
            "ports": [],
        },
    }


@pytest.mark.parametrize(
    ("mode", "expected_color", "expected_network"),
    [
        ("network", "754CFF", "Studio"),
        ("speed", "E8D86D", None),
    ],
)
def test_number_projects_only_bounded_port_data(mode, expected_color, expected_network):
    entity = _ready_number()
    source = {
        "state": 1,
        "port_table": [
            {
                "port_idx": 1,
                "up": True,
                "speed": 2500,
                "native_networkconf_id": "private_id",
                "mac": "do-not-export",
            },
            {
                "port_idx": 2,
                "up": False,
                "speed": 2500,
                "native_networkconf_id": "private_id",
            },
            {"port_idx": 3, "up": True},
            {"port_idx": 3, "up": False},
            {"port_idx": 4, "up": "true"},
            {"port_idx": True, "up": True},
        ],
    }
    ports = display_ports(source)
    assert display_ports({**source, "state": 0}) == ()
    assert display_ports({}) == ()
    device = replace(
        entity._device,
        mode=mode,
        behavior="breath",
        ports=ports,
        etherlighting_enabled=True,
    )
    entity.coordinator.device = lambda _device_id: device
    entity.coordinator.data.colors = tuple(
        DiagnosticColor(
            category=category,
            key=key,
            name=name,
            raw_color_hex=hex_value,
            witness_device_id="device_001",
            read_supported=True,
            write_supported=CapabilityState.CONFIRMED,
            write_ready=False,
            write_blocked=False,
        )
        for category, key, name, hex_value in (
            ("network", "private_id", "Studio", "754CFF"),
            ("speed", "2.5GbE", "2.5GbE", "E8D86D"),
        )
    )

    assert entity.extra_state_attributes["etherlighting_display"] == {
        "model": "USWED72",
        "enabled": True,
        "behavior": "breath",
        "mode": mode,
        "ports": [
            {
                "number": 1,
                "up": True,
                "speed": 2500,
                "network": expected_network,
                "color": expected_color,
            },
            {"number": 2, "up": False, "speed": None, "network": None, "color": None},
        ],
    }


async def test_direct_number_service_call_uses_verified_brightness_service(
    monkeypatch,
) -> None:
    entity = _ready_number()
    control_service = AsyncMock()
    control_service.async_set_brightness.return_value = SimpleNamespace(
        outcome=WriteOutcome.APPLIED
    )
    entity._runtime = SimpleNamespace(control_service=control_service)
    entity._entry = SimpleNamespace(data={CONF_SITE: "site_001"})
    entity.hass = object()
    sync_repairs = AsyncMock()
    monkeypatch.setattr(entity_module, "async_sync_repairs", sync_repairs)

    await entity.async_set_native_value(31)

    control_service.async_set_brightness.assert_awaited_once_with(
        "site_001", "device_001", 31
    )
    entity.coordinator.async_request_refresh.assert_awaited_once()
    sync_repairs.assert_awaited_once()


async def test_read_only_number_never_calls_brightness_service() -> None:
    entity = _ready_number()
    read_only = replace(
        entity.coordinator.device("device_001"),
        brightness_write_supported=CapabilityState.UNSUPPORTED,
        brightness_write_ready=False,
    )
    entity.coordinator = SimpleNamespace(
        last_update_success=True,
        device=lambda device_id: read_only if device_id == "device_001" else None,
        async_request_refresh=AsyncMock(),
        last_refresh_error=None,
        data=SimpleNamespace(),
    )
    control_service = AsyncMock()
    entity._runtime = SimpleNamespace(control_service=control_service)

    assert entity.available
    assert entity.native_value == 30
    with pytest.raises(HomeAssistantError):
        await entity.async_set_native_value(31)

    control_service.async_set_brightness.assert_not_awaited()
    entity.coordinator.async_request_refresh.assert_not_awaited()


async def test_candidate_device_creates_unavailable_number_for_configured_id(
    hass,
) -> None:
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={"device_ids": ["device_001"]},
        options={},
    )
    entry.runtime_data = SimpleNamespace(
        controller_unique_id="controller_001",
        coordinator=SimpleNamespace(
            data=SimpleNamespace(
                devices=(
                    DiagnosticDevice(
                        identifier="device_001",
                        model="USWED72",
                        firmware="7.4.1.16850",
                        brightness=30,
                        brightness_read_supported=False,
                        brightness_write_supported=CapabilityState.UNSUPPORTED,
                        brightness_write_ready=False,
                        behavior=None,
                        behavior_read_supported=False,
                        behavior_write_supported=CapabilityState.UNSUPPORTED,
                        behavior_write_ready=False,
                        mode=None,
                        mode_read_supported=False,
                        mode_write_supported=CapabilityState.UNSUPPORTED,
                        mode_write_ready=False,
                        write_blocked=False,
                    ),
                )
            )
        ),
    )
    added = []
    await async_setup_entry(hass, entry, lambda entities: added.extend(entities))
    assert len(added) == 1
    assert added[0]._device_id == "device_001"
