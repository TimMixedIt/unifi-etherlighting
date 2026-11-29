"""UniFi Etherlighting with verified, contract-bound local controls."""

from __future__ import annotations

from asyncio import Lock
from dataclasses import dataclass
from pathlib import Path

from homeassistant.components.http import StaticPathConfig
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from aiohttp import CookieJar

from homeassistant.helpers.aiohttp_client import async_create_clientsession
from homeassistant.helpers import entity_registry as er

from .api.adapters.unifi_os_controller import UniFiOsControllerAdapter
from .api.adapters.unifi_os_device import UniFiOsDeviceAdapter
from .api.adapters.unifi_os_etherlighting import (
    UniFiOsEtherlightingSettingsAdapter,
)
from .api.auth import UniFiAuthSession
from .api.client import UniFiApiClient, build_controller_base_url
from .brightness import DeviceControlService
from .color import EtherlightingColorService
from .const import (
    CONF_DEVICE_IDS,
    CONF_HOST,
    CONF_PASSWORD,
    CONF_PORT,
    CONF_USE_SSL,
    CONF_USERNAME,
    CONF_VERIFY_SSL,
    CONTROL_UNIQUE_ID_SUFFIXES,
    DOMAIN,
)
from .coordinator import EtherlightingDataUpdateCoordinator
from .repairs import async_sync_repairs

PLATFORMS: list[Platform] = [
    Platform.SENSOR,
    Platform.NUMBER,
    Platform.SWITCH,
    Platform.SELECT,
    Platform.LIGHT,
]


@dataclass(slots=True)
class RuntimeData:
    """Controller clients and state held only for the lifetime of one entry."""

    coordinator: EtherlightingDataUpdateCoordinator
    auth: UniFiAuthSession
    controller: UniFiOsControllerAdapter
    adapter: UniFiOsDeviceAdapter
    control_service: DeviceControlService
    color_settings: UniFiOsEtherlightingSettingsAdapter
    color_service: EtherlightingColorService
    controller_unique_id: str


def _controller_base_url(entry: ConfigEntry) -> str:
    return build_controller_base_url(
        entry.data[CONF_HOST], entry.data[CONF_PORT], entry.data[CONF_USE_SSL]
    )


def _remove_stale_controls(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Reconcile only this entry's known, statically created switch controls.

    Keep configured controls even when their device is temporarily missing.
    Colors are dynamic and must not be removed based on a metadata poll.
    """
    controller_id = entry.unique_id or entry.entry_id
    suffixes = CONTROL_UNIQUE_ID_SUFFIXES
    expected = {
        (domain, f"{controller_id}_{device_id}{suffix}")
        for device_id in entry.data.get(CONF_DEVICE_IDS, ())
        if isinstance(device_id, str)
        for domain, suffix in suffixes.items()
    }
    registry = er.async_get(hass)
    for entity in er.async_entries_for_config_entry(registry, entry.entry_id):
        suffix = suffixes.get(entity.domain)
        if (
            entity.platform == DOMAIN
            and suffix is not None
            and entity.unique_id.endswith(suffix)
            and (entity.domain, entity.unique_id) not in expected
        ):
            registry.async_remove(entity.entity_id)


async def async_setup(hass: HomeAssistant, config: dict) -> bool:
    """Serve the bundled dashboard cards with the integration."""
    if hass.http is not None:
        await hass.http.async_register_static_paths(
            [
                StaticPathConfig(
                    f"/{DOMAIN}/frontend",
                    str(Path(__file__).parent / "frontend"),
                    cache_headers=False,
                ),
            ]
        )
    return True


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Authenticate and perform read-only setup; setup never writes a Device."""
    session = async_create_clientsession(
        hass,
        verify_ssl=entry.options.get(CONF_VERIFY_SSL, entry.data[CONF_VERIFY_SSL]),
        cookie_jar=CookieJar(unsafe=True),
    )
    base_url = _controller_base_url(entry)
    auth = UniFiAuthSession(
        session,
        base_url,
        entry.data[CONF_USERNAME],
        entry.data[CONF_PASSWORD],
    )
    client = UniFiApiClient(
        session,
        base_url,
        auth.async_get_csrf_token,
        auth_session=auth,
    )
    controller = UniFiOsControllerAdapter(client)
    adapter = UniFiOsDeviceAdapter(client)
    color_settings = UniFiOsEtherlightingSettingsAdapter(client)
    write_lock = Lock()
    control_service = DeviceControlService(
        auth, controller, adapter, write_lock=write_lock
    )
    color_service = EtherlightingColorService(
        auth, controller, adapter, color_settings, write_lock=write_lock
    )
    coordinator = EtherlightingDataUpdateCoordinator(
        hass,
        entry,
        controller,
        adapter,
        control_service,
        color_settings,
        color_service,
    )
    entry.runtime_data = RuntimeData(
        coordinator=coordinator,
        auth=auth,
        controller=controller,
        adapter=adapter,
        control_service=control_service,
        color_settings=color_settings,
        color_service=color_service,
        controller_unique_id=entry.unique_id or entry.entry_id,
    )

    await coordinator.async_config_entry_first_refresh()
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    _remove_stale_controls(hass, entry)
    entry.async_on_unload(entry.add_update_listener(_async_options_updated))
    await async_sync_repairs(
        hass, entry, coordinator.data, coordinator.last_refresh_error
    )

    def _sync_repairs_after_refresh() -> None:
        """Keep Repairs aligned with the live contract and refresh failures."""
        if coordinator.data is not None:
            entry.async_create_task(
                hass,
                async_sync_repairs(
                    hass, entry, coordinator.data, coordinator.last_refresh_error
                ),
                f"{DOMAIN}_sync_repairs",
            )

    def _sync_repairs_after_successful_refresh() -> None:
        # Failed refreshes are covered by the failure listener below, which
        # also fires when one failure follows another.
        if coordinator.last_update_success:
            _sync_repairs_after_refresh()

    entry.async_on_unload(
        coordinator.async_add_listener(_sync_repairs_after_successful_refresh)
    )
    entry.async_on_unload(
        coordinator.async_add_refresh_failure_listener(_sync_repairs_after_refresh)
    )
    return True


async def _async_options_updated(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Reload after options change."""
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload platforms and close the confirmed controller session."""
    unloaded = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unloaded:
        runtime: RuntimeData = entry.runtime_data
        try:
            await runtime.auth.async_logout()
        except Exception:
            # Unload must not leak credentials or become stuck on a best-effort logout.
            pass
        entry.runtime_data = None
    return unloaded
