"""Sound out of the speakers: `pygame.mixer`, placed by where it comes from.

`Audio` holds the sounds (client/sounds.py, as `pygame.mixer.Sound`s) and
plays them: one heard from a place in the world (`at`) is quieter with
distance and panned to the side it's on, from where you stand and face
(`place`); one of your own (`here`) is in the middle. What plays what,
and when, is client/soundscape.py; this module only knows how.

Under the hood: SDL mixes on its own audio thread, in C, a few
milliseconds of sound at a time, so playing costs the game loop almost
nothing (a call to start a sound, one to set its two volumes). The mixer
has a fixed number of channels (CHANNELS), one sound each at once; when
all are busy a new sound is dropped, so nothing quieter than QUIETEST is
started at all. The first channels are kept for the loops (the servers'
hum, the vending machines' chiller), one each, their volumes set each
frame.

No sound device (a server, a VM, a broken driver), or sound turned off
(AudioConfig.enabled): `Audio` does nothing, and says so once in the log.
"""

import logging
import math
import random

import numpy as np
import pygame
from numpy.typing import NDArray

from ok_doomer.client.config import AudioConfig
from ok_doomer.client.sounds import SOUNDS, I16Array, bank

log = logging.getLogger(__name__)

CHANNELS = 32
NEAR = 1.5  # cells: as loud as it gets this close; half as loud twice as far
FADE = 0.25  # of the hearing distance: the last part, where sounds fade to nothing
PAN = 0.8  # how far to one side a sound beside you goes (1: in one ear only)
QUIETEST = 0.02  # a sound this quiet (of full) isn't started


def stereo(
    ear: tuple[float, float, float], x: float, y: float, hearing: float
) -> tuple[float, float]:
    """(left, right) volumes, 0..1, of a sound at (x, y) heard from `ear`
    (x, y, the way you face). Louder near (1 / distance, past NEAR), none
    past `hearing`; panned by the side it's on (equal power: the two
    volumes squared add up the same wherever it is), less so close up, as
    a sound beside your head is in both ears."""
    ex, ey, facing = ear
    dx, dy = x - ex, y - ey
    d = math.hypot(dx, dy)
    if d >= hearing:
        return 0.0, 0.0
    gain = min(1.0, NEAR / d) if d > 0 else 1.0
    gain *= min(1.0, (hearing - d) / (FADE * hearing))
    # Angles turn clockwise with y down: something to your right is at +90.
    side = math.sin(math.atan2(dy, dx) - facing) * min(1.0, d / NEAR) if d > 0 else 0.0
    theta = (1.0 + PAN * side) * math.pi / 4
    return gain * math.cos(theta), gain * math.sin(theta)


class Audio:
    """The mixer, or nothing (no device, or sound off): see the module."""

    def __init__(self, config: AudioConfig, seed: int = 0) -> None:
        self.volume = max(0.0, min(1.0, config.volume))
        self.hearing = config.hearing
        self.ear = (0.0, 0.0, 0.0)
        self.on = False
        self._sounds: dict[str, tuple[pygame.mixer.Sound, ...]] = {}
        self._last: dict[str, int] = {}  # each sound's variant played last
        self._rng = random.Random(seed)
        self._loops: dict[str, pygame.mixer.Channel] = {}  # a reserved channel a loop
        if not config.enabled:
            log.info("sound off (AudioConfig.enabled)")
            return
        try:
            if pygame.mixer.get_init() is None:
                pygame.mixer.init()
            init = pygame.mixer.get_init()
        except pygame.error as e:
            log.warning("no sound: %s", e)
            return
        if init is None:
            log.warning("no sound: the mixer didn't start")
            return
        rate, size, channels = init
        if size not in (-16, 32):  # 16-bit, or 32-bit float: what SDL gives
            log.warning("no sound: the mixer's samples are %d-bit", size)
            return
        pygame.mixer.set_num_channels(CHANNELS)
        loops = sorted(name for name, kind in SOUNDS.items() if kind.loop)
        pygame.mixer.set_reserved(len(loops))
        self._sounds = {
            name: tuple(pygame.sndarray.make_sound(_layout(a, channels, size)) for a in variants)
            for name, variants in bank(rate).items()
        }
        self._loops = {name: pygame.mixer.Channel(i) for i, name in enumerate(loops)}
        self.on = True

    def place(self, x: float, y: float, facing: float) -> None:
        """Where you are and face: sounds `at` a place are heard from here."""
        self.ear = (x, y, facing)

    def at(
        self, name: str, x: float, y: float, loudness: float = 1.0, hearing: float | None = None
    ) -> None:
        """Play a sound from a place in the world."""
        left, right = stereo(self.ear, x, y, hearing or self.hearing)
        self._play(name, left * loudness, right * loudness)

    def here(self, name: str, loudness: float = 1.0) -> None:
        """Play one of your own sounds: in the middle, at its own loudness."""
        side = loudness * math.cos(math.pi / 4)  # as `stereo` has a sound in the middle
        self._play(name, side, side)

    def loop(self, name: str, left: float, right: float) -> None:
        """A looping sound (on its own channel) at these volumes; (0, 0) stops it."""
        channel = self._loops.get(name)
        if channel is None:
            return
        if left <= 0.0 and right <= 0.0:
            if channel.get_busy():
                channel.stop()
            return
        if not channel.get_busy():
            channel.play(self._sounds[name][0], loops=-1)
        channel.set_volume(min(1.0, left * self.volume), min(1.0, right * self.volume))

    def pause(self, paused: bool) -> None:
        """Everything held where it is (the pause menu), or carried on."""
        if self.on:
            if paused:
                pygame.mixer.pause()
            else:
                pygame.mixer.unpause()

    def stop(self) -> None:
        """Silence: the game's over (back to the start screen)."""
        if self.on:
            pygame.mixer.stop()

    def _play(self, name: str, left: float, right: float) -> None:
        variants = self._sounds.get(name)
        if not variants or max(left, right) * self.volume < QUIETEST:
            return
        i = self._rng.randrange(len(variants))
        if len(variants) > 1 and i == self._last.get(name):
            i = (i + 1) % len(variants)  # never the same one twice running
        self._last[name] = i
        channel = variants[i].play()
        if channel is not None:  # None: every channel busy
            channel.set_volume(min(1.0, left * self.volume), min(1.0, right * self.volume))


def _layout(samples: I16Array, channels: int, size: int) -> NDArray[np.generic]:
    """Mono 16-bit samples as the mixer wants them: one column a channel,
    16-bit or (size 32) floats."""
    out: NDArray[np.generic] = samples if size == -16 else (samples / 32767.0).astype(np.float32)
    if channels > 1:
        out = np.repeat(out[:, None], channels, axis=1)
    return np.ascontiguousarray(out)
