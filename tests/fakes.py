"""Test double for the TTLock integration: services mirror into entity states."""

from __future__ import annotations

from collections import Counter

from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.util import dt as dt_util

LOCK = "lock.hytta"
SWITCH = "switch.hytta_auto_lock"
TRIGGER = "sensor.hytta_last_trigger"
OPERATOR = "sensor.hytta_last_operator"
PASSAGE = "binary_sensor.hytta_passage_mode"
WEEKDAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")


class RequestFailed(Exception):
    """Mirrors custom_components.ttlock.api.RequestFailed: a plain Exception, not a HomeAssistantError."""


def _minute_of_day(hhmm: str) -> int:
    hour, minute = hhmm.split(":")[:2]
    return int(hour) * 60 + int(minute)


class FakeTTLock:
    """Behaves like the lock + cloud: commands change state unless told to fail (silently) or raise."""

    def __init__(self, hass: HomeAssistant) -> None:
        self.hass = hass
        self.calls: list[tuple[str, dict]] = []
        self.window: dict | None = None                 # the passage schedule the lock holds, as last written
        self.disarms = 0                                 # configure_autolock(enabled: false) calls; never reset
        self.live_writes = 0                             # enabling passage writes while the held window covers now; never reset (D46)
        self.helper_at_call: list[float | None] = []    # the passage helper's timestamp at each passage write
        self.passage_helper_entity: str | None = None   # set by the policy fixture
        self._failures: Counter[str] = Counter()
        self._raises: Counter[str] = Counter()
        self._raise_errors: dict[str, type[Exception]] = {}
        hass.states.async_set(LOCK, "locked")
        hass.states.async_set(SWITCH, "on", {"seconds": 30})
        hass.states.async_set(TRIGGER, "Unknown")
        hass.states.async_set(OPERATOR, "Unknown")
        hass.states.async_set(PASSAGE, "off")
        hass.services.async_register("lock", "lock", self._lock)
        hass.services.async_register("lock", "unlock", self._unlock)
        hass.services.async_register("ttlock", "configure_autolock", self._configure_autolock)
        hass.services.async_register("ttlock", "configure_passage_mode", self._configure_passage_mode)

    # ---- commands the automation sends ----
    def _accept(self, name: str, call: ServiceCall) -> bool:
        self.calls.append((name, dict(call.data)))
        if self._raises[name] > 0:
            self._raises[name] -= 1
            raise self._raise_errors.get(name, RequestFailed)(
                "API returned: {'errcode': -3002, 'errmsg': 'The gateway is offline. Please check and try again.'}")
        if self._failures[name] > 0:
            self._failures[name] -= 1
            return False
        return True

    async def _lock(self, call: ServiceCall) -> None:
        if self._accept("lock.lock", call):
            self.hass.states.async_set(LOCK, "locked")

    async def _unlock(self, call: ServiceCall) -> None:
        if self._accept("lock.unlock", call):
            self.hass.states.async_set(LOCK, "unlocked")

    async def _configure_autolock(self, call: ServiceCall) -> None:
        if not call.data.get("enabled"):
            self.disarms += 1
        if self._accept("ttlock.configure_autolock", call):
            if call.data.get("enabled"):
                self.hass.states.async_set(SWITCH, "on", {"seconds": int(call.data.get("seconds", 10))})
            else:
                self.hass.states.async_set(SWITCH, "off", {"seconds": 0})

    async def _configure_passage_mode(self, call: ServiceCall) -> None:
        if self.passage_helper_entity:
            state = self.hass.states.get(self.passage_helper_entity)
            self.helper_at_call.append(float(state.attributes["timestamp"]) if state and "timestamp" in state.attributes else None)
        if call.data.get("enabled") and self._window_active():
            self.live_writes += 1
        if not self._accept("ttlock.configure_passage_mode", call):
            return
        if call.data.get("enabled"):
            self.window = {k: call.data.get(k) for k in ("start_time", "end_time", "days", "auto_unlock", "all_day")}
        else:
            self.window = None
        self.refresh_passage()

    def fail(self, service: str, times: int = 1) -> None:
        """Make the next `times` calls of `service` record but not change state (the cloud accepted, the lock did nothing)."""
        self._failures[service] += times

    def raise_on(self, service: str, times: int = 1, error: type[Exception] = RequestFailed) -> None:
        """Make the next `times` calls of `service` raise `error` (default: the integration's RequestFailed; a
        HomeAssistantError stands for an unavailable entity or a ServiceValidationError, spec D94)."""
        self._raises[service] += times
        self._raise_errors[service] = error

    def stop_raising(self) -> None:
        """The gateway is back: calls queued by raise_on no longer raise."""
        self._raises.clear()

    # ---- what the physical lock / cloud reports ----
    def refresh_passage(self) -> None:
        """Recompute the passage sensor from the held schedule and the clock, as the integration does on every
        coordinator update (webhook, poll, service call) and never on a timer."""
        self.hass.states.async_set(PASSAGE, "on" if self._window_active() else "off")

    def _window_active(self) -> bool:
        if not self.window:
            return False
        now = dt_util.now()
        if WEEKDAYS[now.isoweekday() - 1] not in (self.window.get("days") or []):
            return False
        if self.window.get("all_day"):
            return True
        return _minute_of_day(self.window["start_time"]) <= now.hour * 60 + now.minute < _minute_of_day(self.window["end_time"])

    def event(self, description: str, operator: str | None = None) -> None:
        """A webhook record: a coordinator update recomputes the passage sensor, then the last-operator and
        last-trigger sensors update. A sensor a test made unavailable stays so."""
        if self.hass.states.get(PASSAGE).state != "unavailable":
            self.refresh_passage()
        if operator is not None:
            self.hass.states.async_set(OPERATOR, operator)
        self.hass.states.async_set(TRIGGER, description)

    def unlocked_by(self, description: str = "unlock by fingerprint", operator: str = "Joachim") -> None:
        """Someone unlocked at the door: lock entity first, then the record (as the integration does)."""
        self.hass.states.async_set(LOCK, "unlocked")
        self.event(description, operator)

    def auto_locked(self) -> None:
        self.hass.states.async_set(LOCK, "locked")
        self.event("Auto Lock")

    def set_lock_state(self, state: str) -> None:
        self.hass.states.async_set(LOCK, state)

    def set_switch(self, on: bool, seconds: int = 30) -> None:
        self.hass.states.async_set(SWITCH, "on" if on else "off", {"seconds": seconds if on else 0})

    def lose_window(self) -> None:
        """The lock no longer holds a schedule (lost, or never stored): drop it and recompute the sensor."""
        self.window = None
        self.refresh_passage()

    def set_passage(self, on: bool) -> None:
        """Force the sensor (a stale or foreign window) until the next event() or refresh_passage() recomputes it."""
        self.hass.states.async_set(PASSAGE, "on" if on else "off")

    # ---- assertions ----
    def calls_of(self, name: str) -> list[dict]:
        return [data for n, data in self.calls if n == name]

    def reset_calls(self) -> None:
        self.calls.clear()
