# UniFi Etherlighting for Home Assistant

[![Tests](https://github.com/TimMixedIt/unifi-etherlighting/actions/workflows/tests.yml/badge.svg)](https://github.com/TimMixedIt/unifi-etherlighting/actions/workflows/tests.yml)
[![Home Assistant validation](https://github.com/TimMixedIt/unifi-etherlighting/actions/workflows/validate.yml/badge.svg)](https://github.com/TimMixedIt/unifi-etherlighting/actions/workflows/validate.yml)
[![HACS validation](https://github.com/TimMixedIt/unifi-etherlighting/actions/workflows/hacs.yml/badge.svg)](https://github.com/TimMixedIt/unifi-etherlighting/actions/workflows/hacs.yml)

## Project status and AI collaboration

This project was developed in collaboration with AI tools and is still evolving.
Full functionality and reliability cannot currently be guaranteed across all
switch models, firmware versions and Home Assistant/UniFi combinations. Automated
tests and passing CI checks do not replace testing on real hardware.

If something does not work, please [open an issue](https://github.com/TimMixedIt/unifi-etherlighting/issues/new/choose)
with your versions, switch model and redacted diagnostics. Contributions and
practical help are very welcome: testing, code reviews, fixes, documentation and
verified device captures all help improve the integration. If you would like to
contribute, get in touch through an issue or a pull request. We are asking for
your help and experience, not money or donations.

Local Home Assistant integration for verified UniFi Etherlighting controls,
installable through the Home Assistant Marketplace (formerly HACS). It supports:

- Brightness as a `number` entity.
- Breathing mode as a `switch` entity.
- Network/Speed mode as a `select` entity.
- One native RGB color picker per VLAN/network.
- Native RGB color pickers for FE, GbE, 2.5GbE, 5GbE and 10GbE.
- A [Lovelace rack card](#etherlighting-rack-dashboard-card) for multiple UniFi switches.

No UniFi Cloud connection, SSH access, external telemetry or raw API service is
used.

## Safe controller-update support

The integration is not pinned to one exact Network patch version, switch model
or firmware build. Runtime compatibility is established using two independent
gates:

1. The Network Application must report version 10.5.62 or newer. There is no
   upper version limit: newer majors (for example Network 11) are accepted as
   long as gate 2 still passes.
2. Every selected switch must expose the bounded Etherlighting read schema
   (`brightness`, `behavior` and `mode`) at runtime. The complete Device write
   schema is checked separately before controls or colors can write.

Network updates, including a new major, therefore keep working when the live
API contract is unchanged. A changed/missing read schema or a Network version
below 10.5.62 fails closed. If only a write-only companion field changed, the
switch can instead be selected as **read-only**: its three current values stay
visible, while Etherlighting and color writes are disabled and Home Assistant
creates a Repair explaining why.

The schema check, the pre-write re-read and the post-write read-back are what
protect your controller; the version number alone is only a lower bound.

Starting with 0.5.10, DHCP configurations may omit static IP/DNS companion
fields, while static configurations still require the complete field set.
Switches whose Device response omits the entire LCD (`lcm_*`) group may also
pass the write contract. Present companion fields are preserved; partial LCD
groups remain blocked. These variants are covered by synthetic regression
tests based on issues #22 and #40. Reversible live validation on the affected
models is still pending; they are not yet listed as live-validated below.

0.5.11 fixes a compatibility regression in 0.5.10: additional type restrictions
on preserved LCD/network companion values could make previously writable
switches read-only. Complete companion groups use the established contract
again; sparse DHCP and LCD-free support and independent read-back checks remain.

0.5.12 closes several fail-closed gaps: a failed read-back after a Device write
now blocks further writes to that switch, the authentication and API-schema
Repairs appear (and stay in step across consecutive failed refreshes),
reconfigure and reauth honor the TLS verification option, and the central
write gate also stops color writes. Control error messages are unified;
entities, unique IDs and the write contract are unchanged.

0.5.13 restores writes on UniFi Network 11.1.58 when the Device response omits
`ether_lighting.led_mode`. Like the UniFi Network form, the integration treats
the missing field as `etherlighting` and sends it with the write; an explicit
other mode such as `standard` still blocks writes. Color refreshes now verify
the controller response against the values actually sent. The omitted-field
case is covered by synthetic tests and the UniFi frontend source, not yet by a
live test on an affected switch.

## Write safety

Before every Device write the integration:

1. Re-reads the Network version and complete Device object.
2. Validates the current complete Device write contract.
3. Builds the full UI-observed payload from the current Device state.
4. Changes exactly one allowlisted Etherlighting value.
5. Sends the request exactly once.
6. Validates HTTP success, `meta.rc`, response state and an independent read.

Color writes preserve both complete override arrays, change one color, perform
the UI-observed no-op Device refresh and independently verify both resources.
The controller's live-observed normalization of one RGB channel by one step is
accepted only when an independent read confirms it and every other setting is
preserved. Larger or multi-channel differences fail closed. Writes are never
retried automatically. An indeterminate result blocks further writes for the
affected Device or Site.

## Installation

### Home Assistant Marketplace (Home Assistant 2026.11 and newer)

[![Open your Home Assistant instance and open this repository in the Marketplace.](https://my.home-assistant.io/badges/marketplace_repository.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=TimMixedIt&repository=unifi-etherlighting&category=integration)

Since Home Assistant 2026.11, HACS is built into Home Assistant as the
[Marketplace](https://www.home-assistant.io/integrations/marketplace/). A
separate HACS installation is no longer needed. Existing HACS installations,
including this custom repository, are migrated automatically on first start.

This integration is added as a custom repository. Custom repositories require
a connected GitHub account; the Marketplace asks for it when you add the
repository and uses it to check for new versions every 48 hours.

1. Go to **Settings → Marketplace**.
2. In the upper-right corner, select **Add from link**.
3. Under **GitHub link**, enter `TimMixedIt/unifi-etherlighting` and select
   **Add**. If asked, choose **Integration** under **Type**.
4. Open the repository in the list and install the latest release.
5. Restart Home Assistant.
6. Go to **Settings → Devices & services → Add integration**.
7. Select **UniFi Etherlighting**.

### HACS (Home Assistant before 2026.11)

[![Open your Home Assistant instance and add this repository to HACS.](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=TimMixedIt&repository=unifi-etherlighting&category=integration)

1. Add this repository to HACS as an Integration custom repository.
2. Install the latest release and restart Home Assistant.
3. Go to **Settings → Devices & services → Add integration**.
4. Select **UniFi Etherlighting**.

Use a dedicated local UniFi account with access to the Network application and
the selected Site. Setup performs login and read-only validation; it never
performs a test write. Self-signed certificates require explicitly disabling
TLS certificate verification.

If credentials later expire or change, Home Assistant starts a reauthentication
flow instead of requiring the integration to be removed and recreated.

If UniFi no longer returns a previously selected switch, use **Reconfigure** on
the integration. Home Assistant rereads the controller and requires an explicit
selection from the currently compatible switches; it never automatically
substitutes another switch or changes a controller setting during this flow.
Switches labelled **read-only** have a valid state contract but an incomplete
Device write contract. They can be selected for monitoring; control and color
writes remain unavailable until a verified UniFi UI capture confirms the new
write shape.

## Etherlighting Rack dashboard card

**UniFi Etherlighting Rack** arranges one or more discovered switches in a
single Lovelace card. The picker shows the name set in UniFi and the model.
Enterprise series are outside the rack's current scope. You can arrange the
switches using the drag handles or the move buttons. An unavailable switch
keeps its place in the rack.

1. Install UniFi Etherlighting 0.6.0 or newer and restart Home Assistant.
2. Open **Settings → Dashboards → Resources** and add
   `/unifi_etherlighting/frontend/switch-card.js` as a **JavaScript module**.
   Enable Advanced Mode in your user profile to see **Resources**. For YAML
   resources, put the same URL under `lovelace.resources` with `type: module`.
3. Reload the dashboard. Select **Add card → By card** and search for
   **UniFi Etherlighting Rack**. Select your switches, then save the card.
   A dashboard already using this module shares the resource with the rack.

The editor saves the switch order and optional background and label colors
with the card. Use **Use theme** to restore Home Assistant's colors.
The rack includes model-specific front panels for 15 Pro Max, Pro HD and
Pro XG models, including Pro XG Aggregation. A switch with a layout outside
that catalog shows a schematic view of its reported ports. On a narrow
card, **Zoom ports** opens the detailed front. Select a port to see its
link state and any reported speed or VLAN.

Discovery uses the existing UniFi site poll. Configure a discovered device
in the integration to enable its own brightness, color mode and Breathing
controls. The **LED colors** section adjusts the real VLAN or speed color
rule for the labelled UniFi site when Home Assistant can verify that
change. Other switches on the site can use the same rule.

The browser animates Breathing with a staggered three-second cycle based on
a Pro Max 24 PoE recording. The animation on other models is an
approximation. Reduced-motion preferences keep the lights steady. Link
and color data follow the integration's polling interval.

Saved beta single-switch cards continue to load with their existing
configuration. The rack is the unified entry in the card picker.

The front panels use the port layouts in the [Ubiquiti switching specifications](https://techspecs.ui.com/unifi/switching).

## Compatibility

Live validation currently covers:

| Controller | Network Application | Device type | Model | Firmware |
|---|---:|---|---|---|
| UniFi OS | 10.5.62 | `usw` | USWED72 | 7.4.1.16850 |
| UniFi OS | 10.5.66 | `usw` | USWED72 | 7.4.1.16850 |
| UniFi OS | 11.1.58 | `usw` | USWED72 | 7.6.11.17272 |

The table records environments that received a reversible live test. It is not
an exact allowlist. Other Network releases and Etherlighting switches are
accepted for state monitoring when the bounded read contract passes. Controls
and colors become writable only when the complete runtime write contract also
passes.

Not supported:

- Per-port color overrides or port configuration.
- Raw API services.
- Changing the Etherlighting activation field.
- UniFi Cloud login.

See [Compatibility](docs/COMPATIBILITY.md) and
[Security model](docs/SECURITY_MODEL.md) for the full policy.

## Troubleshooting

Download diagnostics from **Settings → Devices & services → UniFi
Etherlighting** and attach them to a bug report. Diagnostics are allowlist-based
and omit controller addresses, usernames, passwords, Site and Device IDs,
cookies, session values, CSRF values, payloads and full responses.

Useful status fields:

- `compatibility_profile`
- `network_api_generation_supported`
- `contract_compatible_device_count`
- `runtime_integration_version` (the Python code currently loaded by Home Assistant)
- `runtime_read_contract_reason` and `read_contract_mismatch_fields`
- `controller_status`
- `last_error_code`
- per-capability `read_supported`, `write_supported` and `write_ready`
- `effective_write_readiness` / `effective_write_ready`, which describe whether
  at least one current, unblocked control can safely write

`write_capability` is retained in diagnostics as the integration-wide release
gate. It is not a per-switch write permission; use the effective readiness
fields (and the matching diagnostic sensor) for the current controller.

After changing the selected switches, older controls may appear as
**Unavailable** and **no longer provided**, alongside working controls with
different entity IDs. Starting with 0.5.9, a successful integration setup removes
obsolete brightness, breathing and mode registry entries for that configuration.
Currently selected controls are preserved even if a switch is temporarily
missing. Dynamic color entries are preserved. Update dashboard and automation
references to the current controls; registry cleanup does not rewrite them.

The Repair **Etherlighting write could not be verified** means the independent
read could not prove either the requested state or the unchanged original
state. A one-step RGB normalization does not create this Repair; only an
indeterminate result does.

Please use the repository's
[bug report form](https://github.com/TimMixedIt/unifi-etherlighting/issues/new/choose)
for regressions after a UniFi update.

## Development

```bash
python3 tools/validate_capture_sequence.py captures/brightness
python3 tools/validate_control_capture.py captures/controls/live_validation.json
python3 tools/validate_color_capture.py captures/colors/live_validation.json
python3 tools/validate_update_compatibility.py captures/update_compatibility/live_validation.json
uv run --with-requirements requirements_test.txt pytest -q
uv run --python 3.14 --with-requirements requirements_test_current.txt pytest -q
uv run --with 'ruff>=0.11.0' ruff check .
```

Captures in this repository are pseudonymized projections. Never submit raw HAR
files, credentials, cookies, tokens, controller addresses, Site IDs, Device IDs
or unredacted diagnostics.

See [CONTRIBUTING.md](CONTRIBUTING.md) and [SECURITY.md](SECURITY.md).
