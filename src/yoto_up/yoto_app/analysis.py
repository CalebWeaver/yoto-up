"""Audio analysis helpers (moved out of intro_outro to keep concerns separate).

This module exposes per-window (sub-second) and per-second common-prefix
analysis functions plus lower-level MFCC helpers used by the UI.
"""
from dataclasses import dataclass, field
from typing import Dict, List, Tuple, TypeAlias, Union
import numpy as np
import librosa
from librosa.feature import mfcc as _librosa_mfcc
from pathlib import Path
import json


AudioPath: TypeAlias = str
AudioPaths: TypeAlias = List[AudioPath]
WindowScores: TypeAlias = List[float]
PerFileWindowScores: TypeAlias = Dict[AudioPath, WindowScores]
SerializedResult: TypeAlias = Dict[str, object]


@dataclass
class PerWindowCommonPrefixResult:
    seconds_matched: float = 0.0
    windows_matched: int = 0
    per_window_frac: WindowScores = field(default_factory=list)
    per_file_per_window: PerFileWindowScores = field(default_factory=dict)
    max_seconds: float = 0.0
    window_seconds: float = 0.0
    template: str = ""

    def to_dict(self) -> SerializedResult:
        return {
            "seconds_matched": float(self.seconds_matched),
            "windows_matched": int(self.windows_matched),
            "per_window_frac": [float(v) for v in self.per_window_frac],
            "per_file_per_window": {
                str(path): [float(score) for score in scores]
                for path, scores in self.per_file_per_window.items()
            },
            "max_seconds": float(self.max_seconds),
            "window_seconds": float(self.window_seconds),
            "template": self.template,
        }


def load_audio_mono(path: str, sr: int = 22050) -> Tuple[np.ndarray, Union[int, float]]:
    y, sr_out = librosa.load(path, sr=sr, mono=True)
    try:
        sr_out = int(sr_out)
    except Exception:
        pass
    return y, sr_out


def per_window_common_prefix(
    paths: AudioPaths,
    side: str = 'intro',
    max_seconds: float = 10.0,
    window_seconds: float = 0.25,
    sr: int = 22050,
    n_mfcc: int = 13,
    similarity_threshold: float = 0.95,
    min_files_fraction: float = 0.75,
) -> PerWindowCommonPrefixResult:
    result = PerWindowCommonPrefixResult(
        max_seconds=float(max_seconds),
        window_seconds=float(window_seconds),
    )

    n_windows = max(0, int(np.floor(float(max_seconds) / float(max(1e-6, window_seconds)))))
    per_file_vectors = {}
    for p in paths:
        try:
            y, sr_out = load_audio_mono(p, sr=sr)
            if y.size == 0:
                per_file_vectors[p] = [np.zeros(n_mfcc, dtype=float)] * n_windows
                continue
            vecs = []
            for w in range(n_windows):
                if side == 'intro':
                    start = int(w * window_seconds * sr_out)
                    end = int(min((w + 1) * window_seconds * sr_out, len(y)))
                else:
                    end = len(y) - int(w * window_seconds * sr_out)
                    start = max(0, len(y) - int((w + 1) * window_seconds * sr_out))
                if start >= end:
                    seg = np.zeros(1)
                else:
                    seg = y[start:end]
                try:
                    mf = _librosa_mfcc(y=seg, sr=sr_out, n_mfcc=n_mfcc)
                    mv = np.mean(mf, axis=1)
                except Exception:
                    mv = np.zeros(n_mfcc, dtype=float)
                vecs.append(np.asarray(mv, dtype=float))
            per_file_vectors[p] = vecs
        except Exception:
            per_file_vectors[p] = [np.zeros(n_mfcc, dtype=float)] * n_windows

    def _norm(v: np.ndarray) -> np.ndarray:
        v = np.asarray(v, dtype=float)
        v = v - np.mean(v)
        n = np.linalg.norm(v)
        if n < 1e-8:
            return v
        return v / n

    for w in range(n_windows):
        vecs = [per_file_vectors[p][w] for p in paths]
        stacked = np.stack(vecs, axis=0) if vecs else np.zeros((0, n_mfcc))
        if stacked.size == 0:
            result.per_window_frac.append(0.0)
            for p in paths:
                result.per_file_per_window.setdefault(p, []).append(0.0)
            break
        tmpl = _norm(np.mean(stacked, axis=0))
        sims = []
        for p in paths:
            v = _norm(per_file_vectors[p][w])
            sim = float(np.dot(tmpl, v)) if tmpl.size and v.size else 0.0
            sims.append(sim)
            result.per_file_per_window.setdefault(p, []).append(sim)
        frac = float(sum(1 for x in sims if x >= float(similarity_threshold))) / float(len(sims)) if sims else 0.0
        result.per_window_frac.append(float(frac))
        if frac >= float(min_files_fraction):
            result.windows_matched += 1
            result.seconds_matched = result.windows_matched * float(window_seconds)
            continue
        else:
            break

    try:
        out_dir = Path('.tmp_trim/previews')
        out_dir.mkdir(parents=True, exist_ok=True)
        with open(out_dir / 'per_window_trace.json', 'w') as fh:
            json.dump(result.to_dict(), fh, indent=2)
    except Exception:
        pass

    return result
