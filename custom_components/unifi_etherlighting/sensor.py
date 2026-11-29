"""Bounded status and capability sensors."""

from __future__ import annotations

from typing import Any

from homeassistant.components.sensor import SensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import Event, HomeAssistant, callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import RuntimeData
from .const import (
    CONF_DIAGNOSTIC_SENSORS,
    CONF_SITE,
    CONTROL_UNIQUE_ID_SUFFIXES,
    DOMAIN,
    VERSION,
)
from .coordinator import EtherlightingCoordinatorData
from .entity import (
    EtherlightingControllerEntity,
    color_light_unique_id,
    configured_device_ids,
    device_control_unique_id,
)
from .port_display import display_port_attributes
from .write_readiness import (
    device_control_summary,
    effective_write_ready,
    effective_write_readiness,
)


def _capability_map(
    data: EtherlightingCoordinatorData, state: str | None = None
) -> dict[str, str]:
    return {
        evidence.capability: evidence.evidence.value
        if state is None
        else evidence.state.value
        for evidence in data.capabilities
        if state is None or evidence.state.value == state
    }


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    """Add the rack catalog and any enabled entry-level diagnostics."""
    runtime: RuntimeData = entry.runtime_data
    async_add_entities([EtherlightingRackSensor(runtime, entry)])
    if not entry.options.get(CONF_DIAGNOSTIC_SENSORS, True):
        return
    async_add_entities(
        [
            EtherlightingStatusSensor(
                runtime.coordinator, runtime.controller_unique_id
            ),
            EtherlightingVersionSensor(
                runtime.coordinator, runtime.controller_unique_id
            ),
            EtherlightingCapabilitySensor(
                runtime.coordinator, runtime.controller_unique_id, "confirmed"
            ),
            EtherlightingCapabilitySensor(
                runtime.coordinator, runtime.controller_unique_id, "candidate"
            ),
            EtherlightingCapabilitySensor(
                runtime.coordinator, runtime.controller_unique_id, "unsupported"
            ),
            EtherlightingWriteCapabilitySensor(
                runtime.coordinator, runtime.controller_unique_id
            ),
        ]
    )


class EtherlightingRackSensor(EtherlightingControllerEntity, SensorEntity):
    """Expose one site catalog and links to its registered native controls."""

    _attr_name = "Etherlighting rack"
    _attr_icon = "mdi:server-network"
    _unrecorded_attributes = frozenset({"etherlighting_rack"})
    _control_domains = {
        "brightness": "number",
        "mode": "select",
        "breathing": "switch",
    }

    def __init__(self, runtime: RuntimeData, entry: ConfigEntry) -> None:
        super().__init__(runtime.coordinator, runtime.controller_unique_id)
        self._attr_unique_id = f"{runtime.controller_unique_id}_etherlighting_rack"
        self._entry = entry
        self._site = entry.data[CONF_SITE]
        self._configured = frozenset(configured_device_ids(entry))
        self._published_entity_ids: set[str] = set()

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self.async_on_remove(
            self.hass.bus.async_listen(
                er.EVENT_ENTITY_REGISTRY_UPDATED, self._async_registry_updated
            )
        )

    @callback
    def _async_registry_updated(
        self, event: Event[er.EventEntityRegistryUpdatedData]
    ) -> None:
        entity_id = event.data["entity_id"]
        if entity_id.split(".", 1)[0] not in ("number", "select", "switch", "light"):
            return
        entity = er.async_get(self.hass).async_get(entity_id)
        if (
            entity_id in self._published_entity_ids
            or (
                entity is not None
                and entity.config_entry_id == self._entry.entry_id
                and entity.platform == DOMAIN
            )
        ):
            self.async_write_ha_state()

    @property
    def available(self) -> bool:
        """Keep the known rack visible when a later controller poll fails."""
        return self.coordinator.data is not None

    @property
    def native_value(self) -> str:
        return "online" if self.coordinator.last_update_success else "offline"

    def _registered_entity(self, domain: str, unique_id: str) -> str | None:
        registry = er.async_get(self.hass)
        entity_id = registry.async_get_entity_id(domain, DOMAIN, unique_id)
        if entity_id is None:
            return None
        entity = registry.async_get(entity_id)
        if (
            entity is None
            or entity.disabled
            or entity.config_entry_id != self._entry.entry_id
        ):
            return None
        self._published_entity_ids.add(entity_id)
        return entity_id

    @property
    def extra_state_attributes(self) -> dict[str, object]:
        data = self.coordinator.data
        controller_id = self._controller_unique_id
        self._published_entity_ids.clear()
        switches = []
        for switch in data.rack_switches:
            controls = {}
            if switch.identifier in self._configured:
                for control, domain in self._control_domains.items():
                    entity_id = self._registered_entity(
                        domain,
                        device_control_unique_id(
                            controller_id,
                            switch.identifier,
                            CONTROL_UNIQUE_ID_SUFFIXES[domain],
                        ),
                    )
                    if entity_id is not None:
                        controls[control] = entity_id
            switches.append(
                {
                    "id": switch.opaque_id,
                    "name": switch.name,
                    "model": switch.model,
                    "available": self.coordinator.last_update_success and switch.online,
                    "brightness": switch.brightness,
                    "mode": switch.mode,
                    "behavior": switch.behavior,
                    "enabled": switch.enabled,
                    "ports": display_port_attributes(
                        switch.ports, switch.mode, data.colors
                    ),
                    "controls": controls,
                }
            )
        colors = []
        for color in data.colors:
            entity_id = self._registered_entity(
                "light", color_light_unique_id(controller_id, color.category, color.key)
            )
            if entity_id is not None:
                colors.append(
                    {"name": color.name, "category": color.category, "entity": entity_id}
                )
        return {
            "etherlighting_rack": {
                "site": self._site,
                "switches": switches,
                "colors": colors,
            }
        }


class EtherlightingStatusSensor(EtherlightingControllerEntity, SensorEntity):
    _attr_translation_key = "integration_status"

    def __init__(self, coordinator: Any, controller_unique_id: str) -> None:
        super().__init__(coordinator, controller_unique_id)
        self._attr_unique_id = f"{controller_unique_id}_integration_status"

    @property
    def native_value(self) -> str:
        return self.coordinator.data.controller_status

    @property
    def extra_state_attributes(self) -> dict[str, object]:
        return {
            # This is sourced from the loaded Python module, so it can reveal a
            # HACS update that has not yet been applied by a full HA reload.
            "runtime_integration_version": VERSION,
            **_capability_map(self.coordinator.data),
            "compatibility_profile": self.coordinator.data.compatibility_profile,
            "network_api_generation_supported": (
                self.coordinator.data.network_api_generation_supported
            ),
            "contract_compatible_device_count": (
                self.coordinator.data.contract_compatible_device_count
            ),
            "configured_device_count": self.coordinator.data.configured_device_count,
            "returned_device_count": self.coordinator.data.returned_device_count,
            "returned_switch_count": self.coordinator.data.returned_switch_count,
            "selected_device_count": self.coordinator.data.selected_device_count,
            "read_contract_compatible_device_count": (
                self.coordinator.data.read_contract_compatible_device_count
            ),
            "runtime_read_contract_reason": (
                self.coordinator.data.runtime_read_contract_reason
            ),
            "read_contract_mismatch_fields": list(
                self.coordinator.data.read_contract_mismatch_fields
            ),
        }


class EtherlightingVersionSensor(EtherlightingControllerEntity, SensorEntity):
    _attr_translation_key = "network_application_version"

    def __init__(self, coordinator: Any, controller_unique_id: str) -> None:
        super().__init__(coordinator, controller_unique_id)
        self._attr_unique_id = f"{controller_unique_id}_network_application_version"

    @property
    def native_value(self) -> str:
        return self.coordinator.data.network_application_version or "unknown"


class EtherlightingWriteCapabilitySensor(EtherlightingControllerEntity, SensorEntity):
    """Expose effective runtime readiness separately from the release-wide gate."""

    _attr_translation_key = "brightness_write_capability"

    def __init__(self, coordinator: Any, controller_unique_id: str) -> None:
        super().__init__(coordinator, controller_unique_id)
        self._attr_unique_id = f"{controller_unique_id}_brightness_write_capability"

    @property
    def native_value(self) -> str:
        data = self.coordinator.data
        return effective_write_readiness(
            data.write_capability, data.devices, data.colors
        )

    @property
    def extra_state_attributes(self) -> dict[str, object]:
        data = self.coordinator.data
        devices = data.devices
        return {
            # ``write_capability`` used to be this sensor's state.  Keep the
            # release-wide gate visible, but do not present it as a per-device
            # permission to write.
            "global_write_capability": data.write_capability,
            "effective_write_ready": effective_write_ready(
                data.write_capability, devices, data.colors
            ),
            **device_control_summary(devices),
            "write_block_reason": data.write_block_reason,
            "missing_confirmed_fields": list(
                data.missing_confirmed_fields
            ),
        }


class EtherlightingCapabilitySensor(EtherlightingControllerEntity, SensorEntity):
    def __init__(
        self, coordinator: Any, controller_unique_id: str, capability_state: str
    ) -> None:
        super().__init__(coordinator, controller_unique_id)
        self._capability_state = capability_state
        self._attr_translation_key = f"{capability_state}_capabilities"
        self._attr_unique_id = f"{controller_unique_id}_{capability_state}_capabilities"

    @property
    def native_value(self) -> str:
        capabilities = _capability_map(self.coordinator.data, self._capability_state)
        return self._capability_state if capabilities else "none"

    @property
    def extra_state_attributes(self) -> dict[str, str]:
        return _capability_map(self.coordinator.data, self._capability_state)
