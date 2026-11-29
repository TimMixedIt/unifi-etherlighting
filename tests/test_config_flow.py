from __future__ import annotations

from copy import deepcopy
import json
import logging
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

from homeassistant import config_entries
from homeassistant.data_entry_flow import FlowResultType
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.unifi_etherlighting.api.errors import (
    TransportFailureReason,
    UniFiAuthenticationError,
    UniFiPermissionError,
    UniFiResponseError,
    UniFiSchemaError,
    UniFiTransportError,
    UniFiVersionSchemaError,
    VersionSchemaMismatchReason,
)
from custom_components.unifi_etherlighting.config_flow import (
    ConfigFlow,
    ValidationStage,
    ValidationStageError,
    _log_stage_failure,
)
from custom_components.unifi_etherlighting.const import DOMAIN

FIXTURES = Path(__file__).parent / "fixtures"

CONNECTION = {
    "host": "controller.invalid",
    "port": 443,
    "use_ssl": True,
    "verify_ssl": True,
    "username": "user",
    "password": "secret",
    "site": "site_001",
}
DEVICE = json.loads((FIXTURES / "device_read_brightness_30.json").read_text())
READ_ONLY_DEVICE = deepcopy(DEVICE)
READ_ONLY_DEVICE["ether_lighting"]["led_mode"] = "off"


async def _start_validated_flow(hass):
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}, data=None
    )
    assert result["type"] is FlowResultType.FORM
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], CONNECTION
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "devices"
    return result


async def test_user_flow_validates_and_selects_device(hass) -> None:
    with patch(
        "custom_components.unifi_etherlighting.config_flow.ConfigFlow._async_validate_connection",
        new=AsyncMock(return_value=(DEVICE,)),
    ) as validate:
        result = await _start_validated_flow(hass)
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {"device_ids": ["device_001"]}
        )
    assert validate.await_count == 1
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["result"].unique_id == "controller.invalid:443"
    assert result["data"]["site"] == "site_001"
    assert result["data"]["device_ids"] == ["device_001"]
    assert "secret" not in result["title"]


async def test_user_flow_offers_read_only_switch_for_state_monitoring(hass) -> None:
    with patch(
        "custom_components.unifi_etherlighting.config_flow.ConfigFlow._async_validate_connection",
        new=AsyncMock(return_value=(READ_ONLY_DEVICE,)),
    ):
        result = await _start_validated_flow(hass)
        selector_value = next(iter(result["data_schema"].schema.values()))
        assert selector_value.config["options"] == [
            {
                "value": "device_001",
                "label": "USWED72 / 7.4.1.16850 — read-only",
            }
        ]
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {"device_ids": ["device_001"]}
        )

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"]["device_ids"] == ["device_001"]


async def test_duplicate_controller_is_aborted(hass) -> None:
    with patch(
        "custom_components.unifi_etherlighting.config_flow.ConfigFlow._async_validate_connection",
        new=AsyncMock(return_value=(DEVICE,)),
    ):
        first = await _start_validated_flow(hass)
        first = await hass.config_entries.flow.async_configure(
            first["flow_id"], {"device_ids": ["device_001"]}
        )
        assert first["type"] is FlowResultType.CREATE_ENTRY

        second = await _start_validated_flow(hass)
        second = await hass.config_entries.flow.async_configure(
            second["flow_id"], {"device_ids": ["device_001"]}
        )
    assert second["type"] is FlowResultType.ABORT
    assert second["reason"] == "already_configured"


async def test_reauth_updates_only_credentials_and_reloads(hass) -> None:
    entry = MockConfigEntry(
        version=2,
        minor_version=1,
        domain=DOMAIN,
        title="UniFi Etherlighting",
        data={
            **CONNECTION,
            "username": "old_user",
            "password": "old_password",
            "device_ids": ["device_001"],
        },
        source=config_entries.SOURCE_USER,
        options={},
        unique_id="controller.invalid:443",
    )
    entry.add_to_hass(hass)

    with patch(
        "custom_components.unifi_etherlighting.config_flow.ConfigFlow._async_validate_connection",
        new=AsyncMock(return_value=(DEVICE,)),
    ) as validate:
        result = await hass.config_entries.flow.async_init(
            DOMAIN,
            context={
                "source": config_entries.SOURCE_REAUTH,
                "entry_id": entry.entry_id,
            },
            data=dict(entry.data),
        )
        assert result["type"] is FlowResultType.FORM
        assert result["step_id"] == "reauth_confirm"
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {"username": "new_user", "password": "new_password"},
        )

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reauth_successful"
    assert entry.data["username"] == "new_user"
    assert entry.data["password"] == "new_password"
    assert entry.data["site"] == "site_001"
    assert entry.data["device_ids"] == ["device_001"]
    validated = validate.await_args.args[0]
    assert validated["username"] == "new_user"
    assert validated["password"] == "new_password"


async def test_reauth_rejects_bad_credentials_without_updating_entry(hass) -> None:
    entry = MockConfigEntry(
        version=2,
        minor_version=1,
        domain=DOMAIN,
        title="UniFi Etherlighting",
        data={
            **CONNECTION,
            "device_ids": ["device_001"],
        },
        source=config_entries.SOURCE_USER,
        options={},
        unique_id="controller.invalid:443",
    )
    entry.add_to_hass(hass)
    original = dict(entry.data)

    with patch(
        "custom_components.unifi_etherlighting.config_flow.ConfigFlow._async_validate_connection",
        new=AsyncMock(
            side_effect=ValidationStageError(
                ValidationStage.LOGIN,
                UniFiAuthenticationError("synthetic rejection"),
            )
        ),
    ):
        result = await hass.config_entries.flow.async_init(
            DOMAIN,
            context={
                "source": config_entries.SOURCE_REAUTH,
                "entry_id": entry.entry_id,
            },
            data=dict(entry.data),
        )
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {"username": "user", "password": "wrong"},
        )

    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": "invalid_auth"}
    assert entry.data == original


async def test_reconfigure_refreshes_devices_and_updates_only_device_ids(hass) -> None:
    entry = MockConfigEntry(
        version=2,
        minor_version=1,
        domain=DOMAIN,
        title="UniFi Etherlighting",
        data={
            **CONNECTION,
            "device_ids": ["stale_device_id"],
        },
        source=config_entries.SOURCE_USER,
        options={},
        unique_id="controller.invalid:443",
    )
    entry.add_to_hass(hass)
    original = dict(entry.data)

    with patch(
        "custom_components.unifi_etherlighting.config_flow.ConfigFlow._async_validate_connection",
        new=AsyncMock(side_effect=[(READ_ONLY_DEVICE,), (READ_ONLY_DEVICE,)]),
    ) as validate:
        result = await hass.config_entries.flow.async_init(
            DOMAIN,
            context={
                "source": config_entries.SOURCE_RECONFIGURE,
                "entry_id": entry.entry_id,
            },
            data=None,
        )
        assert result["type"] is FlowResultType.FORM
        assert result["step_id"] == "reconfigure"
        validate.assert_not_awaited()

        result = await hass.config_entries.flow.async_configure(result["flow_id"], {})
        assert result["type"] is FlowResultType.FORM
        assert result["step_id"] == "devices"
        assert validate.await_count == 1
        selector_value = next(iter(result["data_schema"].schema.values()))
        assert selector_value.config["options"][0]["label"].endswith(" — read-only")

        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {"device_ids": ["device_001"]}
        )

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reconfigure_successful"
    assert validate.await_count == 2
    assert entry.data == {**original, "device_ids": ["device_001"]}


async def test_reconfigure_rejects_devices_that_changed_since_confirmation(hass) -> None:
    entry = MockConfigEntry(
        version=2,
        minor_version=1,
        domain=DOMAIN,
        title="UniFi Etherlighting",
        data={
            **CONNECTION,
            "device_ids": ["stale_device_id"],
        },
        source=config_entries.SOURCE_USER,
        options={},
        unique_id="controller.invalid:443",
    )
    entry.add_to_hass(hass)
    original = dict(entry.data)
    replacement = deepcopy(DEVICE)
    replacement["_id"] = "device_002"

    with patch(
        "custom_components.unifi_etherlighting.config_flow.ConfigFlow._async_validate_connection",
        new=AsyncMock(side_effect=[(DEVICE,), (replacement,)]),
    ) as validate:
        result = await hass.config_entries.flow.async_init(
            DOMAIN,
            context={
                "source": config_entries.SOURCE_RECONFIGURE,
                "entry_id": entry.entry_id,
            },
            data=None,
        )
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {})
        assert result["step_id"] == "devices"

        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {"device_ids": ["device_001"]}
        )

    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "devices"
    assert result["errors"] == {"base": "no_compatible_devices"}
    selector_value = next(iter(result["data_schema"].schema.values()))
    assert {
        option["value"] for option in selector_value.config["options"]
    } == {"device_002"}
    assert validate.await_count == 2
    assert entry.data == original


async def test_reconfigure_validation_failure_never_updates_device_ids(hass) -> None:
    entry = MockConfigEntry(
        version=2,
        minor_version=1,
        domain=DOMAIN,
        title="UniFi Etherlighting",
        data={
            **CONNECTION,
            "device_ids": ["stale_device_id"],
        },
        source=config_entries.SOURCE_USER,
        options={},
        unique_id="controller.invalid:443",
    )
    entry.add_to_hass(hass)
    original = dict(entry.data)

    with patch(
        "custom_components.unifi_etherlighting.config_flow.ConfigFlow._async_validate_connection",
        new=AsyncMock(
            side_effect=[
                (DEVICE,),
                ValidationStageError(
                    ValidationStage.DEVICE_READ,
                    UniFiResponseError("HTTP 404 synthetic response"),
                ),
            ]
        ),
    ) as validate:
        result = await hass.config_entries.flow.async_init(
            DOMAIN,
            context={
                "source": config_entries.SOURCE_RECONFIGURE,
                "entry_id": entry.entry_id,
            },
            data=None,
        )
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {})
        assert result["step_id"] == "devices"

        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {"device_ids": ["device_001"]}
        )

    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "devices"
    assert result["errors"] == {"base": "site_not_found"}
    assert validate.await_count == 2
    assert entry.data == original


async def test_no_compatible_devices_stays_in_user_step(hass) -> None:
    with patch(
        "custom_components.unifi_etherlighting.config_flow.ConfigFlow._async_validate_connection",
        new=AsyncMock(side_effect=Exception("safe synthetic failure")),
    ):
        result = await hass.config_entries.flow.async_init(
            DOMAIN,
            context={"source": config_entries.SOURCE_USER},
            data=CONNECTION,
        )
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": "unknown"}


async def test_permission_failure_is_not_reported_as_bad_credentials(hass) -> None:
    with patch(
        "custom_components.unifi_etherlighting.config_flow.ConfigFlow._async_validate_connection",
        new=AsyncMock(
            side_effect=ValidationStageError(
                ValidationStage.LOGIN, UniFiPermissionError("synthetic denial")
            )
        ),
    ):
        result = await hass.config_entries.flow.async_init(
            DOMAIN,
            context={"source": config_entries.SOURCE_USER},
            data=CONNECTION,
        )
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": "insufficient_permissions"}


async def test_successful_validation_is_not_masked_by_logout_failure(
    hass, caplog: pytest.LogCaptureFixture
) -> None:
    """A cleanup failure after successful reads must not look like bad credentials."""
    caplog.set_level(
        logging.WARNING, logger="custom_components.unifi_etherlighting.config_flow"
    )
    auth = MagicMock()
    auth.authenticated = True
    auth.async_login = AsyncMock()
    auth.async_logout = AsyncMock(
        side_effect=UniFiAuthenticationError(
            "Controller logout failed (HTTP 403 sensitive diagnostic marker)"
        )
    )
    auth.async_get_csrf_token = AsyncMock(return_value=None)

    controller = MagicMock()
    controller.async_read_network_application_version = AsyncMock(
        return_value="10.5.66"
    )
    devices = MagicMock()
    devices.async_read_devices = AsyncMock(return_value=[DEVICE])

    with (
        patch(
            "custom_components.unifi_etherlighting.config_flow.async_create_clientsession"
        ),
        patch(
            "custom_components.unifi_etherlighting.config_flow.UniFiAuthSession",
            return_value=auth,
        ),
        patch("custom_components.unifi_etherlighting.config_flow.UniFiApiClient"),
        patch(
            "custom_components.unifi_etherlighting.config_flow.UniFiOsControllerAdapter",
            return_value=controller,
        ),
        patch(
            "custom_components.unifi_etherlighting.config_flow.UniFiOsDeviceAdapter",
            return_value=devices,
        ),
    ):
        flow = ConfigFlow()
        flow.hass = hass
        compatible = await flow._async_validate_connection(CONNECTION)

    assert compatible == (DEVICE,)
    auth.async_logout.assert_awaited_once()
    auth.async_invalidate.assert_called_once()
    assert "stage=logout" in caplog.text
    assert "category=validation_logout" in caplog.text
    assert "http_status=403" in caplog.text
    assert "sensitive diagnostic marker" not in caplog.text


async def test_validation_accepts_read_only_v11_switch_without_writing(hass) -> None:
    auth = MagicMock()
    auth.authenticated = True
    auth.async_login = AsyncMock()
    auth.async_logout = AsyncMock()
    auth.async_get_csrf_token = AsyncMock(return_value=None)
    controller = MagicMock()
    controller.async_read_network_application_version = AsyncMock(
        return_value="11.0.81"
    )
    devices = MagicMock()
    devices.async_read_devices = AsyncMock(return_value=[READ_ONLY_DEVICE])
    devices.async_write_device = AsyncMock()

    with (
        patch(
            "custom_components.unifi_etherlighting.config_flow.async_create_clientsession"
        ),
        patch(
            "custom_components.unifi_etherlighting.config_flow.UniFiAuthSession",
            return_value=auth,
        ),
        patch("custom_components.unifi_etherlighting.config_flow.UniFiApiClient"),
        patch(
            "custom_components.unifi_etherlighting.config_flow.UniFiOsControllerAdapter",
            return_value=controller,
        ),
        patch(
            "custom_components.unifi_etherlighting.config_flow.UniFiOsDeviceAdapter",
            return_value=devices,
        ),
    ):
        flow = ConfigFlow()
        flow.hass = hass
        compatible = await flow._async_validate_connection(CONNECTION)

    assert compatible == (READ_ONLY_DEVICE,)
    devices.async_read_devices.assert_awaited_once_with("site_001")
    devices.async_write_device.assert_not_awaited()


async def test_failed_version_read_stops_before_device_read_or_write(hass) -> None:
    auth = MagicMock()
    auth.authenticated = True
    auth.async_login = AsyncMock()
    auth.async_logout = AsyncMock()
    auth.async_get_csrf_token = AsyncMock(return_value=None)

    controller = MagicMock()
    controller.async_read_network_application_version = AsyncMock(
        side_effect=UniFiVersionSchemaError(
            VersionSchemaMismatchReason.VERSION_FIELD_MISSING
        )
    )
    devices = MagicMock()
    devices.async_read_devices = AsyncMock()
    devices.async_write_device = AsyncMock()

    with (
        patch(
            "custom_components.unifi_etherlighting.config_flow.async_create_clientsession"
        ),
        patch(
            "custom_components.unifi_etherlighting.config_flow.UniFiAuthSession",
            return_value=auth,
        ),
        patch("custom_components.unifi_etherlighting.config_flow.UniFiApiClient"),
        patch(
            "custom_components.unifi_etherlighting.config_flow.UniFiOsControllerAdapter",
            return_value=controller,
        ),
        patch(
            "custom_components.unifi_etherlighting.config_flow.UniFiOsDeviceAdapter",
            return_value=devices,
        ),
    ):
        flow = ConfigFlow()
        flow.hass = hass
        with pytest.raises(ValidationStageError) as caught:
            await flow._async_validate_connection(CONNECTION)

    assert caught.value.stage is ValidationStage.VERSION_READ
    assert isinstance(caught.value.cause, UniFiVersionSchemaError)
    auth.async_login.assert_awaited_once()
    devices.async_read_devices.assert_not_awaited()
    devices.async_write_device.assert_not_awaited()


@pytest.mark.parametrize(
    "stage",
    [
        ValidationStage.SESSION,
        ValidationStage.LOGIN,
        ValidationStage.VERSION_READ,
        ValidationStage.DEVICE_READ,
        ValidationStage.COMPATIBILITY,
    ],
)
async def test_unexpected_validation_error_preserves_stage(hass, stage) -> None:
    session = MagicMock()
    auth = MagicMock()
    auth.authenticated = stage not in {ValidationStage.SESSION, ValidationStage.LOGIN}
    auth.async_login = AsyncMock()
    auth.async_logout = AsyncMock()
    auth.async_get_csrf_token = AsyncMock(return_value=None)
    controller = MagicMock()
    controller.async_read_network_application_version = AsyncMock(
        return_value="10.5.62"
    )
    devices = MagicMock()
    devices.async_read_devices = AsyncMock(return_value=[DEVICE])

    if stage is ValidationStage.LOGIN:
        auth.async_login.side_effect = RuntimeError("sensitive diagnostic marker")
    elif stage is ValidationStage.VERSION_READ:
        controller.async_read_network_application_version.side_effect = RuntimeError(
            "sensitive diagnostic marker"
        )
    elif stage is ValidationStage.DEVICE_READ:
        devices.async_read_devices.side_effect = RuntimeError(
            "sensitive diagnostic marker"
        )

    session_factory = MagicMock(return_value=session)
    if stage is ValidationStage.SESSION:
        session_factory.side_effect = RuntimeError("sensitive diagnostic marker")

    compatibility = MagicMock(return_value=True)
    if stage is ValidationStage.COMPATIBILITY:
        compatibility.side_effect = RuntimeError("sensitive diagnostic marker")

    with (
        patch(
            "custom_components.unifi_etherlighting.config_flow.async_create_clientsession",
            session_factory,
        ),
        patch(
            "custom_components.unifi_etherlighting.config_flow.UniFiAuthSession",
            return_value=auth,
        ),
        patch("custom_components.unifi_etherlighting.config_flow.UniFiApiClient"),
        patch(
            "custom_components.unifi_etherlighting.config_flow.UniFiOsControllerAdapter",
            return_value=controller,
        ),
        patch(
            "custom_components.unifi_etherlighting.config_flow.UniFiOsDeviceAdapter",
            return_value=devices,
        ),
        patch(
            "custom_components.unifi_etherlighting.config_flow.device_read_contract_is_supported",
            compatibility,
        ),
    ):
        flow = ConfigFlow()
        flow.hass = hass
        with pytest.raises(ValidationStageError) as caught:
            await flow._async_validate_connection(CONNECTION)

    assert caught.value.stage is stage
    assert str(caught.value) == f"Config-flow validation failed at stage={stage.value}"
    assert "sensitive diagnostic marker" not in str(caught.value)


@pytest.mark.parametrize(
    ("stage", "error_key"),
    [
        (ValidationStage.SESSION, "validation_session"),
        (ValidationStage.LOGIN, "validation_login"),
        (ValidationStage.VERSION_READ, "validation_version_read"),
        (ValidationStage.DEVICE_READ, "validation_device_read"),
        (ValidationStage.COMPATIBILITY, "validation_compatibility"),
    ],
)
async def test_stage_error_is_exposed_without_cause_details(
    hass,
    caplog: pytest.LogCaptureFixture,
    stage: ValidationStage,
    error_key: str,
) -> None:
    caplog.set_level(
        logging.WARNING, logger="custom_components.unifi_etherlighting.config_flow"
    )
    staged_error = ValidationStageError(
        stage, UniFiSchemaError("sensitive diagnostic marker")
    )
    with patch(
        "custom_components.unifi_etherlighting.config_flow.ConfigFlow._async_validate_connection",
        new=AsyncMock(side_effect=staged_error),
    ):
        result = await hass.config_entries.flow.async_init(
            DOMAIN,
            context={"source": config_entries.SOURCE_USER},
            data=CONNECTION,
        )

    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": error_key}
    assert f"stage={stage.value}" in caplog.text
    assert f"category={error_key}" in caplog.text
    assert "exception_type=UniFiSchemaError" in caplog.text
    assert "sensitive diagnostic marker" not in caplog.text


@pytest.mark.parametrize(
    ("stage", "cause", "error_key"),
    [
        (
            ValidationStage.LOGIN,
            UniFiAuthenticationError("sensitive diagnostic marker"),
            "invalid_auth",
        ),
        (
            ValidationStage.VERSION_READ,
            UniFiPermissionError("sensitive diagnostic marker"),
            "insufficient_permissions",
        ),
        (
            ValidationStage.DEVICE_READ,
            UniFiResponseError("HTTP 404 sensitive diagnostic marker"),
            "site_not_found",
        ),
        (
            ValidationStage.LOGIN,
            UniFiTransportError(
                "safe TLS failure",
                request_may_have_been_sent=False,
                reason=TransportFailureReason.TLS,
            ),
            "invalid_ssl",
        ),
        (
            ValidationStage.LOGIN,
            UniFiTransportError(
                "safe timeout",
                request_may_have_been_sent=False,
                reason=TransportFailureReason.TIMEOUT,
            ),
            "timeout",
        ),
        (
            ValidationStage.LOGIN,
            UniFiTransportError(
                "safe connection failure",
                request_may_have_been_sent=False,
            ),
            "cannot_connect",
        ),
    ],
)
async def test_staged_known_error_keeps_existing_ui_class(
    hass,
    stage: ValidationStage,
    cause: Exception,
    error_key: str,
) -> None:
    with patch(
        "custom_components.unifi_etherlighting.config_flow.ConfigFlow._async_validate_connection",
        new=AsyncMock(side_effect=ValidationStageError(stage, cause)),
    ):
        result = await hass.config_entries.flow.async_init(
            DOMAIN,
            context={"source": config_entries.SOURCE_USER},
            data=CONNECTION,
        )

    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": error_key}


def test_safe_stage_log_keeps_only_numeric_http_status(
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(
        logging.WARNING, logger="custom_components.unifi_etherlighting.config_flow"
    )
    error = ValidationStageError(
        ValidationStage.DEVICE_READ,
        UniFiSchemaError("HTTP 503 sensitive diagnostic marker"),
    )

    _log_stage_failure(error, "validation_device_read")

    assert "stage=device_read" in caplog.text
    assert "http_status=503" in caplog.text
    assert "sensitive diagnostic marker" not in caplog.text


def _validation_patches(devices_return, auth):
    controller = MagicMock()
    controller.async_read_network_application_version = AsyncMock(
        return_value="10.6.101"
    )
    devices = MagicMock()
    devices.async_read_devices = AsyncMock(return_value=devices_return)
    return (
        patch(
            "custom_components.unifi_etherlighting.config_flow.async_create_clientsession"
        ),
        patch(
            "custom_components.unifi_etherlighting.config_flow.UniFiAuthSession",
            return_value=auth,
        ),
        patch("custom_components.unifi_etherlighting.config_flow.UniFiApiClient"),
        patch(
            "custom_components.unifi_etherlighting.config_flow.UniFiOsControllerAdapter",
            return_value=controller,
        ),
        patch(
            "custom_components.unifi_etherlighting.config_flow.UniFiOsDeviceAdapter",
            return_value=devices,
        ),
    )


async def test_incompatible_switch_reports_failed_checks_without_values(
    hass, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(
        logging.WARNING, logger="custom_components.unifi_etherlighting.config_flow"
    )
    sparse = json.loads(json.dumps(DEVICE))
    sparse["model"] = "USPXG10"
    sparse["name"] = "secret-switch-name"
    sparse["ether_lighting"].pop("brightness")
    sparse["ether_lighting"]["mode"] = "unexpected"
    unrelated_ap = {"type": "uap", "model": "U7PRO", "_id": "ap_001"}
    auth = MagicMock()
    auth.authenticated = True
    auth.async_login = AsyncMock()
    auth.async_logout = AsyncMock()
    auth.async_get_csrf_token = AsyncMock(return_value=None)

    patches = _validation_patches([unrelated_ap, sparse], auth)
    with patches[0], patches[1], patches[2], patches[3], patches[4]:
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": config_entries.SOURCE_USER}, data=None
        )
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], CONNECTION
        )

    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "user"
    assert result["errors"] == {"base": "no_compatible_devices_detail"}
    assert result["description_placeholders"] == {
        "details": "USPXG10: ether_lighting.brightness, ether_lighting.mode"
    }
    assert "ether_lighting.brightness" in caplog.text
    assert "secret-switch-name" not in caplog.text
    assert "U7PRO" not in caplog.text


def test_mismatch_summary_sanitizes_models_and_bounds_output() -> None:
    from custom_components.unifi_etherlighting.config_flow import (
        _read_contract_mismatch_summary,
    )

    assert _read_contract_mismatch_summary(()) == "no_switch_returned"
    assert _read_contract_mismatch_summary(({"type": "uap"},)) == "no_switch_returned"
    odd = {"type": "usw", "model": "bad model!\n{x}"}
    assert _read_contract_mismatch_summary((odd,)).startswith("switch: ")
    many = tuple({"type": "usw", "model": f"M{i}"} for i in range(6))
    summary = _read_contract_mismatch_summary(many)
    assert summary.count("M") == 4
    assert summary.endswith("+2 more")


async def test_reconfigure_and_reauth_use_verify_ssl_option(hass) -> None:
    """Validation must use the same TLS verification as the running entry."""
    entry = MockConfigEntry(
        version=2,
        minor_version=1,
        domain=DOMAIN,
        title="UniFi Etherlighting",
        data={**CONNECTION, "device_ids": ["device_001"]},
        source=config_entries.SOURCE_USER,
        options={"verify_ssl": False},
        unique_id="controller.invalid:443",
    )
    entry.add_to_hass(hass)

    with patch(
        "custom_components.unifi_etherlighting.config_flow.ConfigFlow._async_validate_connection",
        new=AsyncMock(return_value=(DEVICE,)),
    ) as validate:
        result = await hass.config_entries.flow.async_init(
            DOMAIN,
            context={
                "source": config_entries.SOURCE_RECONFIGURE,
                "entry_id": entry.entry_id,
            },
            data=None,
        )
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {})
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {"device_ids": ["device_001"]}
        )
        assert result["reason"] == "reconfigure_successful"

        result = await hass.config_entries.flow.async_init(
            DOMAIN,
            context={
                "source": config_entries.SOURCE_REAUTH,
                "entry_id": entry.entry_id,
            },
            data=dict(entry.data),
        )
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {"username": "user", "password": "secret"}
        )
        assert result["reason"] == "reauth_successful"

    assert validate.await_count == 3
    assert all(
        call.args[0]["verify_ssl"] is False for call in validate.await_args_list
    )
    assert entry.data["verify_ssl"] is True
