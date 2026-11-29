# Compatibility

## Runtime profile

The production gate is `unifi_os_network_v10`.

| Check | Requirement |
|---|---|
| Controller | UniFi OS |
| Network version | 10.5.62 or newer (no upper bound) |
| Device identity | `type=usw`, non-empty Device ID, model and firmware |
| Etherlighting reads | valid `brightness`, `behavior`, and `mode` |
| Device write source | valid read schema, a supported explicit or omitted `led_mode`, required companion fields and a recognized static/DHCP network shape |
| Colors | complete validated settings schema plus compatible witness Device |

The Network version is parsed, not compared as an opaque string. Patch, minor and major updates are accepted only after the live response and
Device contract pass. Model and firmware values are reported for diagnostics,
but are not used as brittle equality gates.

### Omitted Etherlighting LED mode

In the UniFi Network 11.1.58 frontend (asset build `11.1.58.0`), the
Etherlighting form initializer (`411430`, search for `mapPropsToValues`)
falls back to `QV.ETHERLIGHTING` when the input lacks `led_mode`.
Module `669849` (export `E`, search for `etherlightingDeviceData`) includes
the form's `led_mode` in the serialized Device block.
[Form and serializer bundle][unifi-etherlighting-form]

The constant is defined as `etherlighting` in module `897465`.
[Enum bundle][unifi-etherlighting-enum] The switch settings submit handler
in module `15185` passes the serialized block as `ether_lighting` to the
Device update. [Submit-handler bundle][unifi-etherlighting-submit]

The integration applies this default only when the field is absent. An
explicit `led_mode` other than `etherlighting` still blocks writes. The
first write can persist the default on the controller. The omitted-field
case is covered by synthetic tests and source inspection. A controller
request/response capture starting with the field absent is pending.

[unifi-etherlighting-form]: https://net-fe-static-assets.network-controller.svc.ui.com/release/11.1.58.0/unifi/react/js/16971.daf0be760aa5c1e22138.js
[unifi-etherlighting-enum]: https://net-fe-static-assets.network-controller.svc.ui.com/release/11.1.58.0/unifi/react/js/swai.3adae5f3837f0f49f228.js
[unifi-etherlighting-submit]: https://net-fe-static-assets.network-controller.svc.ui.com/release/11.1.58.0/unifi/react/js/15185.3fdc3d5843f82b57618b.js

### Device companion fields

Complete network and LCD companion groups follow the established
presence-based contract: every original field must be present, and the values
are copied unchanged into the write. Their types are not validated, because
0.5.10 briefly added such checks without adequate hardware evidence and made
previously writable devices read-only (reverted in 0.5.11). Because companion
values are not type-checked, a malformed value on the controller would be
written back as reported.

A network group that omits companion fields is accepted only as sparse DHCP:
`type=dhcp` and a boolean `bonding_enabled` are required, and IP/DNS companion
fields are projected only when present and never filled with invented defaults.
A sparse static group is rejected.

The LCD group is optional only when every LCD field, including
`lcm_night_mode_enabled`, is absent. Partial LCD groups fail closed.
On an existing complete LCD group, the previously captured default for an absent
`lcm_night_mode_enabled` remains unchanged, and a present
`lcm_night_mode_enabled` must be a boolean. Etherlighting value checks still
apply. Post-write reads must preserve the network configuration and all present
projected companion fields.

These shapes are based on the field-presence reports in issues #22 and #40 and
are tested with synthetic devices. They have not yet received reversible live
validation on those reporters' switches.

## Live-validated environments

| Network App | Device type | Model | Firmware | Result |
|---:|---|---|---|---|
| 10.5.62 | `usw` | USWED72 | 7.4.1.16850 | reversible controls and colors |
| 10.5.66 | `usw` | USWED72 | 7.4.1.16850 | reversible post-update validation |
| 11.1.58 | `usw` | USWED72 | 7.6.11.17272 | reversible controls and VLAN color on `0.5.13-beta.1`, with `led_mode` already present |

## Reading the setup error

If setup stops with "No switch exposes the supported Etherlighting read
contract", the message lists, per switch model, every failed read check, for
example `USPXG10: ether_lighting.mode`. The entries are fixed field names from
this integration, never controller values, so the line can be pasted into a
GitHub issue as is. `ether_lighting` alone means the switch reports no
Etherlighting configuration. A switch that passes this read contract but lacks
the complete write source is offered as **read-only** instead: its current
state is visible, while every Etherlighting and color write stays disabled.

## Fail-closed behavior

- A malformed version or Network version below 10.5.62 is unsupported.
- A newer Network major is accepted when the bounded read schema still
  matches. Any incomplete full Device write source makes the affected switch
  read-only and disables color writes.
- A missing/changed read field disables that capability.
- A missing full-write field keeps the readable value but disables its write.
- A changed color/settings schema disables color entities.
- A failed or ambiguous write is not retried and blocks subsequent writes.

The integration therefore survives compatible routine updates without claiming
that every future UniFi API is automatically safe.
