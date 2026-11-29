from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

from homeassistant.const import STATE_UNAVAILABLE
from pytest_homeassistant_custom_component.common import MockConfigEntry
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import issue_registry as ir
from homeassistant.setup import async_setup_component

from custom_components.unifi_etherlighting.const import DOMAIN
from custom_components.unifi_etherlighting import _remove_stale_controls, async_setup
from custom_components.unifi_etherlighting.api.errors import (
    UniFiPermissionError,
    UniFiSchemaError,
    UniFiTransportError,
)
from custom_components.unifi_etherlighting.diagnostics import (
    async_get_config_entry_diagnostics,
)
from custom_components.unifi_etherlighting.api.adapters.unifi_os_etherlighting import (
    NetworkLabel,
    parse_etherlighting_settings_response,
)


async def test_dashboard_resources_are_served(hass, hass_client) -> None:
    """Serve the bundled cards and dependencies through Home Assistant HTTP."""
    assert await async_setup_component(hass, "http", {})
    assert await async_setup(hass, {})
    client = await hass_client()
    for file, expected in (
        ("switch-card.js", "customElements.define"),
        ("faceplate.js", "function faceplate"),
        ("rack-card.js", "customElements.define(type, EtherlightingRack)"),
        ("rack-editor.js", 'customElements.define("unifi-etherlighting-rack-editor"'),
        ("rack-config.js", "export function rackCatalog"),
        ("rack-models.js", "export function rackFaceplate"),
        ("port-view.js", "export function paintPorts"),
    ):
        response = await client.get(f"/{DOMAIN}/frontend/{file}")
        assert response.status == 200
        assert expected in await response.text()


async def test_registry_reconciliation_preserves_current_controls_and_other_entries(hass):
    """Only obsolete known controls belonging to this entry are removed."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="controller_001",
        data={"device_ids": ["device_001"]},
    )
    entry.add_to_hass(hass)
    other_entry = MockConfigEntry(domain=DOMAIN, unique_id="other_controller")
    other_entry.add_to_hass(hass)
    registry = er.async_get(hass)
    stale = []
    retained = []
    for domain, suffix in (
        ("number", "brightness"),
        ("switch", "breathing"),
        ("select", "mode"),
    ):
        stale.append(registry.async_get_or_create(
            domain, DOMAIN, f"controller_001_old_device_etherlighting_{suffix}",
            config_entry=entry,
        ))
        retained.append(registry.async_get_or_create(
            domain, DOMAIN, f"controller_001_device_001_etherlighting_{suffix}",
            config_entry=entry,
        ))
        retained.append(registry.async_get_or_create(
            domain, DOMAIN, f"other_controller_old_device_etherlighting_{suffix}",
            config_entry=other_entry,
        ))
    retained.append(registry.async_get_or_create(
        "light", DOMAIN, "controller_001_etherlighting_color_network_old",
        config_entry=entry,
    ))
    retained.append(registry.async_get_or_create(
        "number", DOMAIN, "future_unknown_control", config_entry=entry,
    ))
    retained.append(registry.async_get_or_create(
        "number", "other_platform", "old_device_etherlighting_brightness",
        config_entry=entry,
    ))

    _remove_stale_controls(hass, entry)
    _remove_stale_controls(hass, entry)

    assert all(registry.async_get(item.entity_id) is None for item in stale)
    assert all(registry.async_get(item.entity_id) is not None for item in retained)


async def test_setup_and_unload_never_write_controller(hass) -> None:
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={
            "host": "controller.invalid",
            "port": 443,
            "use_ssl": True,
            "verify_ssl": True,
            "username": "user",
            "password": "secret",
            "site": "site_001",
            "device_ids": ["device_001"],
        },
        options={"diagnostic_sensors": False},
        version=2,
    )
    entry.add_to_hass(hass)
    registry = er.async_get(hass)
    stale_number = registry.async_get_or_create(
        "number", DOMAIN, "old_controller_old_device_etherlighting_brightness",
        config_entry=entry,
    )
    device = json.loads(
        (Path(__file__).parent / "fixtures/device_read_brightness_30.json").read_text()
    )
    device.update(
        name="Rack Keller",
        state=1,
        port_table=[
            {"port_idx": 1, "up": True, "speed": 2500, "native_networkconf_id": "network_001"},
            {"port_idx": 2, "up": False, "speed": 1000},
        ],
    )
    extra_devices = (
        {**device, "_id": "unselected_id", "model": "USWF003", "name": "Enterprise Büro"},
        {**device, "_id": "offline_id", "model": "USPM24P", "name": "Rack Büro", "state": 0},
        {**device, "_id": "enterprise_sku", "model": "USW EnterpriseXG 24"},
        {**device, "_id": "enterprise_name", "model": "Enterprise Campus Aggregation"},
        {**device, "_id": "enterprise_id", "model": "USWF066"},
        {**device, "_id": "enterprise_alias", "model": "EAV24P"},
        {**device, "_id": "enterprise_scope", "model": "ECS-48S-PoE"},
        {**device, "_id": "regular_id", "model": "USW24P", "ether_lighting": {}},
    )
    settings = json.loads(
        (Path(__file__).parent / "fixtures/etherlighting_settings_read.json").read_text()
    )
    networkconf = json.loads(
        (Path(__file__).parent / "fixtures/networkconf_read.json").read_text()
    )
    parsed_settings = parse_etherlighting_settings_response(settings)
    parsed_labels = tuple(
        NetworkLabel(item["_id"], item["name"]) for item in networkconf["data"]
    )
    with (
        patch(
            "custom_components.unifi_etherlighting.async_create_clientsession",
            return_value=MagicMock(),
        ),
        patch(
            "custom_components.unifi_etherlighting.api.adapters.unifi_os_controller.UniFiOsControllerAdapter.async_read_network_application_version",
            new=AsyncMock(return_value="10.5.62"),
        ),
        patch(
            "custom_components.unifi_etherlighting.api.adapters.unifi_os_device.UniFiOsDeviceAdapter.async_read_devices",
            new=AsyncMock(return_value=(device, *extra_devices)),
        ) as read_devices,
        patch(
            "custom_components.unifi_etherlighting.api.adapters.unifi_os_device.UniFiOsDeviceAdapter.async_write_device",
            new=AsyncMock(),
        ) as write,
        patch(
            "custom_components.unifi_etherlighting.api.adapters.unifi_os_etherlighting.UniFiOsEtherlightingSettingsAdapter.async_read_settings",
            new=AsyncMock(return_value=parsed_settings),
        ),
        patch(
            "custom_components.unifi_etherlighting.api.adapters.unifi_os_etherlighting.UniFiOsEtherlightingSettingsAdapter.async_read_network_labels",
            new=AsyncMock(return_value=parsed_labels),
        ),
        patch(
            "custom_components.unifi_etherlighting.api.adapters.unifi_os_etherlighting.UniFiOsEtherlightingSettingsAdapter.async_write_overrides",
            new=AsyncMock(),
        ) as color_write,
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
        assert write.await_count == 0
        entries = er.async_entries_for_config_entry(er.async_get(hass), entry.entry_id)
        assert registry.async_get(stale_number.entity_id) is None
        assert len([item for item in entries if item.domain == "number"]) == 1
        assert len([item for item in entries if item.domain == "select"]) == 1
        assert len([item for item in entries if item.domain == "switch"]) == 1
        assert len([item for item in entries if item.domain == "light"]) == 10
        (rack_entity,) = [item for item in entries if item.domain == "sensor"]
        assert rack_entity.unique_id.endswith("_etherlighting_rack")

        def rack_state():
            return hass.states.get(rack_entity.entity_id)

        def catalog():
            return rack_state().attributes["etherlighting_rack"]

        assert rack_state().state == "online"
        assert catalog()["site"] == "site_001"
        first, unselected, offline = catalog()["switches"]
        controls = {
            key: next(item.entity_id for item in entries if item.domain == domain)
            for key, domain in (("brightness", "number"), ("mode", "select"), ("breathing", "switch"))
        }
        assert first == {
            "id": first["id"],
            "name": "Rack Keller",
            "model": "USWED72",
            "available": True,
            "brightness": 30,
            "enabled": True,
            "mode": "network",
            "behavior": "steady",
            "ports": [
                {"number": 1, "up": True, "speed": 2500, "network": "Network 1", "color": "0544FF"},
                {"number": 2, "up": False, "speed": None, "network": None, "color": None},
            ],
            "controls": controls,
        }
        assert len(first["id"]) == 32
        assert unselected["name"] == "Enterprise Büro"
        assert unselected["available"] is True
        assert unselected["controls"] == {}
        assert offline["name"] == "Rack Büro"
        assert offline["available"] is False
        assert offline["ports"] == []
        assert offline["controls"] == {}
        assert len({first["id"], unselected["id"], offline["id"]}) == 3
        assert {color["category"] for color in catalog()["colors"]} == {"network", "speed"}
        assert {color["entity"] for color in catalog()["colors"]} == {
            item.entity_id for item in entries if item.domain == "light"
        }
        serialized = json.dumps(catalog())
        for private_value in ("controller.invalid", "device_001", "unselected_id", "network_001", "config_network", "secret"):
            assert private_value not in serialized
        diagnostics = await async_get_config_entry_diagnostics(hass, entry)
        assert "etherlighting_rack" not in diagnostics
        assert "Rack Keller" not in json.dumps(diagnostics)

        registry.async_update_entity(
            controls["brightness"], new_entity_id="number.renamed_brightness"
        )
        registry.async_update_entity(
            controls["breathing"], disabled_by=er.RegistryEntryDisabler.USER
        )
        await hass.async_block_till_done()
        assert catalog()["switches"][0]["controls"] == {
            "brightness": "number.renamed_brightness", "mode": controls["mode"]
        }
        color_to_remove = catalog()["colors"][0]["entity"]
        registry.async_remove(color_to_remove)
        await hass.async_block_till_done()
        assert color_to_remove not in [color["entity"] for color in catalog()["colors"]]

        runtime = entry.runtime_data
        assert (
            runtime.control_service._write_lock
            is runtime.color_service._write_lock
        )
        read_devices.side_effect = UniFiTransportError(
            "synthetic controller outage", request_may_have_been_sent=False
        )
        await runtime.coordinator.async_refresh()
        assert rack_state().state == "offline"
        assert not any(switch["available"] for switch in catalog()["switches"])

        device["name"] = "Neuer Name"
        read_devices.side_effect = None
        await runtime.coordinator.async_refresh()
        assert rack_state().state == "online"
        assert catalog()["switches"][0]["name"] == "Neuer Name"
        assert catalog()["switches"][0]["id"] == first["id"]
        assert read_devices.await_count == 3
        assert await hass.config_entries.async_unload(entry.entry_id)
        assert write.await_count == 0
        assert color_write.await_count == 0


async def test_v11_read_only_switch_exposes_state_without_write_paths(hass) -> None:
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={
            "host": "controller.invalid",
            "port": 443,
            "use_ssl": True,
            "verify_ssl": True,
            "username": "user",
            "password": "secret",
            "site": "site_001",
            "device_ids": ["device_001"],
        },
        options={},
        version=2,
    )
    entry.add_to_hass(hass)
    device = json.loads(
        (Path(__file__).parent / "fixtures/device_read_brightness_30.json").read_text()
    )
    device["ether_lighting"]["led_mode"] = "off"

    with (
        patch(
            "custom_components.unifi_etherlighting.async_create_clientsession",
            return_value=MagicMock(),
        ),
        patch(
            "custom_components.unifi_etherlighting.api.adapters.unifi_os_controller.UniFiOsControllerAdapter.async_read_network_application_version",
            new=AsyncMock(return_value="11.0.81"),
        ),
        patch(
            "custom_components.unifi_etherlighting.api.adapters.unifi_os_device.UniFiOsDeviceAdapter.async_read_devices",
            new=AsyncMock(return_value=(device,)),
        ),
        patch(
            "custom_components.unifi_etherlighting.api.adapters.unifi_os_device.UniFiOsDeviceAdapter.async_write_device",
            new=AsyncMock(),
        ) as write,
        patch(
            "custom_components.unifi_etherlighting.api.adapters.unifi_os_etherlighting.UniFiOsEtherlightingSettingsAdapter.async_read_settings",
            new=AsyncMock(),
        ) as color_read,
        patch(
            "custom_components.unifi_etherlighting.api.adapters.unifi_os_etherlighting.UniFiOsEtherlightingSettingsAdapter.async_write_overrides",
            new=AsyncMock(),
        ) as color_write,
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()

        entries = er.async_entries_for_config_entry(er.async_get(hass), entry.entry_id)
        assert len([item for item in entries if item.domain == "number"]) == 1
        assert len([item for item in entries if item.domain == "select"]) == 1
        assert len([item for item in entries if item.domain == "switch"]) == 1
        assert len([item for item in entries if item.domain == "light"]) == 0
        runtime = entry.runtime_data
        assert runtime.coordinator.data.controller_status == "online"
        assert runtime.coordinator.data.contract_compatible_device_count == 0
        assert runtime.coordinator.data.read_contract_compatible_device_count == 1
        write.assert_not_awaited()
        color_read.assert_not_awaited()
        color_write.assert_not_awaited()
        assert ir.async_get(hass).async_get_issue(
            DOMAIN, f"{entry.entry_id}_write_contract_incomplete"
        ) is not None

        assert await hass.config_entries.async_unload(entry.entry_id)


async def test_optional_color_metadata_failure_keeps_switch_controls_available(
    hass,
) -> None:
    """A color-only poll failure must not make brightness unavailable."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={
            "host": "controller.invalid",
            "port": 443,
            "use_ssl": True,
            "verify_ssl": True,
            "username": "user",
            "password": "secret",
            "site": "site_001",
            "device_ids": ["device_001"],
        },
        options={},
        version=2,
    )
    entry.add_to_hass(hass)
    device = json.loads(
        (Path(__file__).parent / "fixtures/device_read_brightness_30.json").read_text()
    )
    settings = json.loads(
        (Path(__file__).parent / "fixtures/etherlighting_settings_read.json").read_text()
    )
    networkconf = json.loads(
        (Path(__file__).parent / "fixtures/networkconf_read.json").read_text()
    )
    parsed_settings = parse_etherlighting_settings_response(settings)
    parsed_labels = tuple(
        NetworkLabel(item["_id"], item["name"]) for item in networkconf["data"]
    )
    with (
        patch(
            "custom_components.unifi_etherlighting.async_create_clientsession",
            return_value=MagicMock(),
        ),
        patch(
            "custom_components.unifi_etherlighting.api.adapters.unifi_os_controller.UniFiOsControllerAdapter.async_read_network_application_version",
            new=AsyncMock(return_value="11.0.81"),
        ),
        patch(
            "custom_components.unifi_etherlighting.api.adapters.unifi_os_device.UniFiOsDeviceAdapter.async_read_devices",
            new=AsyncMock(return_value=(device,)),
        ),
        patch(
            "custom_components.unifi_etherlighting.api.adapters.unifi_os_device.UniFiOsDeviceAdapter.async_write_device",
            new=AsyncMock(),
        ) as write,
        patch(
            "custom_components.unifi_etherlighting.api.adapters.unifi_os_etherlighting.UniFiOsEtherlightingSettingsAdapter.async_read_settings",
            new=AsyncMock(
                side_effect=(
                    UniFiSchemaError("synthetic color settings schema change"),
                    parsed_settings,
                )
            ),
        ),
        patch(
            "custom_components.unifi_etherlighting.api.adapters.unifi_os_etherlighting.UniFiOsEtherlightingSettingsAdapter.async_read_network_labels",
            new=AsyncMock(return_value=parsed_labels),
        ),
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()

        registry = er.async_get(hass)
        number_entry = next(
            item
            for item in er.async_entries_for_config_entry(registry, entry.entry_id)
            if item.domain == "number"
        )
        assert hass.states.get(number_entry.entity_id).state == "30"
        rack_entry = next(
            item
            for item in er.async_entries_for_config_entry(registry, entry.entry_id)
            if item.unique_id.endswith("_etherlighting_rack")
        )
        assert not hass.states.get(rack_entry.entity_id).attributes["etherlighting_rack"]["colors"]
        assert entry.runtime_data.coordinator.last_update_success
        assert entry.runtime_data.coordinator.data.color_metadata_status == "unavailable"
        assert len(
            [
                item
                for item in er.async_entries_for_config_entry(registry, entry.entry_id)
                if item.domain == "light"
            ]
        ) == 0
        diagnostics = await async_get_config_entry_diagnostics(hass, entry)
        assert diagnostics["coordinator_last_update_success"] is True
        assert diagnostics["coordinator_refresh_error"] is None
        assert diagnostics["color_metadata_status"] == "unavailable"
        assert diagnostics["color_metadata_error"] == "schema"
        assert ir.async_get(hass).async_get_issue(
            DOMAIN, f"{entry.entry_id}_color_metadata_unavailable"
        ) is not None

        await entry.runtime_data.coordinator.async_refresh()
        await hass.async_block_till_done()

        assert entry.runtime_data.coordinator.last_update_success
        assert entry.runtime_data.coordinator.data.color_metadata_status == "ready"
        assert len(hass.states.get(rack_entry.entity_id).attributes["etherlighting_rack"]["colors"]) == 10
        assert hass.states.get(number_entry.entity_id).state == "30"
        assert len(
            [
                item
                for item in er.async_entries_for_config_entry(registry, entry.entry_id)
                if item.domain == "light"
            ]
        ) == 10
        assert ir.async_get(hass).async_get_issue(
            DOMAIN, f"{entry.entry_id}_color_metadata_unavailable"
        ) is None
        write.assert_not_awaited()

        assert await hass.config_entries.async_unload(entry.entry_id)


async def test_configured_controls_recover_after_an_incomplete_initial_poll(hass) -> None:
    """Configured controls stay registered if a later poll restores a field."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={
            "host": "controller.invalid",
            "port": 443,
            "use_ssl": True,
            "verify_ssl": True,
            "username": "user",
            "password": "secret",
            "site": "site_001",
            "device_ids": ["device_001"],
        },
        options={},
        version=2,
    )
    entry.add_to_hass(hass)
    device = json.loads(
        (Path(__file__).parent / "fixtures/device_read_brightness_30.json").read_text()
    )
    incomplete_device = json.loads(json.dumps(device))
    incomplete_device["ether_lighting"].pop("brightness")
    settings = json.loads(
        (Path(__file__).parent / "fixtures/etherlighting_settings_read.json").read_text()
    )
    networkconf = json.loads(
        (Path(__file__).parent / "fixtures/networkconf_read.json").read_text()
    )
    parsed_settings = parse_etherlighting_settings_response(settings)
    parsed_labels = tuple(
        NetworkLabel(item["_id"], item["name"]) for item in networkconf["data"]
    )
    with (
        patch(
            "custom_components.unifi_etherlighting.async_create_clientsession",
            return_value=MagicMock(),
        ),
        patch(
            "custom_components.unifi_etherlighting.api.adapters.unifi_os_controller.UniFiOsControllerAdapter.async_read_network_application_version",
            new=AsyncMock(return_value="11.0.81"),
        ),
        patch(
            "custom_components.unifi_etherlighting.api.adapters.unifi_os_device.UniFiOsDeviceAdapter.async_read_devices",
            new=AsyncMock(side_effect=((incomplete_device,), (device,))),
        ),
        patch(
            "custom_components.unifi_etherlighting.api.adapters.unifi_os_device.UniFiOsDeviceAdapter.async_write_device",
            new=AsyncMock(),
        ) as write,
        patch(
            "custom_components.unifi_etherlighting.api.adapters.unifi_os_etherlighting.UniFiOsEtherlightingSettingsAdapter.async_read_settings",
            new=AsyncMock(return_value=parsed_settings),
        ),
        patch(
            "custom_components.unifi_etherlighting.api.adapters.unifi_os_etherlighting.UniFiOsEtherlightingSettingsAdapter.async_read_network_labels",
            new=AsyncMock(return_value=parsed_labels),
        ),
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()

        registry = er.async_get(hass)
        number_entry = next(
            item
            for item in er.async_entries_for_config_entry(registry, entry.entry_id)
            if item.domain == "number"
        )
        assert hass.states.get(number_entry.entity_id).state == STATE_UNAVAILABLE

        await entry.runtime_data.coordinator.async_refresh()
        await hass.async_block_till_done()

        assert entry.runtime_data.coordinator.last_update_success
        assert hass.states.get(number_entry.entity_id).state == "30"
        write.assert_not_awaited()

        assert await hass.config_entries.async_unload(entry.entry_id)


async def test_successful_coordinator_refresh_synchronizes_repairs(hass) -> None:
    """A controller schema change between polls must surface as a Repair."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={
            "host": "controller.invalid",
            "port": 443,
            "use_ssl": True,
            "verify_ssl": True,
            "username": "user",
            "password": "secret",
            "site": "site_001",
            "device_ids": ["device_001"],
        },
        options={},
        version=2,
    )
    entry.add_to_hass(hass)
    device = json.loads(
        (Path(__file__).parent / "fixtures/device_read_brightness_30.json").read_text()
    )
    settings = json.loads(
        (Path(__file__).parent / "fixtures/etherlighting_settings_read.json").read_text()
    )
    networkconf = json.loads(
        (Path(__file__).parent / "fixtures/networkconf_read.json").read_text()
    )
    parsed_settings = parse_etherlighting_settings_response(settings)
    parsed_labels = tuple(
        NetworkLabel(item["_id"], item["name"]) for item in networkconf["data"]
    )
    with (
        patch(
            "custom_components.unifi_etherlighting.async_create_clientsession",
            return_value=MagicMock(),
        ),
        patch(
            "custom_components.unifi_etherlighting.api.adapters.unifi_os_controller.UniFiOsControllerAdapter.async_read_network_application_version",
            new=AsyncMock(return_value="11.0.81"),
        ),
        patch(
            "custom_components.unifi_etherlighting.api.adapters.unifi_os_device.UniFiOsDeviceAdapter.async_read_devices",
            new=AsyncMock(return_value=(device,)),
        ),
        patch(
            "custom_components.unifi_etherlighting.api.adapters.unifi_os_etherlighting.UniFiOsEtherlightingSettingsAdapter.async_read_settings",
            new=AsyncMock(return_value=parsed_settings),
        ),
        patch(
            "custom_components.unifi_etherlighting.api.adapters.unifi_os_etherlighting.UniFiOsEtherlightingSettingsAdapter.async_read_network_labels",
            new=AsyncMock(return_value=parsed_labels),
        ),
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()

        # This is a read-only simulation of a future UniFi API schema change.
        ether_lighting = device.pop("ether_lighting")
        await entry.runtime_data.coordinator.async_refresh()
        await hass.async_block_till_done()

        registry = ir.async_get(hass)
        issue_id = f"{entry.entry_id}_unsupported_combination"
        assert registry.async_get_issue(DOMAIN, issue_id) is not None

        # The same listener also removes the Repair after a later valid poll.
        device["ether_lighting"] = ether_lighting
        await entry.runtime_data.coordinator.async_refresh()
        await hass.async_block_till_done()
        assert entry.runtime_data.coordinator.data.controller_status == "online"
        assert registry.async_get_issue(DOMAIN, issue_id) is None


async def test_failed_coordinator_refresh_surfaces_schema_repair(hass) -> None:
    """A schema error on a later poll must surface and clear as a Repair."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={
            "host": "controller.invalid",
            "port": 443,
            "use_ssl": True,
            "verify_ssl": True,
            "username": "user",
            "password": "secret",
            "site": "site_001",
            "device_ids": ["device_001"],
        },
        options={},
        version=2,
    )
    entry.add_to_hass(hass)
    device = json.loads(
        (Path(__file__).parent / "fixtures/device_read_brightness_30.json").read_text()
    )
    settings = json.loads(
        (Path(__file__).parent / "fixtures/etherlighting_settings_read.json").read_text()
    )
    networkconf = json.loads(
        (Path(__file__).parent / "fixtures/networkconf_read.json").read_text()
    )
    parsed_settings = parse_etherlighting_settings_response(settings)
    parsed_labels = tuple(
        NetworkLabel(item["_id"], item["name"]) for item in networkconf["data"]
    )
    with (
        patch(
            "custom_components.unifi_etherlighting.async_create_clientsession",
            return_value=MagicMock(),
        ),
        patch(
            "custom_components.unifi_etherlighting.api.adapters.unifi_os_controller.UniFiOsControllerAdapter.async_read_network_application_version",
            new=AsyncMock(return_value="11.0.81"),
        ),
        patch(
            "custom_components.unifi_etherlighting.api.adapters.unifi_os_device.UniFiOsDeviceAdapter.async_read_devices",
            new=AsyncMock(return_value=(device,)),
        ) as read_devices,
        patch(
            "custom_components.unifi_etherlighting.api.adapters.unifi_os_etherlighting.UniFiOsEtherlightingSettingsAdapter.async_read_settings",
            new=AsyncMock(return_value=parsed_settings),
        ),
        patch(
            "custom_components.unifi_etherlighting.api.adapters.unifi_os_etherlighting.UniFiOsEtherlightingSettingsAdapter.async_read_network_labels",
            new=AsyncMock(return_value=parsed_labels),
        ),
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()

        registry = ir.async_get(hass)
        issue_id = f"{entry.entry_id}_api_schema_mismatch"
        assert registry.async_get_issue(DOMAIN, issue_id) is None

        read_devices.side_effect = UniFiSchemaError("changed")
        await entry.runtime_data.coordinator.async_refresh()
        await hass.async_block_till_done()
        assert not entry.runtime_data.coordinator.last_update_success
        assert registry.async_get_issue(DOMAIN, issue_id) is not None

        # A different failure right after a failure still reaches Repairs.
        auth_issue_id = f"{entry.entry_id}_authentication_failed"
        read_devices.side_effect = UniFiPermissionError("denied")
        await entry.runtime_data.coordinator.async_refresh()
        await hass.async_block_till_done()
        assert registry.async_get_issue(DOMAIN, auth_issue_id) is not None
        assert registry.async_get_issue(DOMAIN, issue_id) is not None

        # An unreachable controller settles neither condition.
        read_devices.side_effect = UniFiTransportError(
            "unreachable", request_may_have_been_sent=False
        )
        await entry.runtime_data.coordinator.async_refresh()
        await hass.async_block_till_done()
        assert registry.async_get_issue(DOMAIN, auth_issue_id) is not None
        assert registry.async_get_issue(DOMAIN, issue_id) is not None

        read_devices.side_effect = None
        await entry.runtime_data.coordinator.async_refresh()
        await hass.async_block_till_done()
        assert entry.runtime_data.coordinator.last_update_success
        assert registry.async_get_issue(DOMAIN, issue_id) is None
        assert registry.async_get_issue(DOMAIN, auth_issue_id) is None
