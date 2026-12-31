"""The game's sounds, made in code: numpy arrays, no sound files.

Each sound is a function registered by name (`@sound`), making one
variant from a seeded random generator, so the same sounds come out every
run. `bank(rate)` makes them all (every variant) at the mixer's sample
rate, once: the loading screen does it (client/loading.py), so play never
waits for one. The mixer side, and what plays what, is client/audio.py.

How they're made, roughly:

- **Noises** (footsteps, swishes, clicks): white noise, band-limited by
  zeroing the FFT bins outside a band, shaped by an envelope (a quick
  attack, an exponential decay). A footstep on carpet is mostly a dull
  thud under 1 kHz; a swish is noise whose louder band moves from low to
  high as it goes.
- **Rings** (the staple gun's spring): a few sine partials, not in
  harmonic ratios, as struck metal's aren't, each decaying.
- **Voices** (the Drones): additive synthesis. A voice is a buzz (the
  vocal folds: every harmonic of the pitch f0, falling off as 1/k) heard
  through the throat and mouth, which boost bands called formants; their
  positions are the vowel ("oo" F1 ~300 Hz, F2 ~870 Hz; "uh" ~640, ~1190).
  So each harmonic k is a sine at k * f0(t), loud where it's near a
  formant. f0 glides down, wobbles (vibrato) and drifts, and a growl adds
  the subharmonic f0 / 2, as a strained voice does.
- **Loops** (the servers' hum): every partial a whole number of cycles in
  the loop's length, and noise filtered round the FFT's circle, so the end
  runs into the start without a click. UK mains: 50 Hz and its harmonics.
"""

import functools
import math
import zlib
from collections.abc import Callable
from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray

F64Array = NDArray[np.float64]
I16Array = NDArray[np.int16]
Maker = Callable[[int, np.random.Generator, int], F64Array]

PEAK = 0.9  # the loudest sample, of full scale, after normalising
EDGE_SECONDS = 0.004  # faded in and out at the ends: a hard edge clicks


@dataclass(frozen=True, slots=True)
class SoundType:
    name: str
    make: Maker  # (rate, rng, variant) -> samples, -1..1
    variants: int  # made with different seeds; played in turn, so a repeat isn't identical
    loudness: float  # its peak, 0..1: how loud it is beside the others
    loop: bool  # played round and round (its ends meet)


SOUNDS: dict[str, SoundType] = {}


def sound(
    name: str, variants: int = 1, loudness: float = 1.0, loop: bool = False
) -> Callable[[Maker], Maker]:
    """Register a sound maker by name."""

    def register(make: Maker) -> Maker:
        if name in SOUNDS:
            raise ValueError(f"sound already registered: {name}")
        SOUNDS[name] = SoundType(name, make, variants, loudness, loop)
        return make

    return register


@functools.cache
def bank(rate: int) -> dict[str, tuple[I16Array, ...]]:
    """Every sound, every variant, at `rate` samples a second: 16-bit mono."""
    return {
        name: tuple(make(kind, rate, i) for i in range(kind.variants))
        for name, kind in SOUNDS.items()
    }


def make(kind: SoundType, rate: int, variant: int) -> I16Array:
    """One variant of a sound, normalised to its loudness, as 16-bit."""
    rng = np.random.default_rng(zlib.crc32(kind.name.encode()) + variant)
    x = kind.make(rate, rng, variant)
    if not kind.loop:
        x = _edges(x, rate)
    peak = float(np.max(np.abs(x))) or 1.0
    return np.asarray(np.round(x / peak * kind.loudness * PEAK * 32767), dtype=np.int16)


# -- building blocks ------------------------------------------------------


def _time(rate: int, seconds: float) -> F64Array:
    return np.arange(round(rate * seconds), dtype=np.float64) / rate


def _band(x: F64Array, rate: int, low: float, high: float, circular: bool = False) -> F64Array:
    """`x` with only frequencies between low and high (Hz) left. Done in
    the FFT, which wraps round: a one-shot is padded so its tail doesn't
    land on its start; a loop is meant to wrap."""
    n = len(x)
    padded = x if circular else np.concatenate([x, np.zeros(n)])
    spectrum = np.fft.rfft(padded)
    freqs = np.fft.rfftfreq(len(padded), 1.0 / rate)
    spectrum[(freqs < low) | (freqs > high)] = 0.0
    return np.fft.irfft(spectrum, len(padded))[:n]


def _decay(t: F64Array, attack: float, tau: float, start: float = 0.0) -> F64Array:
    """0 before `start`, rising over `attack` seconds, then falling by e
    each `tau` seconds."""
    s = t - start
    rise = np.clip(s / attack, 0.0, 1.0) if attack > 0 else (s >= 0).astype(np.float64)
    return np.asarray(rise * np.exp(-np.maximum(s - attack, 0.0) / tau))


def _swell(t: F64Array, peak_at: float) -> F64Array:
    """Up and down once over t's length, loudest `peak_at` (0..1) through."""
    u = t / t[-1]
    a = np.where(u < peak_at, u / peak_at, (1.0 - u) / (1.0 - peak_at))
    return np.asarray(np.sin(0.5 * np.pi * np.clip(a, 0.0, 1.0)) ** 2)


def _edges(x: F64Array, rate: int) -> F64Array:
    n = min(len(x) // 2, max(1, round(rate * EDGE_SECONDS)))
    ramp = np.linspace(0.0, 1.0, n)
    x = x.copy()
    x[:n] *= ramp
    x[-n:] *= ramp[::-1]
    return x


def _noise(rng: np.random.Generator, n: int) -> F64Array:
    return rng.standard_normal(n)


# -- footsteps ------------------------------------------------------------


# Four footfalls, each its own: (heel to ball, seconds; the knock's pitch,
# Hz; the thud's top, Hz: its brightness; the ball's loudness; scuff).
# Deep and soft (the user, 13 Dec 2026): low knocks, dull tops, a slow
# onset (no click at the heel), little scuff.
FOOTFALLS = (
    (0.075, 42.0, 280.0, 0.6, 0.0),  # a slow, heavy heel
    (0.045, 62.0, 620.0, 0.45, 0.06),  # quicker, the pile brushed
    (0.060, 50.0, 420.0, 0.7, 0.03),  # flat-footed
    (0.085, 68.0, 600.0, 0.4, 0.06),  # a long roll onto the toes
)


def _footfall(
    rate: int, rng: np.random.Generator, seconds: float, weight: float, shoe: int
) -> F64Array:
    """A shoe on carpet tiles (a short, dense pile glued to a screed: dull,
    little ring): the heel's thud, then the ball of the foot rolling down
    a moment later, softer, and maybe the pile brushed as it goes. `shoe`:
    which of FOOTFALLS, give or take a little. `weight`: heavier is lower,
    longer and the two hits closer together (both feet at once, landing)."""
    t = _time(rate, seconds)
    gap, pitch, top, ball_loudness, scuffing = FOOTFALLS[shoe % len(FOOTFALLS)]
    gap *= rng.uniform(0.9, 1.1) / weight
    pitch *= rng.uniform(0.9, 1.1) / weight
    top *= rng.uniform(0.9, 1.1) / weight
    heel = _band(_noise(rng, len(t)), rate, 30, top) * _decay(t, 0.006, 0.022 * weight)
    heel = heel / np.max(np.abs(heel))
    ball = _band(_noise(rng, len(t)), rate, 40, top * 1.3) * _decay(t, 0.008, 0.016 * weight, gap)
    ball = ball / np.max(np.abs(ball))
    knock = np.sin(2 * np.pi * pitch * t) * _decay(t, 0.005, 0.03 * weight)
    scuff = _band(_noise(rng, len(t)), rate, 2000, 6000)
    scuff *= _decay(t, 0.008, 0.02, gap + rng.uniform(0.0, 0.03))
    return np.asarray(
        heel + ball_loudness * ball + 0.5 * knock + scuffing * scuff / np.max(np.abs(scuff))
    )


@sound("step_carpet", variants=4, loudness=0.38)
def _step_carpet(rate: int, rng: np.random.Generator, variant: int) -> F64Array:
    return _footfall(rate, rng, 0.16, 1.0, variant)


@sound("land_carpet", variants=2, loudness=0.6)
def _land_carpet(rate: int, rng: np.random.Generator, variant: int) -> F64Array:
    """Coming down off a jump: both feet, heavier."""
    return _footfall(rate, rng, 0.22, 1.6, variant)


# -- weapons --------------------------------------------------------------


# Shots in a burst differ by design (the user, 15 Dec 2026: "real
# difference where needed"): (the body's thump, Hz; the spring's ring,
# times its partials; the hammer back, seconds after; how loud it comes
# back; how long the ring lasts, seconds).
STAPLES = (
    (105.0, 0.85, 0.040, 0.25, 0.045),
    (125.0, 1.00, 0.052, 0.40, 0.030),
    (148.0, 1.17, 0.066, 0.55, 0.022),
)


@sound("fire_staple_gun", variants=len(STAPLES), loudness=0.8)
def _staple_gun(rate: int, rng: np.random.Generator, variant: int) -> F64Array:
    """A heavy stapler fired: the click of the trigger, the spring's ring
    and the thump of the body, then the hammer coming back. Each of
    STAPLES its own: the ring ~2.5 semitones apart, the thump and the
    hammer's timing too, so a burst doesn't repeat."""
    thump, ring_at, back_at, back_loud, ring_tau = STAPLES[variant % len(STAPLES)]
    t = _time(rate, 0.16)
    click = _band(_noise(rng, len(t)), rate, 2000, 9000) * _decay(t, 0.0005, 0.003)
    body = np.sin(2 * np.pi * thump * t) * _decay(t, 0.001, 0.02)
    ring = sum(
        a * np.sin(2 * np.pi * f * ring_at * t)
        for f, a in ((1830.0, 0.5), (2710.0, 0.35), (4130.0, 0.2))
    ) * _decay(t, 0.0005, ring_tau)
    back = _band(_noise(rng, len(t)), rate, 1500, 6000) * _decay(t, 0.0005, 0.004, back_at)
    return np.asarray(
        click / np.max(np.abs(click))
        + 0.7 * body
        + 0.3 * ring
        + back_loud * back / np.max(np.abs(back))
    )


# The nail gun's shots, ten a second: short, so they don't run together,
# and near enough alike to be one machine: (its thump, Hz; its hiss's top).
NAILS = ((92.0, 7000.0), (97.0, 6200.0), (88.0, 7800.0), (101.0, 6600.0))


@sound("fire_nail_gun", variants=len(NAILS), loudness=0.6)
def _nail_gun(rate: int, rng: np.random.Generator, variant: int) -> F64Array:
    """A nail gun: the driver's hard PAK, then a spit of compressed air."""
    thump, top = NAILS[variant]
    t = _time(rate, 0.095)
    crack = _unit(_band(_noise(rng, len(t)), rate, 700, 5000) * _decay(t, 0.0004, 0.006))
    body = np.sin(2 * np.pi * thump * t * (1.0 - 2.0 * t)) * _decay(t, 0.001, 0.018)
    air = _unit(_band(_noise(rng, len(t)), rate, 2500, top) * _decay(t, 0.004, 0.02, 0.012))
    return np.asarray(crack + 0.8 * body + 0.3 * air)


@sound("fire_disk_drive", variants=2, loudness=0.8)
def _disk_drive(rate: int, rng: np.random.Generator, variant: int) -> F64Array:
    """The drive throwing a disk: the eject's heavy clunk, a whoosh as it
    goes, then the head seeking for the next: a drive's grunting steps."""
    t = _time(rate, 0.55)
    clunk = np.sin(2 * np.pi * (78.0 + 26 * variant) * t * (1.0 - 0.6 * t)) * _decay(
        t, 0.001, 0.05 - 0.02 * variant
    )
    snap = _unit(_band(_noise(rng, len(t)), rate, 900, 6000) * _decay(t, 0.0005, 0.007))
    whoosh = _unit(
        _band(_noise(rng, len(t)), rate, 300 + 400 * variant, 1800 + 1400 * variant)
        * _decay(t, 0.03, 0.07)
    )
    seek = np.zeros(len(t))
    for k in range(5):  # the stepper motor: a buzz each step
        start = 0.24 - 0.05 * variant + k * 0.05 + (0.03 if variant and k > 2 else 0.0)
        seek += np.sign(np.sin(2 * np.pi * (165.0 + 22 * (k % 2)) * t)) * _decay(
            t, 0.002, 0.012, start
        )
    return np.asarray(clunk + 0.7 * snap + 0.45 * whoosh + 0.16 * _band(seek, rate, 120, 2500))


@sound("blast", variants=2, loudness=1.0)
def _blast(rate: int, rng: np.random.Generator, variant: int) -> F64Array:
    """A floppy's data spilling out: a thump, a burst of bits as a modem
    or a tape loading sends them (two tones, switched at random), thinning
    into a falling warble as whoever it reached crashes."""
    t = _time(rate, 0.9)
    thump = np.sin(2 * np.pi * (70.0 - 8 * variant) * t * (1.0 - 0.4 * t)) * _decay(t, 0.002, 0.09)
    crack = _unit(_band(_noise(rng, len(t)), rate, 300, 5000) * _decay(t, 0.0008, 0.025))
    bits = rng.integers(0, 2, int(0.9 * 300) + 1)[(t * 300).astype(int)]  # 300 baud
    data = _tone(t, np.where(bits > 0, 2200.0, 1200.0) * (1.0 - 0.08 * variant), rate)
    fall = _tone(
        t, 900.0 * np.exp(-3.2 * t) * (1.0 + 0.12 * np.sign(np.sin(2 * np.pi * 17 * t))), rate
    )
    return np.asarray(
        thump + 0.6 * crack + 0.4 * data * _decay(t, 0.004, 0.13) + 0.3 * fall * _swell(t, 0.3)
    )


def _swish(
    rate: int,
    rng: np.random.Generator,
    seconds: float,
    low: float,
    high: float,
    peak: float = 0.35,
) -> F64Array:
    """Something swung through the air: noise in a low band, then a higher
    one, crossfaded, so it seems to rise as it goes past. `peak`: how far
    through the low band's loudest (the high one's a fifth later)."""
    t = _time(rate, seconds)
    n = _noise(rng, len(t))
    middle = math.sqrt(low * high)
    under = _band(n, rate, low, middle) * _swell(t, peak)
    over = _band(n, rate, middle, high) * _swell(t, min(0.9, peak + 0.2))
    return np.asarray(under + 0.8 * over)


# Swings in a row differ by design: (seconds, low Hz, high Hz, peak): a
# slow heavy one, a middling one, a quick light one.
MOP_SWINGS = ((0.33, 150.0, 1700.0, 0.45), (0.28, 190.0, 2300.0, 0.35), (0.23, 250.0, 3000.0, 0.28))
PUNCHES = ((0.18, 320.0, 2800.0, 0.4), (0.15, 420.0, 3600.0, 0.32), (0.12, 550.0, 4600.0, 0.25))


@sound("fire_mop", variants=len(MOP_SWINGS), loudness=0.6)
def _mop(rate: int, rng: np.random.Generator, variant: int) -> F64Array:
    return _swish(rate, rng, *MOP_SWINGS[variant % len(MOP_SWINGS)])


# The keyboard brought down: (seconds, low Hz, high Hz, peak), lower than
# the mop's, the swish peaking as it comes down (~0.09 s), before it
# lands (KEYBOARD_STRIKE).
KEYBOARD_SWINGS = ((0.2, 120.0, 1500.0, 0.45), (0.18, 150.0, 1900.0, 0.4))


@sound("fire_keyboard", variants=len(KEYBOARD_SWINGS), loudness=0.6)
def _keyboard(rate: int, rng: np.random.Generator, variant: int) -> F64Array:
    """A heavy keyboard swung down: a low swish, and its loose keys
    rattling in the case as it goes."""
    seconds = KEYBOARD_SWINGS[variant][0]
    swish = _unit(_swish(rate, rng, *KEYBOARD_SWINGS[variant]))
    keys = _rattle(rate, rng, _time(rate, seconds), 0.02, seconds * 0.8, 60)
    return np.asarray(swish + 0.25 * _unit(keys))


# Right-click (23 Dec 2026). The mop's shove: a short heavy push of air,
# then (if it lands: `shove_hit`) the mop head's thud into a chest and a
# grunt of breath knocked out.
@sound("shove", loudness=0.5)
def _shove(rate: int, rng: np.random.Generator, variant: int) -> F64Array:
    return _swish(rate, rng, 0.2, 120.0, 1200.0, 0.3)


@sound("shove_hit", variants=2, loudness=0.75)
def _shove_hit(rate: int, rng: np.random.Generator, variant: int) -> F64Array:
    t = _time(rate, 0.3)
    thud = _body(rate, rng, t, 300 if variant == 0 else 380, 0.06)
    slap = _unit(_band(_noise(rng, len(t)), rate, 200, 1800) * _decay(t, 0.001, 0.02))
    breath = _unit(_band(_noise(rng, len(t)), rate, 500, 2200) * _decay(t, 0.02, 0.07, 0.04))
    return np.asarray(_unit(thud) + 0.5 * slap + 0.35 * breath)


# The keyboard's block: a blow taken on the case, a hard hollow knock and
# its keys jumping in it (no keycaps fly: it's held, not swung).
@sound("block", variants=2, loudness=0.7)
def _block(rate: int, rng: np.random.Generator, variant: int) -> F64Array:
    t = _time(rate, 0.25)
    pitch = (340.0 if variant == 0 else 400.0) * (1 - 0.25 * (1 - np.exp(-t / 0.03)))
    phase = 2 * np.pi * np.cumsum(pitch) / rate
    knock = (np.sin(phase) + 0.4 * np.sin(2.3 * phase)) * _decay(t, 0.0005, 0.04)
    crack = _unit(_band(_noise(rng, len(t)), rate, 1200, 7000) * _decay(t, 0.0003, 0.005))
    keys = _rattle(rate, rng, t, 0.01, 0.12, 120)
    return np.asarray(_unit(knock) + 0.4 * crack + 0.3 * _unit(keys))


@sound("fire_fists", variants=len(PUNCHES), loudness=0.45)
def _fists(rate: int, rng: np.random.Generator, variant: int) -> F64Array:
    return _swish(rate, rng, *PUNCHES[variant % len(PUNCHES)])


# -- using things ---------------------------------------------------------


# Presses differ by design: (the knock, Hz; let go, seconds after; the
# click's lowest, Hz).
PRESSES = ((175.0, 0.055, 800.0), (215.0, 0.07, 1100.0), (260.0, 0.085, 1500.0))


@sound("use", variants=len(PRESSES), loudness=0.45)
def _use(rate: int, rng: np.random.Generator, variant: int) -> F64Array:
    """E, whatever it's used on: a chunky switch, pressed and let go."""
    knock_hz, let_go_at, low = PRESSES[variant % len(PRESSES)]
    t = _time(rate, 0.13)
    press = _band(_noise(rng, len(t)), rate, low, 5000) * _decay(t, 0.0005, 0.004)
    knock = np.sin(2 * np.pi * knock_hz * t) * _decay(t, 0.001, 0.015)
    let_go = _band(_noise(rng, len(t)), rate, low * 1.4, 6000) * _decay(t, 0.0005, 0.003, let_go_at)
    return np.asarray(
        press / np.max(np.abs(press)) + 0.5 * knock + 0.5 * let_go / np.max(np.abs(let_go))
    )


# -- the Drones' voices ---------------------------------------------------

# Vowels as their first three formants: (centre Hz, width Hz, strength).
Vowel = tuple[tuple[float, float, float], ...]
OO: Vowel = ((300, 80, 1.0), (870, 100, 0.5), (2240, 150, 0.15))
OH: Vowel = ((450, 90, 1.0), (800, 100, 0.6), (2830, 150, 0.12))
UH: Vowel = ((640, 100, 1.0), (1190, 120, 0.5), (2390, 150, 0.12))
AH: Vowel = ((730, 110, 1.0), (1090, 120, 0.55), (2440, 150, 0.12))
MM: Vowel = ((250, 80, 1.0), (1000, 150, 0.1), (2300, 200, 0.04))  # lips shut: a hum
AE: Vowel = ((660, 110, 1.0), (1720, 140, 0.7), (2410, 160, 0.25))  # lips back: teeth bared
EH: Vowel = ((530, 100, 1.0), (1840, 140, 0.6), (2480, 160, 0.2))
BRIGHTEST = 4000.0  # Hz: no harmonic above this (a voice's energy is low)
COARSE = 32  # samples: how often a harmonic's loudness is worked out (< 1 ms)


def _voice(
    rate: int,
    rng: np.random.Generator,
    seconds: float,
    pitch: tuple[float, float],
    vowels: tuple[Vowel, Vowel],
    growl: float,
    peak_at: float,
    rise: float = 0.0,
    breathy: float = 0.06,
    tilt: float = 1.0,
    waver: float = 0.015,
    harsh: float = 0.0,
    snarl: float = 0.0,
) -> F64Array:
    """A voice gliding from pitch[0] to pitch[1] (Hz) and from one vowel to
    the other, swelling to its loudest `peak_at` through; `growl` (0..1)
    adds the subharmonic and a rasp. `rise`: the pitch lifts by this
    fraction early on and sinks back (a sigh's shape). `breathy`: breath
    noise; `tilt`: how fast the harmonics fall away (1: 1/k; more is a
    softer, darker voice, as soft phonation is); `waver`: the vibrato's
    depth, deepening as it goes (a voice near breaking); `harsh` (0..1):
    random wobble from one cycle to the next, in pitch and in loudness
    (jitter and shimmer: what makes a voice rough, strained, raging);
    `snarl` (0..1): a growl's three marks. Period doubling: every other
    pulse of the voice weaker (its loudness swung at half its pitch,
    locked to it), the broken rattle of a real growl. Roughness: its
    loudness fluttering irregularly 25-70 times a second, the band the
    ear hears as rough. A rasp: air through the teeth, fluttering with
    it."""
    t = _time(rate, seconds)
    u = t / seconds
    drift = np.cumsum(_noise(rng, len(t))) / math.sqrt(rate)  # a slow random walk
    drift = _band(drift - drift.mean(), rate, 0.5, 6.0)
    drift *= 0.03 / (float(np.max(np.abs(drift))) or 1.0)
    vibrato = waver * (0.5 + u) * np.sin(2 * np.pi * rng.uniform(4.0, 6.0) * t)
    lift = 1.0 + rise * np.sin(np.pi * np.clip(u / 0.7, 0.0, 1.0))
    f0 = pitch[0] * (pitch[1] / pitch[0]) ** u * lift * (1.0 + vibrato + drift)
    shimmer = np.ones(len(t))
    if harsh:
        jitter = _band(_noise(rng, len(t)), rate, 20, 150)
        f0 = f0 * (1.0 + harsh * 0.06 * jitter / np.max(np.abs(jitter)))
        wobble = _band(_noise(rng, len(t)), rate, 20, 120)
        shimmer += harsh * 0.35 * wobble / np.max(np.abs(wobble))
    phase = 2 * np.pi * np.cumsum(f0) / rate
    # Each harmonic's loudness (near a formant: loud) changes slowly, so it's
    # worked out every COARSE samples and filled in between: ~4x quicker.
    coarse = np.arange(0, len(t), COARSE)
    f0_c, u_c = f0[coarse], u[coarse]
    out = np.zeros(len(t))
    for k in range(1, int(BRIGHTEST / min(pitch)) + 1):
        freq = k * f0_c
        gain = np.zeros(len(coarse))
        for (c0, w, a0), (c1, _, a1) in zip(*vowels, strict=True):
            centre = c0 + (c1 - c0) * u_c
            gain += (a0 + (a1 - a0) * u_c) / (1.0 + ((freq - centre) / w) ** 2)
        gain = np.where(freq < BRIGHTEST, gain / k**tilt, 0.0)
        out += np.interp(np.arange(len(t)), coarse, gain) * np.sin(k * phase)
    if growl:
        out += growl * 0.4 * float(np.max(np.abs(out))) * np.sin(phase / 2)  # f0 / 2
        out *= 1.0 + growl * 0.4 * np.sin(2 * np.pi * 31.0 * t)
    out *= shimmer
    if snarl:
        out *= 1.0 + 0.9 * snarl * np.sin(phase / 2)  # f0 / 2, in step with the voice
        flutter = _band(_noise(rng, len(t)), rate, 25, 70)
        flutter /= np.sqrt(np.mean(flutter**2))
        # Deep and clipped: the voice all but cuts out between bursts, as
        # in vocal fry, rather than a gentle wobble.
        flutter = np.clip(1.0 + 0.9 * snarl * flutter, 0.05, 2.0)
        out *= flutter
        rasp = _band(_noise(rng, len(t)), rate, 1500, 6000) * flutter
        out = out / np.max(np.abs(out)) + 0.3 * snarl * rasp / np.max(np.abs(rasp))
    breath = _band(_noise(rng, len(t)), rate, 500, 2500)
    out = out / np.max(np.abs(out)) + breathy * (1.0 + growl) * breath / np.max(np.abs(breath))
    return np.asarray(out * _swell(t, peak_at))


# A floor of Drones moans over and over, so each moan differs by design:
# (starting pitch, Hz; where it ends, of that; its lift; seconds; vowels;
# its loudest, how far through; waver; a catch in the throat, how far
# through, or 0).
MOANS = (
    (66.0, 0.72, 0.18, 2.6, (OH, OO), 0.3, 0.025, 0.0),  # the long sigh
    (78.0, 0.85, 0.08, 1.8, (UH, OO), 0.2, 0.02, 0.0),  # shorter, flatter, "uhh"
    (70.0, 0.6, 0.25, 2.8, (OO, UH), 0.6, 0.035, 0.0),  # swelling late, sinking far
    (84.0, 0.75, 0.14, 2.2, (AH, OH), 0.3, 0.03, 0.4),  # higher, with a catch: "uh-ohh"
)
CATCH = 0.04  # of the moan: how long a catch in the throat lasts (~90 ms)


@sound("drone_moan", variants=len(MOANS), loudness=0.7)
def _drone_moan(rate: int, rng: np.random.Generator, variant: int) -> F64Array:
    """Shuffling about: a long, low, plaintive moan (the user, 13 Dec
    2026: lower and more plaintive): a sigh's shape, lifting a little then
    sinking away, soft and breathy, wavering more as it fades. Each of
    MOANS its own pitch, fall, length, vowels and swell."""
    start, end, lift, seconds, vowels, peak, waver, catch = MOANS[variant % len(MOANS)]
    out = _voice(
        rate, rng, seconds, (start, start * end), vowels, 0.0, peak,
        rise=lift, breathy=0.14, tilt=1.4, waver=waver,
    )  # fmt: skip
    if catch:  # the voice all but stops a moment, as it does near a sob
        u = _time(rate, seconds) / seconds
        out = out * (1.0 - 0.85 * np.exp(-(((u - catch) / CATCH) ** 2)))
    return out


def _sniff(rate: int, rng: np.random.Generator, seconds: float, low: float = 900.0) -> F64Array:
    """A sniff through the nose, soft (the user, 17 Dec 2026): breathy
    hiss in a low, narrow band, drawn in smoothly and eased off over 50
    ms, not cut (a hard edge is what makes a sniff sharp)."""
    t = _time(rate, seconds)
    bottom = 0.6 * low
    hiss = _band(_noise(rng, len(t)), rate, bottom, 2.5 * bottom)
    drawn = np.sin(0.5 * np.pi * np.clip(t / (0.8 * seconds), 0.0, 1.0)) ** 2
    eased = np.clip((seconds - t) / 0.05, 0.0, 1.0)
    out = hiss * drawn * eased
    return np.asarray(out / (np.max(np.abs(out)) or 1.0))


def _huff(rate: int, rng: np.random.Generator, seconds: float) -> F64Array:
    """A breath out through the nose: lower and duller than a sniff,
    out quickly and dying away."""
    t = _time(rate, seconds)
    out = _band(_noise(rng, len(t)), rate, 200, 900) * _decay(t, 0.03, seconds / 3.0)
    return np.asarray(out / (np.max(np.abs(out)) or 1.0))


# A throat's click rings at its vowel's formants ("uh": the tract's shape
# as the click comes; vocal fry slowed down until each pulse is heard),
# soft (the user, 17 Dec 2026): a darker, longer throat (the formants
# x0.65), no ring above 1 kHz.
THROAT = ((403.0, 1.0), (767.0, 0.5))
CLICK_ONSET = 0.004  # seconds: a soft knock (a click's sharpness is its onset)


def _clicks(rate: int, seconds: float, gap: float, quicken: float, fastest: float) -> F64Array:
    """Clicks in the throat, `gap` seconds apart at first, each gap
    `quicken` times the last (under 1: quickening; 1: steady) down to
    `fastest`."""
    t = _time(rate, seconds)
    out = np.zeros(len(t))
    at = 0.01
    while at < seconds - 0.03:
        ring = _decay(t, CLICK_ONSET, 0.011, at) * (t >= at)
        for f, a in THROAT:
            out += a * np.sin(2 * np.pi * f * np.maximum(t - at, 0.0)) * ring
        at += gap
        gap = max(fastest, gap * quicken)
    return np.asarray(out / (np.max(np.abs(out)) or 1.0))


def _then(rate: int, *parts: F64Array | float) -> F64Array:
    """Sounds one after another; a number is a gap, in seconds."""
    return np.concatenate([np.zeros(round(rate * p)) if isinstance(p, float) else p for p in parts])


@sound("drone_alert", variants=2, loudness=0.75)
def _drone_alert(rate: int, rng: np.random.Generator, variant: int) -> F64Array:
    """It's seen or heard you (the user, 15 Dec 2026: the sniffs and the
    throat clicks, spooky): a creature's noticing, ending in a rising
    "uh?" or "hm?" (a question rises): it's found something. Variant 0:
    clicks in the throat, quickening, into "uh?" with a touch of the
    attack's snarl; 1: two sniffs, scenting you, then "hm?"."""
    start = rng.uniform(70, 76)
    if variant == 0:
        uh = _voice(
            rate, rng, 0.42, (start, start * 1.6), (UH, UH), 0.0, 0.65,
            breathy=0.08, tilt=1.15, snarl=0.25,
        )  # fmt: skip
        return _then(rate, 0.7 * _clicks(rate, 0.36, 0.07, 0.86, 0.035), uh)
    hm = _voice(rate, rng, 0.42, (start, start * 1.5), (MM, MM), 0.0, 0.7, breathy=0.06, tilt=1.3)
    return _then(rate, 0.5 * _sniff(rate, rng, 0.09), 0.06, 0.6 * _sniff(rate, rng, 0.12), 0.1, hm)


@sound("drone_search", variants=4, loudness=0.275)  # quiet: heard close (17 Dec 2026)
def _drone_search(rate: int, rng: np.random.Generator, variant: int) -> F64Array:
    """Lost you, looking (the brain's "search" and "investigate" goals):
    sniffing and clicking, no voice, nothing rising: it hasn't found
    anything. Four, each its own: 0 three quick sniffs, the last drawn
    longer; 1 a slow, steady run of clicks, fading; 2 two sniffs, then a
    few clicks; 3 one long sniff and a huff out."""
    if variant == 0:
        a, b, c = (rng.uniform(0.07, 0.09) for _ in range(3))
        return _then(
            rate, 0.55 * _sniff(rate, rng, a), 0.05, 0.5 * _sniff(rate, rng, b, 1000.0),
            0.05, 0.7 * _sniff(rate, rng, c + 0.08, 800.0),
        )  # fmt: skip
    if variant == 1:
        seconds = rng.uniform(0.6, 0.75)
        clicks = _clicks(rate, seconds, 0.09, 1.0, 0.09)
        return np.asarray(clicks * np.linspace(1.0, 0.35, len(clicks)))
    if variant == 2:
        return _then(
            rate, 0.5 * _sniff(rate, rng, 0.08), 0.06, 0.55 * _sniff(rate, rng, 0.1),
            0.12, 0.7 * _clicks(rate, 0.28, 0.06, 0.92, 0.045),
        )  # fmt: skip
    return _then(rate, 0.6 * _sniff(rate, rng, 0.3, 700.0), 0.15, 0.45 * _huff(rate, rng, 0.28))


@sound("drone_attack", loudness=0.95)  # one: the variants sounded alike (the user, 15 Dec 2026)
def _drone_attack(rate: int, rng: np.random.Generator, variant: int) -> F64Array:
    """Its swing's wind-up, so you hear it coming (the user, 14 Dec 2026:
    vicious, then snarlier): "grrr-RAAH". A low growl in the throat, then
    the burst through bared teeth ("ae": lips pulled back lift the second
    formant): loud at once, pressed (a flat spectrum), harsh (jitter and
    shimmer) and snarled (period doubling, a rough flutter, a rasp)."""
    growl_s, burst_s = rng.uniform(0.14, 0.2), rng.uniform(0.38, 0.46)
    low = rng.uniform(62, 70)
    growl = _voice(
        rate, rng, growl_s + 0.03, (low, low * 1.1), (UH, UH), 0.0, 0.85,
        breathy=0.15, tilt=0.9, harsh=1.0, snarl=1.0,
    )  # fmt: skip
    start = rng.uniform(88, 100)
    burst = _voice(
        rate, rng, burst_s, (start, start * 0.8), (AE, AH), 0.0, 0.1,
        rise=0.15, breathy=0.1, tilt=0.7, harsh=1.0, snarl=1.0,
    )  # fmt: skip
    t = _time(rate, burst_s)
    hiss = _band(_noise(rng, len(t)), rate, 2500, 7000) * _decay(t, 0.005, 0.05)
    burst = burst + 0.25 * hiss / np.max(np.abs(hiss))
    out = np.zeros(round(rate * growl_s) + len(burst))
    out[: len(growl)] += 0.5 * growl  # it runs on 30 ms under the burst
    out[round(rate * growl_s) :] += burst
    return out


@sound("drone_death", loudness=0.8)
def _drone_death(rate: int, rng: np.random.Generator, variant: int) -> F64Array:
    """Down: an "ohh" sinking by half, breathy, wavering out (in the
    moan's register, 14 Dec 2026, so it's the same creature)."""
    start = rng.uniform(72, 82)
    return _voice(
        rate, rng, 1.5, (start, start * 0.5), (OH, OO), 0.15, 0.12,
        breathy=0.15, tilt=1.35, waver=0.03,
    )  # fmt: skip


# -- hits, hurts and deaths ----------------------------------------------
# (the user, 18 Dec 2026: combat sounds). A hit is two sounds from where
# it lands: the blow, by what dealt it (`hit_<weapon>`, `hit_<attack>`),
# then the one hit crying out (`hurt`, `<enemy type>_hurt`).


def _unit(x: F64Array) -> F64Array:
    return np.asarray(x / (np.max(np.abs(x)) or 1.0))


def _body(rate: int, rng: np.random.Generator, t: F64Array, top: float, tau: float) -> F64Array:
    """A blow into a body: low noise, dying fast (cloth over flesh: no ring)."""
    return _unit(_band(_noise(rng, len(t)), rate, 50, top) * _decay(t, 0.001, tau))


# A staple going in: (the body's top, Hz: how bright; its thump, Hz; the
# staple's tick, lowest Hz).
STAPLE_HITS = ((600.0, 110.0, 3000.0), (950.0, 145.0, 3900.0), (420.0, 88.0, 2500.0))


@sound("hit_staple_gun", variants=len(STAPLE_HITS), loudness=0.6)
def _hit_staple_gun(rate: int, rng: np.random.Generator, variant: int) -> F64Array:
    """A staple striking someone: a thin metal tick and a short, dull
    thud into cloth. Three, as it's heard at the gun's rate."""
    top, thump, tick_low = STAPLE_HITS[variant]
    t = _time(rate, 0.12)
    tick = _unit(_band(_noise(rng, len(t)), rate, tick_low, 10000) * _decay(t, 0.0002, 0.0015))
    note = np.sin(2 * np.pi * thump * t) * _decay(t, 0.001, 0.025, 0.002)
    return np.asarray(0.6 * tick + _body(rate, rng, t, top, 0.018) + 0.4 * note)


@sound("hit_nail_gun", variants=3, loudness=0.4)
def _hit_nail_gun(rate: int, rng: np.random.Generator, variant: int) -> F64Array:
    """A nail going in: a tick and a dull thud, shorter and quieter than a
    staple's (there are ten a second)."""
    t = _time(rate, 0.07)
    tick = _unit(
        _band(_noise(rng, len(t)), rate, 2600.0 + 500 * variant, 9000) * _decay(t, 0.0002, 0.0012)
    )
    return np.asarray(0.5 * tick + _body(rate, rng, t, 480.0 + 130 * variant, 0.012))


@sound("hit_disk_drive", loudness=0.55)
def _hit_disk_drive(rate: int, rng: np.random.Generator, variant: int) -> F64Array:
    """Caught by a burst: a jolt and a thud, under its noise."""
    t = _time(rate, 0.25)
    thump = np.sin(2 * np.pi * 62.0 * t * (1.0 - 0.6 * t)) * _decay(t, 0.003, 0.06)
    return np.asarray(thump + 0.8 * _body(rate, rng, t, 550, 0.05))


@sound("hit_mop", variants=2, loudness=0.75)
def _hit_mop(rate: int, rng: np.random.Generator, variant: int) -> F64Array:
    """A wet mop head landing: a broad slap, a thump under it, drops
    flying off it after. Variant 0 heavy and low; 1 splashier."""
    t = _time(rate, 0.2)
    top = 2500.0 if variant == 0 else 4000.0
    slap = _unit(_band(_noise(rng, len(t)), rate, 250, top) * _decay(t, 0.001, 0.014))
    thump = _body(rate, rng, t, 400, 0.035 if variant == 0 else 0.02)
    drops = _rattle(rate, rng, t, 0.015, 0.14, 90 if variant == 0 else 200)
    return np.asarray(slap + 0.7 * thump + (0.15 if variant == 0 else 0.3) * drops)


# The keyboard's smash lands on screen ~0.13 s after the swing starts (its
# third frame of use: client/viewmodel.py), but the hit's worked out, and
# heard, at the swing's start: its sound waits that long, to land with it.
KEYBOARD_STRIKE = 0.13
# The keyboard landing: (the case's bonk, Hz, falling to; keycaps flying
# off it). The user's pick of two, then of two more (22 Dec 2026): the
# brighter, with plenty of keys clattering. Twice, so the keys fall
# differently each time (each variant its own dice).
KEYBOARD_HITS = ((300.0, 205.0, 20), (300.0, 205.0, 20))


@sound("hit_keyboard", variants=len(KEYBOARD_HITS), loudness=0.75)
def _hit_keyboard(rate: int, rng: np.random.Generator, variant: int) -> F64Array:
    """A keyboard brought down on someone's head: a hollow plastic BONK
    (the case, its note dropping as it gives), a crack on top, a thump
    into them, then keycaps scattering: each bouncing two or three times,
    the bounces quickening and fading, as they skitter off across the
    floor."""
    start, end, loose = KEYBOARD_HITS[variant]
    at = KEYBOARD_STRIKE
    t = _time(rate, at + 0.6)
    s = np.maximum(t - at, 0.0)
    pitch = end + (start - end) * np.exp(-s / 0.04)  # Hz, falling
    phase = 2 * np.pi * np.cumsum(pitch) / rate
    bonk = (np.sin(phase) + 0.35 * np.sin(2.7 * phase)) * _decay(t, 0.001, 0.06, at)
    crack = _unit(_band(_noise(rng, len(t)), rate, 900, 6000) * _decay(t, 0.0005, 0.006, at))
    wait = int(at * rate)  # the body's thump starts at 0: moved to the strike
    thump = np.concatenate([np.zeros(wait), _body(rate, rng, t, 400, 0.04)[: len(t) - wait]])
    keys = np.zeros(len(t))
    for _ in range(loose):
        when, loud, gap = (
            at + rng.uniform(0.01, 0.2),
            rng.uniform(0.4, 1.0),
            rng.uniform(0.06, 0.12),
        )
        low = rng.uniform(2200, 3800)  # each key its own tick
        while when < len(t) / rate - 0.02 and loud > 0.08:
            keys += loud * _click(rate, rng, t, when, low)
            when, loud, gap = when + gap, loud * 0.65, gap * 0.7
    # Softer on the blow (the user, 22 Dec 2026), more of the clatter.
    return np.asarray(0.8 * bonk + 0.35 * crack + 0.5 * thump + 1.1 * _unit(keys))


# A punch landing: (the thump, Hz; when it comes, s; how long it lasts,
# s; the slap's lowest, Hz; the slap's decay, s): an even one, a snappy
# one (the knuckles' slap, then the thump), a heavy, slow one.
PUNCH_HITS = (
    (75.0, 0.0, 0.04, 900.0, 0.006),
    (110.0, 0.014, 0.022, 1700.0, 0.003),
    (56.0, 0.006, 0.08, 600.0, 0.014),
)


@sound("hit_fists", variants=len(PUNCH_HITS), loudness=0.7)
def _hit_fists(rate: int, rng: np.random.Generator, variant: int) -> F64Array:
    """A punch landing: a low thump, and the slap of knuckles on cloth."""
    thump_hz, thump_at, thump_tau, slap_low, slap_tau = PUNCH_HITS[variant]
    t = _time(rate, 0.18)
    s = np.maximum(t - thump_at, 0.0)
    thump = np.sin(2 * np.pi * thump_hz * s * (1.0 - 0.8 * s)) * _decay(
        t, 0.002, thump_tau, thump_at
    )
    slap = _unit(_band(_noise(rng, len(t)), rate, slap_low, 4500) * _decay(t, 0.0005, slap_tau))
    body = _unit(
        _band(_noise(rng, len(t)), rate, 50, 500) * _decay(t, 0.001, thump_tau * 0.75, thump_at)
    )
    return np.asarray(thump + 0.8 * body + 0.7 * slap)


@sound("hit_swipe", variants=2, loudness=0.8)
def _hit_swipe(rate: int, rng: np.random.Generator, variant: int) -> F64Array:
    """A Drone's swipe landing on you: heavier than a punch. Variant 0:
    a deep thump and a smack, a scuff of cloth; 1: a flat-handed smack
    first, the hand dragging off you after it."""
    t = _time(rate, 0.2)
    smack = _unit(_band(_noise(rng, len(t)), rate, 800, 5000) * _decay(t, 0.0005, 0.008))
    if variant == 0:
        thump = np.sin(2 * np.pi * 55.0 * t * (1.0 - 0.8 * t)) * _decay(t, 0.002, 0.06)
        out = thump + 0.9 * _body(rate, rng, t, 600, 0.045) + 0.6 * smack
        scuff = _swish(rate, rng, 0.08, 1000.0, 5000.0, peak=0.4)
        out[: len(scuff)] += 0.25 * _unit(scuff)
        return np.asarray(out)
    thump = np.sin(2 * np.pi * 85.0 * t * (1.0 - 0.8 * t)) * _decay(t, 0.002, 0.03)
    drag = _unit(_band(_noise(rng, len(t)), rate, 600, 3000) * _decay(t, 0.01, 0.04, 0.05))
    return np.asarray(smack + 0.5 * thump + 0.5 * _body(rate, rng, t, 900, 0.025) + 0.35 * drag)


# A player hurt: (seconds; pitch from, to; vowels; loudest at; harsh).
# A human's register, an octave or so over the Drones' (~65-100 Hz).
GRUNTS = (
    (0.18, (140.0, 108.0), (UH, UH), 0.15, 0.4),  # "uh!"
    (0.21, (126.0, 100.0), (MM, UH), 0.4, 0.3),  # "hnh!", through the nose first
    (0.26, (165.0, 115.0), (AH, AH), 0.35, 0.6),  # "hah!", a breath knocked out first
)


@sound("hurt", variants=len(GRUNTS), loudness=0.65)
def _hurt(rate: int, rng: np.random.Generator, variant: int) -> F64Array:
    """A player hit: a short grunt forced out, falling. One voice for
    everyone for now (characters may get their own)."""
    seconds, pitch, vowels, peak_at, harsh = GRUNTS[variant]
    voice = _voice(
        rate, rng, seconds, pitch, vowels, 0.0, peak_at, breathy=0.15, tilt=1.0, harsh=harsh
    )
    if variant != 2:
        return voice
    t = _time(rate, 0.06)
    breath = _unit(_band(_noise(rng, len(t)), rate, 500, 3500) * _decay(t, 0.003, 0.02))
    return np.concatenate([0.5 * breath, _unit(voice)])


@sound("death", loudness=0.8)
def _death(rate: int, rng: np.random.Generator, variant: int) -> F64Array:
    """A player going down: a cry falling away, "aah" to "uhh"."""
    return _voice(
        rate, rng, 0.9, (155.0, 80.0), (AH, UH), 0.0, 0.15,
        breathy=0.15, tilt=1.1, waver=0.03, harsh=0.4,
    )  # fmt: skip


@sound("drone_hurt", variants=2, loudness=0.7)
def _drone_hurt(rate: int, rng: np.random.Generator, variant: int) -> F64Array:
    """A Drone hit, in its own register: a pained "uh!" (0) or a "hngh"
    through the nose (1), rough with the attack's snarl, but less."""
    if variant == 0:
        return _voice(
            rate, rng, 0.25, (92.0, 70.0), (UH, UH), 0.0, 0.15,
            breathy=0.1, tilt=1.0, harsh=0.6, snarl=0.3,
        )  # fmt: skip
    return _voice(
        rate, rng, 0.3, (82.0, 64.0), (MM, UH), 0.0, 0.5,
        breathy=0.1, tilt=1.05, harsh=0.5, snarl=0.4,
    )  # fmt: skip


# -- the Middle Manager (shared/enemies.py) ------------------------------
# A man's voice, higher than the Drone's growl (110-180 Hz): curt, clipped,
# talking, not snarling; a touch rough, so it's not quite a man any more.


@sound("manager_moan", variants=3, loudness=0.5)
def _manager_moan(rate: int, rng: np.random.Generator, variant: int) -> F64Array:
    """Idle, muttering to itself: 0 "mm-hm" (agreeing with no one), 1 a
    tut and a sigh ("tsk... hah"), 2 "uh-huh, uh-huh"."""
    low = rng.uniform(108, 118)
    if variant == 0:
        mm = _voice(rate, rng, 0.18, (low * 1.1, low), (MM, MM), 0.0, 0.4, tilt=1.2)
        hm = _voice(rate, rng, 0.26, (low * 1.25, low * 1.05), (MM, MM), 0.0, 0.3, tilt=1.2)
        return _then(rate, mm, 0.05, hm)
    if variant == 1:
        t = _time(rate, 0.03)
        tut = _unit(_band(_noise(rng, len(t)), rate, 2000, 6000) * _decay(t, 0.0003, 0.004))
        sigh = _voice(
            rate, rng, 0.55, (low * 1.15, low * 0.85), (AH, UH), 0.0, 0.2,
            breathy=0.35, tilt=1.3,
        )  # fmt: skip
        return _then(rate, 0.5 * tut, 0.25, sigh)
    parts: list[F64Array | float] = []
    for i in range(2):
        uh = _voice(rate, rng, 0.11, (low, low), (UH, UH), 0.0, 0.5, tilt=1.15)
        huh = _voice(rate, rng, 0.17, (low * 1.15, low * 1.25), (UH, MM), 0.0, 0.3, tilt=1.15)
        parts += [uh, 0.03, huh, 0.18 if i == 0 else 0.0]
    return _then(rate, *parts)


@sound("manager_alert", variants=2, loudness=0.8)
def _manager_alert(rate: int, rng: np.random.Generator, variant: int) -> F64Array:
    """It's seen you: 0 "hm? ah-HAH" (caught you); 1 a sharp "HEY!"
    (shouting across the floor), rising, a little rough."""
    low = rng.uniform(112, 122)
    if variant == 0:
        hm = _voice(rate, rng, 0.22, (low, low * 1.35), (MM, MM), 0.0, 0.7, tilt=1.2)
        ah = _voice(rate, rng, 0.12, (low * 1.2, low * 1.2), (AH, AH), 0.0, 0.4, harsh=0.2)
        hah = _voice(
            rate, rng, 0.3, (low * 1.5, low * 1.2), (AH, AH), 0.0, 0.15,
            breathy=0.15, tilt=0.85, harsh=0.4, snarl=0.2,
        )  # fmt: skip
        return _then(rate, hm, 0.12, ah, 0.03, hah)
    return _voice(
        rate, rng, 0.42, (low * 1.4, low * 1.6), (AE, EH), 0.0, 0.2,
        rise=0.1, breathy=0.1, tilt=0.8, harsh=0.5, snarl=0.25,
    )  # fmt: skip


@sound("manager_search", variants=2, loudness=0.35)
def _manager_search(rate: int, rng: np.random.Generator, variant: int) -> F64Array:
    """Lost you, looking: 0 a sceptical "hmm..." falling; 1 "where..."
    (a muttered "weh-uh"), trailing off."""
    low = rng.uniform(105, 115)
    if variant == 0:
        return _voice(rate, rng, 0.7, (low * 1.15, low * 0.9), (MM, MM), 0.0, 0.25, tilt=1.25)
    return _voice(
        rate, rng, 0.5, (low * 1.2, low * 0.95), (OO, UH), 0.0, 0.3, breathy=0.12, tilt=1.2
    )


@sound("manager_attack", variants=2, loudness=0.9)
def _manager_attack(rate: int, rng: np.random.Generator, variant: int) -> F64Array:
    """Its throw's wind-up, the warning: a barked "HAH!" (0) or "HUP!"
    (1), clipped, loud at once, rough."""
    start = rng.uniform(140, 155)
    vowels = (AH, UH) if variant == 0 else (UH, MM)
    bark = _voice(
        rate, rng, 0.28, (start, start * 0.8), vowels, 0.0, 0.08,
        breathy=0.2, tilt=0.75, harsh=0.7, snarl=0.35,
    )  # fmt: skip
    t = _time(rate, 0.28)
    huff = _band(_noise(rng, len(t)), rate, 600, 3000) * _decay(t, 0.003, 0.04)
    return np.asarray(bark + 0.3 * _unit(huff))


@sound("manager_hurt", variants=2, loudness=0.7)
def _manager_hurt(rate: int, rng: np.random.Generator, variant: int) -> F64Array:
    """A Manager hit: a winded "oof" (0) or an affronted "ow!" (1)."""
    if variant == 0:
        return _voice(
            rate, rng, 0.2, (150.0, 112.0), (OO, UH), 0.0, 0.15,
            breathy=0.25, tilt=1.0, harsh=0.4,
        )  # fmt: skip
    return _voice(rate, rng, 0.24, (175.0, 130.0), (AH, OO), 0.0, 0.2, tilt=0.95, harsh=0.4)


@sound("manager_death", loudness=0.8)
def _manager_death(rate: int, rng: np.random.Generator, variant: int) -> F64Array:
    """Down: a long "nooo..." falling away, wavering (it can't believe
    it), the voice breaking."""
    start = rng.uniform(150, 160)
    return _voice(
        rate, rng, 1.2, (start, start * 0.55), (MM, OO), 0.05, 0.2,
        breathy=0.18, tilt=1.2, waver=0.035, harsh=0.3,
    )  # fmt: skip


@sound("hit_memo", variants=2, loudness=0.6)
def _hit_memo(rate: int, rng: np.random.Generator, variant: int) -> F64Array:
    """A screwed-up memo hitting someone: a light paper slap, then the
    crinkle of it, bright and brief. Variant 1 crisper."""
    t = _time(rate, 0.16)
    top = 900.0 if variant == 0 else 1400.0
    slap = _body(rate, rng, t, top, 0.01)
    crinkle = np.zeros(len(t))
    for _ in range(9):  # little cracks of paper, scattered
        at = rng.uniform(0.005, 0.09)
        crack = _band(_noise(rng, len(t)), rate, 2500, 9000) * _decay(t, 0.0002, 0.003, at)
        crinkle += rng.uniform(0.3, 1.0) * crack * (t >= at)
    return np.asarray(0.7 * slap + 0.5 * _unit(crinkle))


# -- floor bosses (shared/bosses.py) -----------------------------------------
# Any boss without sounds of its own (`<type>_hurt`, ...) is heard by these
# (client/soundscape.py, `voice`): a big man's voice, lower than the
# Manager's (85-110 Hz), loud and bullying, a little rough; a cry as each
# move winds up (`boss_<move kind>`), the floor's boom, the daze, the rage.


@sound("boss_moan", variants=2, loudness=0.55)
def _boss_moan(rate: int, rng: np.random.Generator, variant: int) -> F64Array:
    """Idle: 0 a satisfied "mm-HM", 1 a heavy "hrrm", clearing his throat."""
    low = rng.uniform(88, 96)
    if variant == 0:
        mm = _voice(rate, rng, 0.2, (low * 1.05, low), (MM, MM), 0.0, 0.4, tilt=1.3)
        hm = _voice(rate, rng, 0.32, (low * 1.3, low * 1.1), (MM, MM), 0.0, 0.3, tilt=1.3)
        return _then(rate, mm, 0.06, hm)
    return _voice(rate, rng, 0.55, (low, low * 0.9), (UH, MM), 0.25, 0.3, tilt=1.25, harsh=0.5)


@sound("boss_alert", variants=2, loudness=0.9)
def _boss_alert(rate: int, rng: np.random.Generator, variant: int) -> F64Array:
    """It's seen you: 0 a bellowed "RIGHT!" (falling), 1 "YOU!" (rising)."""
    low = rng.uniform(95, 105)
    if variant == 0:
        return _voice(
            rate, rng, 0.5, (low * 1.6, low * 1.1), (AH, EH), 0.15, 0.2,
            breathy=0.1, tilt=0.8, harsh=0.6, snarl=0.3,
        )  # fmt: skip
    return _voice(
        rate, rng, 0.45, (low * 1.2, low * 1.55), (OO, OO), 0.1, 0.3,
        rise=0.1, tilt=0.85, harsh=0.5, snarl=0.25,
    )  # fmt: skip


@sound("boss_search", variants=2, loudness=0.45)
def _boss_search(rate: int, rng: np.random.Generator, variant: int) -> F64Array:
    """Lost you: 0 a low, drawn-out "hmmm", 1 a growled "where...?"."""
    low = rng.uniform(85, 92)
    if variant == 0:
        return _voice(rate, rng, 0.8, (low * 1.1, low * 0.9), (MM, MM), 0.0, 0.3, tilt=1.3)
    return _voice(rate, rng, 0.55, (low * 1.15, low), (OO, UH), 0.2, 0.3, harsh=0.4)


@sound("boss_charge", loudness=1.0)
def _boss_charge(rate: int, rng: np.random.Generator, variant: int) -> F64Array:
    """A charge's wind-up, the warning: a rising, roaring "RRRAAAH"."""
    low = rng.uniform(90, 98)
    return _voice(
        rate, rng, 0.8, (low, low * 1.7), (UH, AH), 0.6, 0.85,
        breathy=0.2, tilt=0.75, harsh=0.8, snarl=0.6,
    )  # fmt: skip


@sound("boss_throw", variants=2, loudness=0.9)
def _boss_throw(rate: int, rng: np.random.Generator, variant: int) -> F64Array:
    """A volley's wind-up: "HAH!" (0) or "TAKE IT!" (1), barked."""
    low = rng.uniform(110, 120)
    hah = _voice(
        rate, rng, 0.3, (low * 1.3, low), (AH, UH), 0.2, 0.1,
        breathy=0.2, tilt=0.75, harsh=0.7, snarl=0.35,
    )  # fmt: skip
    if variant == 0:
        return hah
    take = _voice(rate, rng, 0.18, (low * 1.4, low * 1.3), (EH, EH), 0.1, 0.3, harsh=0.5)
    return _then(rate, take, 0.04, hah)


@sound("boss_slam", loudness=0.95)
def _boss_slam(rate: int, rng: np.random.Generator, variant: int) -> F64Array:
    """A slam's wind-up: a long, straining "hnnnNNNGH" as the fists go up."""
    low = rng.uniform(85, 92)
    return _voice(
        rate, rng, 0.7, (low, low * 1.4), (MM, UH), 0.5, 0.9,
        breathy=0.15, tilt=1.0, harsh=0.7, snarl=0.4,
    )  # fmt: skip


@sound("slam", loudness=1.0)
def _slam(rate: int, rng: np.random.Generator, variant: int) -> F64Array:
    """The fists hitting the floor: a deep boom and the floor shuddering
    after it (the ring going out), a rattle of things on desks."""
    t = _time(rate, 1.1)
    boom = np.sin(2 * np.pi * 42.0 * t * (1.0 - 0.3 * t)) * _decay(t, 0.002, 0.25)
    crack = _unit(_band(_noise(rng, len(t)), rate, 80, 1200) * _decay(t, 0.001, 0.05))
    shudder = _band(_noise(rng, len(t)), rate, 30, 160) * _decay(t, 0.05, 0.35)
    rattle = _band(_noise(rng, len(t)), rate, 2000, 7000) * _decay(t, 0.08, 0.2, 0.05)
    rattle *= 0.5 + 0.5 * np.sin(2 * np.pi * 23.0 * t) ** 2
    return np.asarray(boom + 0.6 * crack + 0.7 * _unit(shudder) + 0.15 * _unit(rattle))


@sound("dazed", loudness=0.9)
def _dazed(rate: int, rng: np.random.Generator, variant: int) -> F64Array:
    """Charging into a wall: a heavy thud and a clang (the wall's a
    partition), then a dazed, wobbling "uhhh..." going down."""
    t = _time(rate, 0.5)
    thud = np.sin(2 * np.pi * 60.0 * t * (1.0 - 0.5 * t)) * _decay(t, 0.001, 0.08)
    clang = np.zeros(len(t))
    for f, k in ((310.0, 1.0), (753.0, 0.6), (1190.0, 0.35)):
        clang += k * np.sin(2 * np.pi * f * t) * _decay(t, 0.001, 0.12)
    low = rng.uniform(95, 100)
    groan = _voice(
        rate, rng, 0.9, (low * 1.2, low * 0.8), (UH, OO), 0.0, 0.3,
        breathy=0.2, tilt=1.2, waver=0.06,
    )  # fmt: skip
    return _then(
        rate, thud + 0.35 * _unit(clang) + 0.5 * _body(rate, rng, t, 500, 0.06), 0.0, groan
    )


@sound("boss_enraged", loudness=1.0)
def _boss_enraged(rate: int, rng: np.random.Generator, variant: int) -> F64Array:
    """Below half its health: a long, furious roar, breaking."""
    low = rng.uniform(92, 100)
    return _voice(
        rate, rng, 1.3, (low * 1.2, low * 1.8), (AH, AE), 0.7, 0.6,
        breathy=0.2, tilt=0.7, waver=0.04, harsh=0.9, snarl=0.7,
    )  # fmt: skip


@sound("boss_hurt", variants=2, loudness=0.75)
def _boss_hurt(rate: int, rng: np.random.Generator, variant: int) -> F64Array:
    """A boss hit: a grunted "HNH" (0), an outraged "OI!" (1)."""
    if variant == 0:
        return _voice(rate, rng, 0.22, (120.0, 90.0), (MM, UH), 0.2, 0.2, tilt=1.0, harsh=0.5)
    return _voice(rate, rng, 0.26, (140.0, 125.0), (OO, EH), 0.1, 0.25, tilt=0.9, harsh=0.4)


@sound("boss_death", loudness=1.0)
def _boss_death(rate: int, rng: np.random.Generator, variant: int) -> F64Array:
    """Beaten: a long, falling "NOOOooo..." breaking up, then a heavy fall."""
    start = rng.uniform(130, 140)
    cry = _voice(
        rate, rng, 1.8, (start, start * 0.45), (OO, OO), 0.2, 0.15,
        breathy=0.2, tilt=1.1, waver=0.05, harsh=0.4,
    )  # fmt: skip
    t = _time(rate, 0.5)
    fall = np.sin(2 * np.pi * 50.0 * t * (1.0 - 0.6 * t)) * _decay(t, 0.002, 0.12)
    return _then(rate, cry, 0.0, fall + 0.6 * _body(rate, rng, t, 700, 0.08))


@sound("hit_charge", loudness=0.9)
def _hit_charge(rate: int, rng: np.random.Generator, variant: int) -> F64Array:
    """A charge catching you: a big body slam, the wind knocked out."""
    t = _time(rate, 0.35)
    thump = np.sin(2 * np.pi * 48.0 * t * (1.0 - 0.7 * t)) * _decay(t, 0.002, 0.1)
    return np.asarray(thump + 0.9 * _body(rate, rng, t, 700, 0.08))


@sound("hit_slam", loudness=0.7)
def _hit_slam(rate: int, rng: np.random.Generator, variant: int) -> F64Array:
    """The slam's ring knocking your feet from under you: a jolt and a stumble."""
    t = _time(rate, 0.3)
    jolt = np.sin(2 * np.pi * 70.0 * t * (1.0 - 0.5 * t)) * _decay(t, 0.002, 0.06)
    scuff = _unit(_band(_noise(rng, len(t)), rate, 300, 2500) * _decay(t, 0.02, 0.06, 0.06))
    return np.asarray(jolt + 0.5 * scuff)


@sound("hit_throw", variants=2, loudness=0.6)
def _hit_throw(rate: int, rng: np.random.Generator, variant: int) -> F64Array:
    """Whatever a boss throws hitting you, its own sound missing: paper's."""
    return _hit_memo(rate, rng, variant)


# -- pickups ----------------------------------------------------------------
# (the user, 18 Dec 2026). `pickup_<thing type>` for what tops you up;
# `pickup_weapon` and `pickup_pass` for the rest.


@sound("pickup_weapon", loudness=0.6)
def _pickup_weapon(rate: int, rng: np.random.Generator, variant: int) -> F64Array:
    """Picking up a weapon: a hand closing on it, then two clacks as
    it's made ready."""
    t = _time(rate, 0.32)
    grab = _body(rate, rng, t, 600, 0.02)
    out = 0.6 * grab
    for at, amp in ((0.07, 1.0), (0.16, 0.6)):
        clack = _band(_noise(rng, len(t)), rate, 1500, 7000) * _decay(t, 0.0003, 0.004, at)
        ring = np.sin(2 * np.pi * 900 * np.maximum(t - at, 0.0)) * _decay(t, 0.0005, 0.02, at)
        out = out + amp * (_unit(clack) + 0.3 * ring * (t >= at))
    return np.asarray(out)


@sound("pickup_role", loudness=0.55)
def _pickup_role(rate: int, rng: np.random.Generator, variant: int) -> F64Array:
    """Becoming a class (taking the mop or the keyboard in the store
    cupboard): a little fanfare on a cheap office synth, three notes up a
    major chord (C5, E5, G5) and the top one held."""
    t = _time(rate, 0.9)
    out = np.zeros(len(t))
    for at, pitch, tau in ((0.0, 523.3, 0.12), (0.1, 659.3, 0.12), (0.2, 784.0, 0.45)):
        s = np.maximum(t - at, 0.0)
        # A square-ish tone: odd harmonics, falling off.
        tone = sum(np.sin(2 * np.pi * pitch * k * s) / k for k in (1, 3, 5, 7))
        out += tone * _decay(t, 0.004, tau, at)
    return np.asarray(out)


def _tone(t: F64Array, pitch: F64Array | float, rate: int) -> F64Array:
    """A cheap synth's square-ish tone (odd harmonics, falling off), its
    pitch (Hz) able to glide."""
    phase = 2 * np.pi * np.cumsum(np.broadcast_to(pitch, t.shape)) / rate
    return np.asarray(sum(np.sin(k * phase) / k for k in (1, 3, 5, 7)))


# -- specials (shared/specials.py) ----------------------------------------


@sound("pc_rummage", loudness=0.5)
def _pc_rummage(rate: int, rng: np.random.Generator, variant: int) -> F64Array:
    """Downloading from the boss's PC (holding E, ~1 s): the hard disk
    seeking, a chatter of head clicks over its whine, and the PC speaker
    blipping as the blocks come in."""
    t = _time(rate, 1.0)
    whine = np.sin(2 * np.pi * 3600 * t) * 0.05 + _band(_noise(rng, len(t)), rate, 80, 400) * 0.2
    seeks = np.zeros(len(t))
    at = 0.02
    while at < 0.95:
        seeks += _click(rate, rng, t, at, 2500) * rng.uniform(0.3, 0.8)
        at += rng.uniform(0.02, 0.07)
    blips = np.zeros(len(t))
    for i, at in enumerate((0.25, 0.5, 0.75)):
        blips += _tone(t, 700.0 + 150 * i, rate) * _decay(t, 0.002, 0.02, at) * (t >= at)
    return np.asarray(whine + 0.5 * seeks + 0.25 * blips)


@sound("server_rummage", loudness=0.5)
def _server_rummage(rate: int, rng: np.random.Generator, variant: int) -> F64Array:
    """Downloading from a server: the PC's chatter, its tape reels' clunks
    under it."""
    t = _time(rate, 1.0)
    reels = np.zeros(len(t))
    for at in (0.05, 0.45, 0.8):
        reels += _thud(rate, rng, t, at, 300, 0.05, 90.0)
    return np.asarray(_pc_rummage(rate, rng, variant) + 0.3 * _unit(reels))


@sound("pc_dispense", loudness=0.55)
def _pc_dispense(rate: int, rng: np.random.Generator, variant: int) -> F64Array:
    """The download's done: the PC speaker's two bright beeps, up."""
    t = _time(rate, 0.35)
    first = _tone(t, 880.0, rate) * _decay(t, 0.002, 0.05) * (t < 0.12)
    second = _tone(t, 1320.0, rate) * _decay(t, 0.002, 0.09, 0.14) * (t >= 0.14)
    return np.asarray(first + second)


@sound("server_dispense", loudness=0.55)
def _server_dispense(rate: int, rng: np.random.Generator, variant: int) -> F64Array:
    return _pc_dispense(rate, rng, variant)


@sound("bin_clinical_rummage", loudness=0.6)
def _bin_rummage(rate: int, rng: np.random.Generator, variant: int) -> F64Array:
    """Rummaging in a clinical waste bin (holding E, ~1 s): the pedal and
    the lid flipping up, then plastic bags rustling, in fits."""
    t = _time(rate, 1.0)
    lid = _thud(rate, rng, t, 0.0, 900, 0.03, 260.0)
    rustle = np.zeros(len(t))
    at = 0.1
    while at < 0.92:
        length = rng.uniform(0.04, 0.12)
        fit = np.clip((t - at) / 0.01, 0, 1) * np.exp(-np.maximum(t - at, 0) / length)
        rustle += fit * rng.uniform(0.4, 1.0)
        at += length + rng.uniform(0.0, 0.08)
    crackle = _band(_noise(rng, len(t)), rate, 1500, 7000) * (rng.random(len(t)) < 0.3)
    return np.asarray(0.8 * lid + _unit(crackle) * rustle)


@sound("bin_clinical_dispense", loudness=0.6)
def _bin_dispense(rate: int, rng: np.random.Generator, variant: int) -> F64Array:
    """Got it: the lid dropped shut on the bin."""
    t = _time(rate, 0.3)
    return _thud(rate, rng, t, 0.0, 700, 0.05, 200.0)


@sound("boost_it_guy", loudness=0.65)
def _boost_it_guy(rate: int, rng: np.random.Generator, variant: int) -> F64Array:
    """TURBO: the cheap synth sweeping up two octaves in a rising
    arpeggio, ending on a held high note: a machine clocked up."""
    t = _time(rate, 0.8)
    steps = np.floor(np.minimum(t, 0.5) / 0.05)  # a note every 50 ms
    pitch = 220.0 * 2 ** (steps * 2 / 10) * (1 + 0.5 * (steps % 2))
    return np.asarray(_tone(t, pitch, rate) * _decay(t, 0.005, 0.5))


@sound("boost_caretaker", loudness=0.7)
def _boost_caretaker(rate: int, rng: np.random.Generator, variant: int) -> F64Array:
    """OVERTIME: the time clock's ka-chunk as a card's punched, then its
    bell, ringing."""
    t = _time(rate, 1.0)
    chunk = _thud(rate, rng, t, 0.0, 1200, 0.04, 180.0) + _click(rate, rng, t, 0.06, 1500)
    bell = sum(
        np.sin(2 * np.pi * f * np.maximum(t - 0.12, 0)) * a for f, a in ((1180, 1.0), (2950, 0.5))
    )
    ring = bell * _decay(t, 0.002, 0.35, 0.12) * (1 + 0.6 * (np.sin(2 * np.pi * 24 * t) > 0))
    return np.asarray(chunk + 0.6 * ring)


@sound("boost_end", loudness=0.5)
def _boost_end(rate: int, rng: np.random.Generator, variant: int) -> F64Array:
    """Berserk's over: the synth sliding down, running out."""
    t = _time(rate, 0.6)
    pitch = 600.0 * 2 ** (-3 * t / 0.6)
    return np.asarray(_tone(t, pitch, rate) * _decay(t, 0.005, 0.3))


@sound("boost_refuse", loudness=0.45)
def _boost_refuse(rate: int, rng: np.random.Generator, variant: int) -> F64Array:
    """Not enough charge: a short, low buzz."""
    t = _time(rate, 0.22)
    return np.asarray(_tone(t, 110.0, rate) * _decay(t, 0.005, 0.12))


@sound("pickup_staples", loudness=0.55)
def _pickup_staples(rate: int, rng: np.random.Generator, variant: int) -> F64Array:
    """A box of staples picked up: the cardboard knocked, the staples
    rattling inside."""
    t = _time(rate, 0.25)
    box = _unit(_band(_noise(rng, len(t)), rate, 150, 1500) * _decay(t, 0.001, 0.012))
    return np.asarray(box + 0.6 * _rattle(rate, rng, t, 0.01, 0.18, 140))


@sound("pickup_nails", loudness=0.55)
def _pickup_nails(rate: int, rng: np.random.Generator, variant: int) -> F64Array:
    """A box of nails: heavier than staples, a chink of steel."""
    t = _time(rate, 0.3)
    box = _unit(_band(_noise(rng, len(t)), rate, 100, 900) * _decay(t, 0.001, 0.018))
    chink = sum(
        a * np.sin(2 * np.pi * f * t) * _decay(t, 0.0005, 0.03, at)
        for f, a, at in ((3100.0, 0.5, 0.02), (3900.0, 0.4, 0.07), (2700.0, 0.3, 0.12))
    )
    return np.asarray(box + 0.5 * _rattle(rate, rng, t, 0.01, 0.22, 90) + 0.35 * chink)


@sound("pickup_floppies", loudness=0.55)
def _pickup_floppies(rate: int, rng: np.random.Generator, variant: int) -> F64Array:
    """A box of disks: the lid's click, the disks slapping together."""
    t = _time(rate, 0.28)
    out = np.zeros(len(t))
    for at, low, loud in (
        (0.0, 400.0, 1.0),
        (0.055, 700.0, 0.7),
        (0.09, 800.0, 0.6),
        (0.12, 900.0, 0.5),
    ):
        out += loud * _unit(
            _band(_noise(rng, len(t)), rate, low, low * 5) * _decay(t, 0.0008, 0.009, at)
        )
    return out


@sound("pickup_coffee_cup", variants=2, loudness=0.55)
def _pickup_coffee_cup(rate: int, rng: np.random.Generator, variant: int) -> F64Array:
    """Coffee, drunk: a slurp, its hiss rising as the air pulls more of
    it in, then a gulp (0), or a gulp and a satisfied breath out (1)."""
    t = _time(rate, 0.26)
    u = t / t[-1]
    noise = _noise(rng, len(t))
    slurp = (
        _band(noise, rate, 500, 1200) * (1 - u)
        + _band(noise, rate, 1200, 2500) * np.sin(np.pi * u)
        + _band(noise, rate, 2500, 4000) * u
    )
    flutter = 0.55 + 0.45 * np.sign(np.sin(2 * np.pi * rng.uniform(35, 45) * t))
    slurp = _unit(slurp * _swell(t, 0.6) * _band(flutter, rate, 0, 150))
    gt = _time(rate, 0.12)
    gulp = _unit(_bubble(gt, 0.005, 260.0, 0.03, 1.5) + 0.5 * _body(rate, rng, gt, 300, 0.02))
    parts = [0.6 * slurp, np.zeros(round(rate * 0.05)), gulp]
    if variant == 1:
        ah = _voice(rate, rng, 0.35, (125.0, 105.0), (AH, UH), 0.0, 0.3, breathy=0.6, tilt=1.4)
        parts += [np.zeros(round(rate * 0.08)), 0.35 * _unit(ah)]
    return np.concatenate(parts)


@sound("pickup_pass", loudness=0.55)
def _pickup_pass(rate: int, rng: np.random.Generator, variant: int) -> F64Array:
    """An ID pass, the team's now: a plastic card's flick, then two soft
    chimes rising a fifth (G5, D6: not the lift's single C6)."""
    t = _time(rate, 0.7)
    flick = _click(rate, rng, t, 0.0, 2000) + 0.5 * _click(rate, rng, t, 0.025, 2500)
    chime = np.zeros(len(t))
    for at, pitch in ((0.07, 784.0), (0.2, 1174.7)):
        s = np.maximum(t - at, 0.0)
        for ratio, a, tau in ((1.0, 1.0, 0.3), (2.0, 0.25, 0.15), (3.0, 0.08, 0.08)):
            chime += a * np.sin(2 * np.pi * pitch * ratio * s) * _decay(t, 0.002, tau, at)
    return np.asarray(0.35 * flick + chime)


def _chimes(rate: int, seconds: float, notes: tuple[tuple[float, float], ...]) -> F64Array:
    """Soft bell notes: (when, pitch) each."""
    t = _time(rate, seconds)
    out = np.zeros(len(t))
    for at, pitch in notes:
        s = np.maximum(t - at, 0.0)
        for ratio, a, tau in ((1.0, 1.0, 0.25), (2.0, 0.3, 0.12), (3.0, 0.1, 0.06)):
            out += a * np.sin(2 * np.pi * pitch * ratio * s) * _decay(t, 0.002, tau, at)
    return out


@sound("pickup_token", loudness=0.55)
def _pickup_token(rate: int, rng: np.random.Generator, variant: int) -> F64Array:
    """A token each: a coin rung, then three notes up a chord (C5, E5, G5)."""
    coin = _chimes(rate, 0.8, ((0.0, 2637.0), (0.05, 3136.0)))
    return np.asarray(0.3 * coin + _chimes(rate, 0.8, ((0.1, 523.3), (0.2, 659.3), (0.3, 784.0))))


@sound("upgrade", loudness=0.55)
def _upgrade(rate: int, rng: np.random.Generator, variant: int) -> F64Array:
    """A weapon improved: three turns of a ratchet, then a note a fifth up
    from another."""
    t = _time(rate, 0.8)
    ratchet = sum(_click(rate, rng, t, 0.03 * i, 1800 + 150 * i) for i in range(8))
    return np.asarray(0.5 * ratchet + _chimes(rate, 0.8, ((0.28, 587.3), (0.4, 880.0))))


@sound("pickup_contract", loudness=0.55)
def _pickup_contract(rate: int, rng: np.random.Generator, variant: int) -> F64Array:
    """A temp's contract: paper snatched up, a rubber stamp, a hopeful
    pair of notes."""
    t = _time(rate, 0.9)
    paper = _unit(_band(_noise(rng, len(t)), rate, 2000, 6000) * _decay(t, 0.02, 0.05))
    stamp = _unit(_band(_noise(rng, len(t)), rate, 80, 500) * _decay(t, 0.001, 0.03, 0.2))
    notes = _chimes(rate, 0.9, ((0.34, 523.3), (0.46, 698.5)))
    return np.asarray(0.3 * paper + 0.8 * stamp + notes)


# -- dispensers -----------------------------------------------------------


def _bubble(t: F64Array, start: float, pitch: float, tau: float, rise: float) -> F64Array:
    """One bubble: a bubble in water rings at a pitch set by its size (big:
    low), rising as it nears the surface (`rise`: by this fraction a
    second), and dies away in tens of milliseconds."""
    s = np.maximum(t - start, 0.0)
    phase = 2 * np.pi * pitch * (s + rise * s * s / 2)
    return np.asarray(np.sin(phase) * _decay(t, 0.001, tau, start) * (t >= start))


def _bubbles(
    rate: int, rng: np.random.Generator, seconds: float, count: int, pitch: tuple[float, float]
) -> F64Array:
    t = _time(rate, seconds)
    out = np.zeros(len(t))
    at = rng.uniform(0.02, 0.08)
    for _ in range(count):
        size = rng.uniform(0.6, 1.0)
        out += size * _bubble(
            t, at, rng.uniform(*pitch), rng.uniform(0.03, 0.07), rng.uniform(4, 9)
        )
        at += rng.uniform(0.08, 0.22)
        if at > seconds - 0.12:
            break
    return out


@sound("water_cooler_dispense", loudness=0.6)
def _cooler_glug(rate: int, rng: np.random.Generator, variant: int) -> F64Array:
    """Water run into a cup: a trickle, and big bubbles glugging up the
    bottle as air goes in to take its place."""
    seconds = 1.3
    t = _time(rate, seconds)
    glugs = _bubbles(rate, rng, seconds, 8, (180.0, 420.0))
    trickle = _band(_noise(rng, len(t)), rate, 900, 5000) * _swell(t, 0.3)
    return np.asarray(glugs / np.max(np.abs(glugs)) + 0.2 * trickle / np.max(np.abs(trickle)))


@sound("water_cooler_blub", variants=3, loudness=0.5)
def _cooler_blub(rate: int, rng: np.random.Generator, variant: int) -> F64Array:
    """A bottle settling on its own: a bubble or two."""
    return _bubbles(rate, rng, 0.5, int(rng.integers(1, 3)), (220.0, 380.0))


@sound("vending_machine_dispense", loudness=0.75)
def _vend(rate: int, rng: np.random.Generator, variant: int) -> F64Array:
    """The spiral turning (a small motor's buzz through its gears), then
    the snack dropping into the tray: a thump and a rattle."""
    seconds, drop = 1.5, rng.uniform(1.0, 1.1)
    t = _time(rate, seconds)
    hz = rng.uniform(85, 100)
    buzz = sum(np.sin(2 * np.pi * k * hz * t) / k for k in range(1, 24))  # a sawtooth
    stops = drop - 0.1
    turning = np.clip(t / 0.05, 0.0, 1.0) * np.clip((stops - t) / 0.05, 0.0, 1.0)
    gears = _band(_noise(rng, len(t)), rate, 400, 2500)
    motor = (0.5 * buzz / np.max(np.abs(buzz)) + 0.3 * gears / np.max(np.abs(gears))) * turning
    thump = _band(_noise(rng, len(t)), rate, 50, 500) * _decay(t, 0.002, 0.04, drop)
    rattle = sum(
        _band(_noise(rng, len(t)), rate, 2000, 7000) * _decay(t, 0.0005, 0.006, drop + d)
        for d in (0.03, 0.07, 0.1)
    )
    return np.asarray(motor + thump / np.max(np.abs(thump)) + 0.3 * rattle / np.max(np.abs(rattle)))


@sound("vending_machine_refuse", loudness=0.45)
def _vend_refuse(rate: int, rng: np.random.Generator, variant: int) -> F64Array:
    """No: two short electronic beeps."""
    t = _time(rate, 0.32)
    tone = np.sin(2 * np.pi * 1000 * t) + 0.3 * np.sin(2 * np.pi * 3000 * t)
    gate = ((t > 0.01) & (t < 0.11)) | ((t > 0.19) & (t < 0.29))
    return np.asarray(tone * _band(gate.astype(np.float64), rate, 0, 400))  # soft edges


@sound("coffee_machine_dispense", loudness=0.7)
def _coffee(rate: int, rng: np.random.Generator, variant: int) -> F64Array:
    """A plastic cup dropping into the bay, the pump's hum, and the coffee
    pouring in, its note rising as the cup fills."""
    seconds, pours = 2.0, 0.35
    t = _time(rate, seconds)
    cup = sum(
        _band(_noise(rng, len(t)), rate, 900, 5000) * _decay(t, 0.0005, 0.012, at)
        for at in (0.03, 0.12)
    )
    on = np.clip((t - pours) / 0.08, 0.0, 1.0) * np.clip((1.8 - t) / 0.12, 0.0, 1.0)
    pump = np.sin(2 * np.pi * 100 * t) + 0.5 * np.sin(2 * np.pi * 200 * t)
    pour = _band(_noise(rng, len(t)), rate, 500, 4500)
    full = np.clip((t - pours) / 1.4, 0.0, 1.0)
    ring = np.sin(2 * np.pi * np.cumsum(500 + 700 * full**2) / rate)
    wet = pour / np.max(np.abs(pour)) * (0.6 + 0.4 * ring)
    return np.asarray(0.8 * cup / np.max(np.abs(cup)) + on * (0.25 * pump + 0.7 * wet))


@sound("coffee_machine_refuse", loudness=0.45)
def _coffee_refuse(rate: int, rng: np.random.Generator, variant: int) -> F64Array:
    """No: the coin rattling down into the tray."""
    t = _time(rate, 0.5)
    hits = ((0.02, 1.0), (0.13, 0.7), (0.21, 0.5), (0.27, 0.35))
    out = np.zeros(len(t))
    for at, a in hits:
        for f in (3100.0, 4700.0, 6900.0):
            out += (
                a
                * np.sin(2 * np.pi * f * rng.uniform(0.98, 1.02) * t)
                * _decay(t, 0.0005, 0.03, at)
            )
    return np.asarray(out)


# -- doors ----------------------------------------------------------------


def _click(
    rate: int, rng: np.random.Generator, t: F64Array, at: float, low: float = 1500
) -> F64Array:
    """A latch or a handle: a few milliseconds of bright noise."""
    c = _band(_noise(rng, len(t)), rate, low, 8000) * _decay(t, 0.0005, 0.004, at)
    return np.asarray(c / (np.max(np.abs(c)) or 1.0))


def _thud(
    rate: int, rng: np.random.Generator, t: F64Array, at: float, top: float, tau: float, ring: float
) -> F64Array:
    """Something heavy meeting its frame: low noise dying away, and the
    panel's own note (`ring`, Hz) under it."""
    body = _band(_noise(rng, len(t)), rate, 40, top) * _decay(t, 0.002, tau, at)
    note = np.sin(2 * np.pi * ring * np.maximum(t - at, 0.0)) * _decay(t, 0.002, tau * 1.5, at)
    return np.asarray(body / (np.max(np.abs(body)) or 1.0) + 0.5 * note)


def _roll(rate: int, rng: np.random.Generator, t: F64Array, low: float, high: float) -> F64Array:
    """Something sliding on rollers or a track: band noise, up and down."""
    r = _band(_noise(rng, len(t)), rate, low, high) * _swell(t, 0.3)
    return np.asarray(r / (np.max(np.abs(r)) or 1.0))


@sound("door_open", loudness=0.45)
def _door_open(rate: int, rng: np.random.Generator, variant: int) -> F64Array:
    """A wooden office door (the user, 15 Dec 2026): the latch's click as
    the handle's turned, the tongue drawn back (two ticks)."""
    t = _time(rate, 0.08)
    return np.asarray(_click(rate, rng, t, 0.005) + 0.5 * _click(rate, rng, t, 0.03, 2500))


@sound("door_opened", loudness=0.5)
def _door_opened(rate: int, rng: np.random.Generator, variant: int) -> F64Array:
    """Fully open: it stops against its stop, a dull clunk."""
    t = _time(rate, 0.25)
    return _thud(rate, rng, t, 0.004, 450, 0.035, 120.0)


@sound("door_shut", loudness=0.7)
def _door_shut(rate: int, rng: np.random.Generator, variant: int) -> F64Array:
    """Shut: a clunk as it meets the frame, then the latch clicking home."""
    t = _time(rate, 0.35)
    clunk = _thud(rate, rng, t, 0.004, 650, 0.05, 130.0)
    return np.asarray(clunk + 0.8 * _click(rate, rng, t, 0.045))


@sound("door_locked", loudness=0.55)
def _door_locked(rate: int, rng: np.random.Generator, variant: int) -> F64Array:
    """Locked: the handle rattled, the door knocking in its frame."""
    t = _time(rate, 0.4)
    out = np.zeros(len(t))
    for at in (0.01, 0.1, 0.19, 0.27):
        at += rng.uniform(-0.01, 0.01)
        out += _click(rate, rng, t, at, 1000) + 0.6 * _thud(rate, rng, t, at, 500, 0.02, 160)
    return out


def _rattle(
    rate: int, rng: np.random.Generator, t: F64Array, start: float, end: float, per_second: float
) -> F64Array:
    """Glass loose in its frame: tiny bright ticks at random, `per_second`
    of them on average, between start and end (seconds)."""
    out = np.zeros(len(t))
    for at in np.sort(rng.uniform(start, end, rng.poisson(per_second * (end - start)) + 1)):
        out += rng.uniform(0.3, 1.0) * _click(rate, rng, t, float(at), 3000)
    return out


GLASS_PARTIALS = ((1270.0, 0.6), (2930.0, 0.4), (4610.0, 0.25))  # Hz, loudness


def _glass_ring(t: F64Array, at: float, tau: float) -> F64Array:
    """A pane of glass struck: high partials, out of tune with each other."""
    ring = sum(a * np.sin(2 * np.pi * f * t) for f, a in GLASS_PARTIALS)
    return np.asarray(ring * _decay(t, 0.001, tau, at))


@sound("glass_open", loudness=0.6)
def _glass_open(rate: int, rng: np.random.Generator, variant: int) -> F64Array:
    """1980s automatic doors, harsh (the user, 15 Dec 2026): a gearmotor
    spinning up (a buzz with all its harmonics), its gear teeth grinding
    (noise chopped ~60 times a second: heard as rough), the track's rumble,
    a roller squealing now and then, the panes rattling. 0.5 s, as long
    as they take."""
    seconds = 0.6
    t = _time(rate, seconds)
    hz = 90.0 + 45.0 * np.clip(t / 0.1, 0.0, 1.0)  # spinning up
    phase = 2 * np.pi * np.cumsum(hz) / rate
    motor = sum(np.sin(k * phase) / k for k in range(1, 30))
    teeth = 0.5 + 0.5 * np.sign(np.sin(phase / 2))  # meshing: on, off, ~60 a second
    chop = _band(teeth, rate, 0, 400)
    motor = motor * (0.35 + 0.65 * chop)  # the whole drive chopped by the teeth, not just a noise
    grind = _band(_noise(rng, len(t)), rate, 600, 3000) * chop
    squeal = _band(_noise(rng, len(t)), rate, 2750, 2850)
    squeal *= np.clip(np.sin(2 * np.pi * rng.uniform(5, 7) * t), 0.0, 1.0) ** 2  # now and then
    rumble = _roll(rate, rng, t, 100, 900)
    shape = _swell(t, 0.25)

    def unit(x: F64Array) -> F64Array:
        return np.asarray(x / (np.max(np.abs(x)) or 1.0))

    return np.asarray(
        (0.5 * unit(motor) + 0.6 * unit(grind) + 0.2 * unit(squeal)) * shape
        + 0.3 * rumble
        + 0.25 * _rattle(rate, rng, t, 0.02, seconds - 0.08, 25)
    )


@sound("glass_close", loudness=0.6)
def _glass_close(rate: int, rng: np.random.Generator, variant: int) -> F64Array:
    return _glass_open(rate, rng, variant)


@sound("glass_opened", loudness=0.45)
def _glass_opened(rate: int, rng: np.random.Generator, variant: int) -> F64Array:
    """Fully open: the leaves hit their end stops, the panes rattling."""
    t = _time(rate, 0.25)
    knock = _thud(rate, rng, t, 0.003, 900, 0.025, 170.0)
    return np.asarray(knock + 0.3 * _rattle(rate, rng, t, 0.005, 0.08, 60))


@sound("glass_shut", loudness=0.7)
def _glass_shut(rate: int, rng: np.random.Generator, variant: int) -> F64Array:
    """The two leaves banging together: a hard knock, the glass ringing,
    the panes clattering in their frames."""
    t = _time(rate, 0.4)
    bang = _thud(rate, rng, t, 0.002, 1500, 0.03, 210.0)
    return np.asarray(
        bang + 0.35 * _glass_ring(t, 0.002, 0.12) + 0.4 * _rattle(rate, rng, t, 0.01, 0.12, 80)
    )


@sound("lift_open", loudness=0.55)
def _lift_open(rate: int, rng: np.random.Generator, variant: int) -> F64Array:
    """Steel doors parting: a low rumble on their track and the door
    motor's whine (0.8 s)."""
    t = _time(rate, 0.9)
    whine = np.sin(2 * np.pi * rng.uniform(280, 320) * t) * _swell(t, 0.4)
    return np.asarray(_roll(rate, rng, t, 60, 700) + 0.15 * whine)


@sound("lift_close", loudness=0.55)
def _lift_close(rate: int, rng: np.random.Generator, variant: int) -> F64Array:
    return _lift_open(rate, rng, variant)


@sound("lift_shut", loudness=0.7)
def _lift_shut(rate: int, rng: np.random.Generator, variant: int) -> F64Array:
    """The steel leaves meeting: a clunk with a metallic ring."""
    t = _time(rate, 0.4)
    thud = _thud(rate, rng, t, 0.003, 900, 0.04, rng.uniform(140, 170))
    ring = sum(
        a * np.sin(2 * np.pi * f * t) for f, a in ((620.0, 0.5), (1430.0, 0.3), (2270.0, 0.15))
    ) * _decay(t, 0.002, 0.08, 0.003)
    return np.asarray(thud + 0.3 * ring)


@sound("lift_ding", loudness=0.7)
def _lift_ding(rate: int, rng: np.random.Generator, variant: int) -> F64Array:
    """The car's here: one chime, a struck tuned bar. Its partials: the
    note, its octave and a twelfth, a little sharp of exact (as a real
    bar's are), each dying away faster than the one below."""
    t = _time(rate, 1.8)
    pitch = 1046.5  # C6
    partials = ((1.0, 1.0, 0.9), (2.0, 0.35, 0.45), (3.01, 0.15, 0.25), (4.17, 0.06, 0.12))
    chime = sum(
        a * np.sin(2 * np.pi * pitch * r * t) * _decay(t, 0.002, tau) for r, a, tau in partials
    )
    strike = _click(rate, rng, t, 0.0, 3000)
    return np.asarray(chime + 0.08 * strike)


@sound("cubicle_open", loudness=0.4)
def _cubicle_open(rate: int, rng: np.random.Generator, variant: int) -> F64Array:
    """A toilet cubicle's door: the bolt's slide and a light swing."""
    t = _time(rate, 0.3)
    bolt = _band(_noise(rng, len(t)), rate, 1500, 6000) * _decay(t, 0.01, 0.02, 0.005)
    return np.asarray(bolt / np.max(np.abs(bolt)) + 0.3 * _swish(rate, rng, 0.3, 300, 1500))


@sound("cubicle_shut", loudness=0.55)
def _cubicle_shut(rate: int, rng: np.random.Generator, variant: int) -> F64Array:
    """The thin laminate door hitting its stop: a hollow bang."""
    t = _time(rate, 0.3)
    bang = _thud(rate, rng, t, 0.003, 1500, 0.03, rng.uniform(200, 240))
    return np.asarray(bang + 0.4 * _click(rate, rng, t, 0.01))


@sound("cubicle_engaged", loudness=0.45)
def _cubicle_engaged(rate: int, rng: np.random.Generator, variant: int) -> F64Array:
    """ENGAGED: the door rattled against its bolt."""
    t = _time(rate, 0.3)
    out = np.zeros(len(t))
    for at in (0.01, 0.09, 0.17):
        out += _thud(rate, rng, t, at + rng.uniform(0.0, 0.01), 1200, 0.015, 230)
    return out


# -- the servers ----------------------------------------------------------

BLEEPS = (1046.5, 1318.5, 1568.0, 2093.0)  # Hz: C, E, G, C (a computer's idea of a tune)


@sound("server_bleep", variants=8, loudness=0.35)
def _server_bleep(rate: int, rng: np.random.Generator, variant: int) -> F64Array:
    """A cabinet thinking aloud: 2-5 soft tones from a few pitches, a
    note sometimes repeated, short gaps between."""
    notes = int(rng.integers(2, 6))
    lengths = rng.uniform(0.05, 0.12, notes)
    gaps = rng.uniform(0.03, 0.1, notes)
    t = _time(rate, float(np.sum(lengths + gaps)) + 0.05)
    out = np.zeros(len(t))
    start = 0.02
    pitch = float(rng.choice(BLEEPS))
    for length, gap in zip(lengths, gaps, strict=True):
        if rng.random() > 0.3:  # else the same note again
            pitch = float(rng.choice(BLEEPS))
        on = (t >= start) & (t < start + length)
        ramp = np.clip(np.minimum(t - start, start + length - t) / 0.006, 0.0, 1.0)
        tone = np.sin(2 * np.pi * pitch * t) + 0.15 * np.sin(4 * np.pi * pitch * t)
        out += tone * ramp * on
        start += length + gap
    return out


# -- the servers' hum -----------------------------------------------------

HUM_SECONDS = 3.0  # the loop's length: long enough that the fan's noise doesn't audibly repeat


@sound("server_hum", loudness=0.6, loop=True)
def _server_hum(rate: int, rng: np.random.Generator, variant: int) -> F64Array:
    """Mains hum (50 Hz and its harmonics) under a fan's rush, looping."""
    t = _time(rate, HUM_SECONDS)
    hum = sum(
        a * np.sin(2 * np.pi * f * t)
        for f, a in ((50, 0.25), (100, 0.5), (150, 0.3), (200, 0.12), (300, 0.06))
    )
    fan = _band(_noise(rng, len(t)), rate, 150, 1500, circular=True)
    whine = 0.04 * np.sin(2 * np.pi * 3100 * t)  # a drive spinning
    wobble = 1.0 + 0.1 * np.sin(2 * np.pi * t / HUM_SECONDS)  # once round the loop
    return np.asarray(hum * wobble + 0.25 * fan / np.max(np.abs(fan)) + whine)


@sound("vending_hum", loudness=0.5, loop=True)
def _vending_hum(rate: int, rng: np.random.Generator, variant: int) -> F64Array:
    """A vending machine's chiller: a compressor's low throb (mains, 50 Hz
    and harmonics, beating slowly) and a faint rattle in its panels."""
    seconds = 2.0  # every partial a whole number of cycles in it (half-hertz steps)
    t = _time(rate, seconds)
    throb = sum(
        a * np.sin(2 * np.pi * f * t) for f, a in ((50, 0.6), (100, 0.8), (100.5, 0.4), (150, 0.2))
    )
    rattle = _band(_noise(rng, len(t)), rate, 200, 900, circular=True)
    return np.asarray(throb + 0.15 * rattle / np.max(np.abs(rattle)))


def save_wavs(folder: str, rate: int = 44100) -> list[str]:
    """Every sound as a WAV file in `folder` (made if need be), to listen
    to: `python -m ok_doomer.client.sounds [folder]`. Their file names."""
    import os
    import wave

    os.makedirs(folder, exist_ok=True)
    names = []
    for name, variants in bank(rate).items():
        for i, samples in enumerate(variants):
            path = os.path.join(folder, f"{name}_{i}.wav")
            with wave.open(path, "wb") as w:
                w.setnchannels(1)
                w.setsampwidth(2)
                w.setframerate(rate)
                w.writeframes(samples.tobytes())
            names.append(path)
    return names


if __name__ == "__main__":
    import sys

    where = sys.argv[1] if len(sys.argv) > 1 else "out/sounds"
    print(f"{len(save_wavs(where))} sounds written to {where}")
