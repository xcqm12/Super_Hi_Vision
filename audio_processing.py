"""Helpers for building reproducible audio cleanup filter variants."""

import math

import numpy as np


POWERLINE_PROFILES = {
    "off": None,
    "50hz_natural": (50, -18, 36),
    "50hz_strong": (50, -30, 36),
    "60hz_natural": (60, -18, 36),
    "60hz_strong": (60, -30, 36),
}


def build_denoise_filter_chain(denoise_strength):
    """Build the broadband cleanup chain for a 0-100 strength value."""
    try:
        strength = max(0, min(100, int(denoise_strength)))
    except (TypeError, ValueError):
        strength = 0
    if strength <= 0:
        return []

    nr = round(6 + (strength - 1) * 18.0 / 99.0, 1)
    nf = int(round(-40 + (strength - 1) * 20.0 / 99.0))
    return ["highpass=f=45", f"afftdn=nr={nr}:nf={nf}:tn=1"]


def build_powerline_filter_chain(powerline_mode):
    """Build narrow cuts for a selected mains frequency and its harmonics."""
    mains = POWERLINE_PROFILES.get(powerline_mode)
    if mains is None:
        return []

    frequency, gain, q = mains
    return [
        f"equalizer=f={frequency * harmonic}:width_type=q:width={q}:g={gain}"
        for harmonic in (1, 2, 3)
    ]


def compute_makeup_gain_db(frame_data, target_peak=0.5, max_gain_db=3.0):
    """Bound post-filter makeup gain so quiet recordings do not get boosted 8x."""
    try:
        samples = np.frombuffer(frame_data, dtype=np.int16)
        if samples.size == 0:
            return 0.0
        peak = float(np.max(np.abs(samples.astype(np.int32)))) / 32768.0
        if peak <= 0.0001:
            return 0.0
        requested = 20.0 * math.log10(target_peak / peak)
        return max(0.0, min(max_gain_db, requested))
    except Exception:
        return 0.0


def build_audio_filter_variants(
    denoise_strength, powerline_mode="off", makeup_gain_db=0.0, add_padding=False
):
    """Return cleanup options from preferred processing to least processing."""
    denoise = build_denoise_filter_chain(denoise_strength)
    hum = build_powerline_filter_chain(powerline_mode)
    variants = []

    def add(label, filters, apply_makeup=True):
        filters = list(filters)
        if apply_makeup and makeup_gain_db > 0.01:
            filters.append(f"volume={makeup_gain_db:.2f}dB")
        if add_padding:
            filters.append("apad")
        chain = ",".join(filters) if filters else None
        if not any(existing == chain for _, existing in variants):
            variants.append((label, chain))

    if hum and denoise:
        frequency = POWERLINE_PROFILES[powerline_mode][0]
        add(f"{frequency} Hz 陷波 + 宽带降噪", hum + denoise)
        add("仅宽带降噪", denoise)
        add(f"仅 {frequency} Hz 陷波", hum)
    elif hum:
        frequency = POWERLINE_PROFILES[powerline_mode][0]
        add(f"仅 {frequency} Hz 陷波", hum)
    elif denoise:
        add("宽带降噪", denoise)

    add("不做音频滤波", [], apply_makeup=False)
    return variants
