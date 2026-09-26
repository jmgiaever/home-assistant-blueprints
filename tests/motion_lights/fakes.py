"""Fake lights for the motion-lights suite: services mirror into entity states like real lights."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.exceptions import HomeAssistantError

# kind -> (supported_color_modes, the colour mode reported while on)
KINDS: dict[str, tuple[list[str], str]] = {
    "dimmable": (["brightness"], "brightness"),
    "colour": (["color_temp", "hs"], "color_temp"),
    "onoff": (["onoff"], "onoff"),
}


class FakeLights:
    """Registers light.turn_on / light.turn_off, records every call and applies it to the entity state.

    Like Home Assistant, a call for several lights changes every light that answers and raises afterwards
    if one of them failed. Like a Z-Wave or Zigbee dimmer, a plain turn_on (no brightness) resumes the level
    the light had when it was last on.
    """

    def __init__(self, hass: HomeAssistant) -> None:
        self.hass = hass
        self.kinds: dict[str, str] = {}
        self.last_level: dict[str, int] = {}
        self.calls: list[tuple[str, str, dict]] = []
        self.failing: set[str] = set()
        self.after_call: Callable[[str, str, dict], None] | None = None
        hass.services.async_register("light", "turn_on", self._turn_on)
        hass.services.async_register("light", "turn_off", self._turn_off)

    # ---- the room ----
    def add(self, entity_id: str, kind: str = "dimmable", on: bool = False, brightness: int = 255) -> None:
        self.kinds[entity_id] = kind
        self.set(entity_id, on, brightness)

    def set(self, entity_id: str, on: bool, brightness: int = 255, color_temp_kelvin: int = 2700) -> None:
        """Change a light without a service call: a wall switch, a remote, another app."""
        kind = self.kinds[entity_id]
        modes, mode = KINDS[kind]
        attrs: dict[str, Any] = {"supported_color_modes": modes, "color_mode": mode if on else None}
        if kind != "onoff":
            attrs["brightness"] = brightness if on else None  # real HA lights report None while off
            if on:
                self.last_level[entity_id] = brightness
        if kind == "colour":
            attrs["color_temp_kelvin"] = color_temp_kelvin if on else None
        self.hass.states.async_set(entity_id, "on" if on else "off", attrs)

    def set_unavailable(self, entity_id: str) -> None:
        self.hass.states.async_set(entity_id, "unavailable", {})

    # ---- assertions ----
    def is_on(self, entity_id: str) -> bool:
        return self.hass.states.get(entity_id).state == "on"

    def brightness(self, entity_id: str) -> int | None:
        return self.hass.states.get(entity_id).attributes.get("brightness")

    def calls_of(self, service: str) -> list[tuple[str, dict]]:
        return [(entity_id, data) for name, entity_id, data in self.calls if name == service]

    # ---- services ----
    @staticmethod
    def _entity_ids(call: ServiceCall) -> list[str]:
        ids = call.data.get("entity_id", [])
        return [ids] if isinstance(ids, str) else list(ids)

    def _after(self, service: str, entity_id: str, data: dict) -> None:
        if self.after_call is not None:
            self.after_call(service, entity_id, data)

    async def _turn_on(self, call: ServiceCall) -> None:
        failed = []
        for entity_id in self._entity_ids(call):
            data = {key: value for key, value in call.data.items() if key != "entity_id"}
            self.calls.append(("turn_on", entity_id, data))
            if entity_id in self.failing:
                failed.append(entity_id)
                continue
            old = self.hass.states.get(entity_id).attributes
            if "brightness_pct" in data:
                brightness = round(255 * float(data["brightness_pct"]) / 100)
            else:
                brightness = data.get("brightness", old.get("brightness") or self.last_level.get(entity_id, 255))
            kelvin = data.get("color_temp_kelvin", old.get("color_temp_kelvin") or 2700)
            self.set(entity_id, True, int(brightness), int(kelvin))
            self._after("turn_on", entity_id, data)
        if failed:
            raise HomeAssistantError(f"{', '.join(failed)} did not respond")

    async def _turn_off(self, call: ServiceCall) -> None:
        failed = []
        for entity_id in self._entity_ids(call):
            self.calls.append(("turn_off", entity_id, {}))
            if entity_id in self.failing:
                failed.append(entity_id)
                continue
            self.set(entity_id, False)
            self._after("turn_off", entity_id, {})
        if failed:
            raise HomeAssistantError(f"{', '.join(failed)} did not respond")
