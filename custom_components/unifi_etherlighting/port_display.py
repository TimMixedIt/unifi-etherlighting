"""Bounded, read-only port data for the Etherlighting dashboard."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from .compatibility import ETHER_LIGHTING_DEFAULT_LED_MODE

if TYPE_CHECKING:
    from .coordinator import DiagnosticColor

SPEED_LABELS = {
    10: "10M",
    100: "FE",
    1000: "GbE",
    2500: "2.5GbE",
    5000: "5GbE",
    10000: "10GbE",
}


@dataclass(frozen=True, slots=True)
class DisplayPort:
    """Link state and color lookup keys for one numbered port."""

    number: int
    up: bool
    speed: int | None
    network_key: str | None


def display_ports(device: dict) -> tuple[DisplayPort, ...]:
    """Keep only numbered ports with a reported link state."""
    table = device.get("port_table")
    device_state = device.get("state")
    if not isinstance(table, list) or (type(device_state) is int and device_state != 1):
        return ()

    ports: dict[int, DisplayPort] = {}
    seen: set[int] = set()
    duplicates: set[int] = set()
    for item in table:
        if not isinstance(item, dict):
            continue
        number, up = item.get("port_idx"), item.get("up")
        if type(number) is not int or not 1 <= number <= 128:
            continue
        if number in seen:
            duplicates.add(number)
        seen.add(number)
        if not isinstance(up, bool):
            continue
        speed = item.get("speed")
        network = item.get("native_networkconf_id")
        ports[number] = DisplayPort(
            number=number,
            up=up,
            speed=speed if up and type(speed) is int and 0 < speed <= 800000 else None,
            network_key=(
                network
                if up and isinstance(network, str) and 0 < len(network) <= 128
                else None
            ),
        )
    return tuple(ports[number] for number in sorted(ports.keys() - duplicates))


def etherlighting_enabled(device: dict) -> bool:
    """Follow the validated default when UniFi omits the LED mode."""
    settings = device.get("ether_lighting")
    return (
        isinstance(settings, dict)
        and settings.get("led_mode", ETHER_LIGHTING_DEFAULT_LED_MODE)
        == ETHER_LIGHTING_DEFAULT_LED_MODE
    )


def display_port_attributes(
    ports: tuple[DisplayPort, ...],
    mode: str | None,
    colors: tuple[DiagnosticColor, ...],
) -> list[dict[str, object]]:
    """Resolve display labels and colors without exposing network identifiers."""
    colors_by_key = {color.key: color for color in colors if color.category == mode}
    attributes = []
    for port in ports:
        key = port.network_key if mode == "network" else SPEED_LABELS.get(port.speed)
        color = colors_by_key.get(key)
        attributes.append(
            {
                "number": port.number,
                "up": port.up,
                "speed": port.speed,
                "network": color.name if color and mode == "network" else None,
                "color": color.raw_color_hex if color else None,
            }
        )
    return attributes
