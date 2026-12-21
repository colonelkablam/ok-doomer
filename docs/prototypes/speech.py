"""Prototype formant speech, parked (DESIGN.md, Sound, "Spoken lines"):
a cascade of resonators, Klatt-style, worked out per harmonic as
client/sounds.py's `_voice` is; phones -> samples. Not part of the game.

    PYTHONPATH=. .venv/bin/python docs/prototypes/speech.py out.wav [16k]

writes "Synergy!" (the first try, 21 Dec 2026)."""

import sys
import wave

import numpy as np

from ok_doomer.client.sounds import _noise

# name: (F1, F2, F3, B1, B2, B3), voicing 0..1, gain (nasals quieter),
#       hiss: (centre Hz, bandwidth Hz, high-pass Hz, loudness) or None,
#       burst: hiss starts sharp and fades (an affricate)
PHONES = {
    "S": ((400, 1600, 2600, 200, 200, 300), 0.0, 1.0, (5500, 3000, 3500, 0.25), False),
    "IH": ((400, 1990, 2550, 60, 90, 130), 1.0, 1.0, None, False),
    "IY": ((280, 2250, 3000, 60, 90, 130), 1.0, 1.0, None, False),
    "AX": ((560, 1300, 2450, 60, 90, 130), 1.0, 1.0, None, False),
    "ER": ((480, 1350, 2500, 80, 100, 140), 1.0, 1.0, None, False),
    "N": ((250, 1800, 2700, 100, 150, 250), 1.0, 0.7, None, False),
    "CL": ((300, 1800, 2600, 150, 200, 300), 0.0, 1.0, None, False),
    "JH": ((300, 1900, 2700, 150, 200, 300), 0.3, 1.0, (2700, 1600, 1500, 0.9), True),
}
F4, F5 = (3500, 250), (4500, 300)
TILT = 0.9  # fitted to Peterson & Barney's formant levels
SMOOTH = 0.03  # seconds: formants glide this long between phones
SNAP = 0.006  # seconds: loudness changes this fast (stops are sharp)
BRIGHTEST = 6000.0
COARSE = 32


def _smoothed(x, n):
    if n <= 1:
        return x
    k = np.ones(n) / n
    pad = np.concatenate([np.full(n, x[0]), x, np.full(n, x[-1])])
    return np.convolve(pad, k, mode="same")[n:-n]


def _resonance(f, centre, width):
    """A resonator's loudness at f, 1 at 0 Hz (a cascade multiplies them)."""
    return centre**2 / np.sqrt((centre**2 - f**2) ** 2 + (width * f) ** 2)


def speak(rate, rng, phones, pitch):
    """phones: [(name, seconds)]; pitch: [(fraction through, Hz)]."""
    total = sum(s for _, s in phones)
    n = round(total * rate)
    t = np.arange(n) / rate
    idx = np.zeros(n, dtype=int)
    edges = np.cumsum([0.0] + [s for _, s in phones])
    for k in range(len(phones)):
        idx[(t >= edges[k]) & (t < edges[k + 1])] = k
    idx[t >= edges[-1]] = len(phones) - 1
    specs = [PHONES[name] for name, _ in phones]
    glide, snap = round(SMOOTH * rate), round(SNAP * rate)
    shape = [_smoothed(np.array([s[0][j] for s in specs], float)[idx], glide) for j in range(6)]
    voicing = _smoothed(np.array([s[1] * s[2] for s in specs], float)[idx], snap)
    f0 = np.interp(t / total, [p for p, _ in pitch], [h for _, h in pitch])
    f0 *= 1.0 + 0.008 * np.sin(2 * np.pi * 5.0 * t)
    phase = 2 * np.pi * np.cumsum(f0) / rate
    c = np.arange(0, n, COARSE)
    out = np.zeros(n)
    for k in range(1, int(BRIGHTEST / f0.min()) + 1):
        f = k * f0[c]
        gain = np.ones(len(c)) / k**TILT  # the glottal source (1/k^2) and the lips' radiation (k)
        for j in range(3):
            gain *= _resonance(f, shape[j][c], shape[j + 3][c])
        gain *= _resonance(f, *F4) * _resonance(f, *F5)
        gain = np.where(f < BRIGHTEST, gain, 0.0)
        out += np.interp(np.arange(n), c, gain) * np.sin(k * phase)
    voiced = np.max(np.abs(out))
    out = out / voiced * voicing
    # Hiss: each fricative's noise, shaped by a resonance and a high-pass.
    freqs = np.fft.rfftfreq(2 * n, 1.0 / rate)
    for k, s in enumerate(specs):
        if s[3] is None:
            continue
        centre, width, high, loud = s[3]
        spectrum = np.fft.rfft(np.concatenate([_noise(rng, n), np.zeros(n)]))
        spectrum *= _resonance(freqs, centre, width) / _resonance(centre, centre, width)
        spectrum[freqs < high] = 0.0
        hiss = np.fft.irfft(spectrum, 2 * n)[:n]
        env = (idx == k).astype(float)
        if s[4]:  # a burst: sharp onset, fading
            start = edges[k]
            env *= np.exp(-np.maximum(t - start, 0.0) / ((edges[k + 1] - start) * 0.6))
        env = _smoothed(env, snap // 2)
        out += loud * env * hiss / np.max(np.abs(hiss))
    return out / np.max(np.abs(out)) * 0.9


SYNERGY = [
    ("S", 0.11),
    ("IH", 0.08),
    ("N", 0.085),
    ("AX", 0.085),
    ("CL", 0.05),
    ("JH", 0.075),
    ("IY", 0.25),
]
SYNERGY_PITCH = [
    (0.0, 150),
    (0.15, 150),
    (0.3, 165),
    (0.45, 130),
    (0.6, 118),
    (0.72, 128),
    (1.0, 96),
]


def save(path, x, rate):
    data = (np.clip(x, -1, 1) * 32767).astype("<i2")
    with wave.open(path, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(data.tobytes())


if __name__ == "__main__":
    rate = 16000 if len(sys.argv) > 2 and sys.argv[2] == "16k" else 22050
    save(sys.argv[1], speak(rate, np.random.default_rng(1), SYNERGY, SYNERGY_PITCH), rate)
