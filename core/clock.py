import asyncio
import time
from typing import Any, Dict, Optional

ALLOWED_SPEEDS = (1.0, 2.0, 4.0, 8.0)


class GameClock:
    """Unified simulation clock supporting pause, playback speed, and skip-to-human-turn."""

    def __init__(self, speed: float = 1.0):
        self.speed: float = speed if speed in ALLOWED_SPEEDS else 1.0
        self.paused: bool = False
        self.skip_to_human_turn: bool = False
        self._unpaused = asyncio.Event()
        self._unpaused.set()
        self._wake = asyncio.Event()

    def pause(self):
        if not self.paused:
            self.paused = True
            self._unpaused.clear()
            self._wake.set()

    def resume(self):
        if self.paused:
            self.paused = False
            self._unpaused.set()
            self._wake.set()

    def set_speed(self, speed: float):
        try:
            val = float(speed)
        except (TypeError, ValueError):
            val = 1.0
        nearest = min(ALLOWED_SPEEDS, key=lambda s: abs(s - val))
        self.speed = nearest
        self._wake.set()

    def set_skip_to_human(self, enabled: bool):
        self.skip_to_human_turn = bool(enabled)
        self._wake.set()

    def reset(self):
        self.speed = 1.0
        self.paused = False
        self.skip_to_human_turn = False
        self._unpaused.set()
        self._wake.set()

    async def wait_until_running(self):
        await self._unpaused.wait()

    async def _sleep_slice(self, duration: float, interrupt_event: Optional[asyncio.Event] = None):
        waiters = [asyncio.create_task(self._wake.wait()), asyncio.create_task(asyncio.sleep(duration))]
        if interrupt_event is not None:
            waiters.append(asyncio.create_task(interrupt_event.wait()))
        try:
            await asyncio.wait(waiters, return_when=asyncio.FIRST_COMPLETED)
        finally:
            for w in waiters:
                if not w.done():
                    w.cancel()
            await asyncio.gather(*waiters, return_exceptions=True)
        self._wake.clear()

    async def sleep(
        self,
        seconds: float,
        interrupt_event: Optional[asyncio.Event] = None,
        scale: bool = True,
        is_human_turn: bool = False,
    ):
        if seconds <= 0:
            await self.wait_until_running()
            return
        if is_human_turn and self.skip_to_human_turn:
            self.skip_to_human_turn = False

        remaining = float(seconds)
        while remaining > 0.001:
            if interrupt_event is not None and interrupt_event.is_set():
                return
            if self.paused:
                await self.wait_until_running()
                continue
            if self.skip_to_human_turn and not is_human_turn:
                remaining = min(remaining, 0.005)
                factor = 1.0
            else:
                factor = self.speed if (scale and not is_human_turn) else 1.0

            effective_left = remaining / max(factor, 0.1)
            step = min(effective_left, 0.05)
            start = time.monotonic()
            await self._sleep_slice(step, interrupt_event=interrupt_event)
            elapsed_wall = max(0.0, time.monotonic() - start)
            if not self.paused:
                remaining -= elapsed_wall * factor

    async def wait_for_event(
        self,
        event: asyncio.Event,
        timeout: float,
        is_human_involved: bool = False,
        interrupt_event: Optional[asyncio.Event] = None,
    ) -> bool:
        """Waits until event/interrupt fires or logical timeout expires. Returns True if event set."""
        if is_human_involved and self.skip_to_human_turn:
            self.skip_to_human_turn = False

        remaining = max(0.0, float(timeout))
        while True:
            if event.is_set():
                if self.paused and (interrupt_event is None or not interrupt_event.is_set()):
                    await self.wait_until_running()
                return True
            if interrupt_event is not None and interrupt_event.is_set():
                return False
            if remaining <= 0.001:
                return event.is_set()
            if self.paused:
                waiters = [asyncio.create_task(self._unpaused.wait()), asyncio.create_task(event.wait())]
                if interrupt_event is not None:
                    waiters.append(asyncio.create_task(interrupt_event.wait()))
                try:
                    await asyncio.wait(waiters, return_when=asyncio.FIRST_COMPLETED)
                finally:
                    for w in waiters:
                        if not w.done():
                            w.cancel()
                    await asyncio.gather(*waiters, return_exceptions=True)
                continue

            factor = 1.0 if is_human_involved else max(self.speed, 0.1)
            effective_left = remaining / factor
            step = min(effective_left, 0.08)
            start = time.monotonic()

            waiters = [
                asyncio.create_task(event.wait()),
                asyncio.create_task(self._wake.wait()),
                asyncio.create_task(asyncio.sleep(step)),
            ]
            if interrupt_event is not None:
                waiters.append(asyncio.create_task(interrupt_event.wait()))
            try:
                await asyncio.wait(waiters, return_when=asyncio.FIRST_COMPLETED)
            finally:
                for w in waiters:
                    if not w.done():
                        w.cancel()
                await asyncio.gather(*waiters, return_exceptions=True)
            self._wake.clear()
            elapsed_wall = max(0.0, time.monotonic() - start)
            if not self.paused:
                remaining -= elapsed_wall * factor

    def to_dict(self, can_control: bool = False, god_view_enabled: bool = False, can_toggle_god_view: bool = False) -> Dict[str, Any]:
        return {
            "speed": self.speed,
            "paused": self.paused,
            "skip_to_human_turn": self.skip_to_human_turn,
            "can_control_clock": can_control,
            "god_view_enabled": god_view_enabled,
            "can_toggle_god_view": can_toggle_god_view,
        }
