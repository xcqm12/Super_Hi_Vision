# -*- coding: utf-8 -*-
"""Regression checks for mains-hum filtering and bounded audio makeup gain."""
import argparse
import math
import os
import shutil
import subprocess
import sys
import tempfile
import wave
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from audio_processing import (  # noqa: E402
    build_audio_filter_variants,
    build_denoise_filter_chain,
    build_powerline_filter_chain,
    compute_makeup_gain_db,
)

SAMPLE_RATE = 48000
DURATION = 8


def _synthesize(mains_hz):
    count = SAMPLE_RATE * DURATION
    t = np.arange(count, dtype=np.float64) / SAMPLE_RATE
    envelope = 0.55 + 0.45 * np.sin(2 * np.pi * 3 * t)
    voice = envelope * (0.18 * np.sin(2 * np.pi * 220 * t) + 0.10 * np.sin(2 * np.pi * 330 * t))
    hum = sum(
        amplitude * np.sin(2 * np.pi * mains_hz * harmonic * t)
        for harmonic, amplitude in ((1, 0.08), (2, 0.045), (3, 0.025))
    )
    noise = np.random.default_rng(413).normal(0, 0.002, count)
    return np.asarray(np.clip(voice + hum + noise, -0.95, 0.95) * 32767, dtype=np.int16)


def _write_wav(path, samples):
    with wave.open(str(path), 'wb') as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(SAMPLE_RATE)
        wf.writeframes(samples.tobytes())


def _read_wav(path):
    with wave.open(str(path), 'rb') as wf:
        assert wf.getnchannels() == 1
        assert wf.getframerate() == SAMPLE_RATE
        return np.frombuffer(wf.readframes(wf.getnframes()), dtype=np.int16).astype(np.float64) / 32768.0


def _tone_amplitude(samples, hz):
    spectrum = np.fft.rfft(samples)
    index = round(hz * len(samples) / SAMPLE_RATE)
    return 2.0 * abs(spectrum[index]) / len(samples)


def _run_filter(ffmpeg, input_path, output_path, filter_chain):
    command = [ffmpeg, '-hide_banner', '-loglevel', 'error', '-y', '-i', str(input_path),
               '-map', '0:a:0', '-af', filter_chain, '-c:a', 'pcm_s16le', str(output_path)]
    result = subprocess.run(command, capture_output=True, text=True)
    if result.returncode:
        raise AssertionError(f"FFmpeg filter failed: {result.stderr[-1000:]}")
    return _read_wav(output_path)


def run_helper_checks():
    assert build_denoise_filter_chain(0) == []
    assert build_denoise_filter_chain(40)[0] == 'highpass=f=45'
    assert build_denoise_filter_chain(40)[1].startswith('afftdn=nr=')
    assert len(build_powerline_filter_chain('50hz_natural')) == 3
    assert 'f=50:' in build_powerline_filter_chain('50hz_natural')[0]
    assert 'g=-30' in build_powerline_filter_chain('60hz_strong')[0]

    assert compute_makeup_gain_db(b'\0\0' * 128) == 0
    quiet = (np.ones(128, dtype=np.int16) * 1024).tobytes()
    assert 0 < compute_makeup_gain_db(quiet) <= 3.0
    assert compute_makeup_gain_db(quiet, max_gain_db=1.5) <= 1.5

    variants = build_audio_filter_variants(40, '50hz_natural', 3, add_padding=True)
    assert variants[0][0] == '50 Hz 陷波 + 宽带降噪'
    assert 'equalizer=f=50:' in variants[0][1]
    assert variants[-1] == ('不做音频滤波', 'apad')
    assert len({chain for _, chain in variants}) == len(variants)
    print('OK: filter profiles, fallback order, and gain bounds')


def run_ffmpeg_checks(ffmpeg):
    with tempfile.TemporaryDirectory(prefix='shv_audio_test_') as temp:
        for mains_hz in (50, 60):
            raw_path = Path(temp) / f'input_{mains_hz}.wav'
            _write_wav(raw_path, _synthesize(mains_hz))
            for mode, minimum in ((f'{mains_hz}hz_natural', 12.0),
                                  (f'{mains_hz}hz_strong', 20.0)):
                chain = ','.join(build_powerline_filter_chain(mode))
                output_path = Path(temp) / f'{mode}.wav'
                filtered = _run_filter(ffmpeg, raw_path, output_path, chain)
                original = _read_wav(raw_path)

                reductions = {}
                for harmonic in (1, 2, 3):
                    hz = mains_hz * harmonic
                    reductions[hz] = 20 * math.log10(
                        max(_tone_amplitude(original, hz), 1e-12)
                        / max(_tone_amplitude(filtered, hz), 1e-12))
                assert min(reductions.values()) >= minimum, f'{mode} attenuation: {reductions}'

                voice_before = math.hypot(_tone_amplitude(original, 220), _tone_amplitude(original, 330))
                voice_after = math.hypot(_tone_amplitude(filtered, 220), _tone_amplitude(filtered, 330))
                voice_change_db = 20 * math.log10(max(voice_after, 1e-12) / max(voice_before, 1e-12))
                assert abs(voice_change_db) < 1.0, f'{mode} changed voice band by {voice_change_db:.2f} dB'
                print(f'OK: {mode} attenuation={reductions}; voice change={voice_change_db:.2f} dB')


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--ffmpeg', help='Path to FFmpeg executable')
    parser.add_argument('--require-ffmpeg', action='store_true', help='Fail if FFmpeg is unavailable')
    args = parser.parse_args()

    run_helper_checks()
    ffmpeg = args.ffmpeg or shutil.which('ffmpeg')
    if ffmpeg and os.path.isfile(ffmpeg):
        run_ffmpeg_checks(ffmpeg)
    elif args.require_ffmpeg:
        raise SystemExit('FFmpeg is required for the synthetic hum regression checks')
    else:
        print('SKIP: FFmpeg not found; synthetic frequency-response checks were not run')


if __name__ == '__main__':
    main()
