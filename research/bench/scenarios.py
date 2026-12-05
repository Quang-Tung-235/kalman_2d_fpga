"""Benchmark inputs with reproducible lineage and measurement labels."""
from dataclasses import dataclass
import argparse
import hashlib
import json
from pathlib import Path
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
SCRIPTS = ROOT / "scripts"
sys.path[:0] = [str(ROOT / "model"), str(SCRIPTS)]
import gen_vectors

CASES = tuple(gen_vectors.ALL)
SPLITS = {"dev": range(1000), "valid": range(5000, 6000)}
HELD_SEEDS = range(9000, 10000)
HELD_FAMILIES = ("figure_8", "stop_and_go", "ellipse", "sharp_turns", "heavy_tailed_noise",
                 "random_packet_loss", "long_occlusion", "outlier_during_reacquisition",
                 "negative_large_coordinates")
# gen_vectors.scenario does not return labels for its deterministic spikes.
FIXED_SPIKES = {"tc05_outlier": (25, 40), "tc09_circle_outlier": (19, 54, 55, 92)}


@dataclass
class Track:
    position: np.ndarray
    velocity: np.ndarray
    measurements: np.ndarray
    outlier: np.ndarray
    occluded: np.ndarray


class LabelledRNG:
    """Capture the indices picked by the original tc11 generator."""
    def __init__(self, seed):
        self.generator = np.random.default_rng(seed)
        self.selected = np.empty(0, dtype=int)

    def __getattr__(self, name):
        return getattr(self.generator, name)

    def choice(self, *args, **kwargs):
        selected = self.generator.choice(*args, **kwargs)
        self.selected = selected
        return selected


def assemble(position, measurements, outlier):
    # Reuse the discrete model's one-frame displacement as the velocity truth.
    velocity = np.full_like(position, np.nan, dtype=np.float64)
    velocity[1:] = np.diff(position, axis=0)
    mask = np.zeros(len(position), dtype=bool)
    mask[np.asarray(outlier, dtype=int)] = True
    missing = ~np.isfinite(measurements).all(axis=1)
    if np.any(mask & missing):
        raise ValueError("outliers must be visible measurements")
    return Track(position, velocity, measurements, mask, missing)


def original_case(name, rng):
    position, measurements = gen_vectors.scenario(name, rng)
    outliers = rng.selected if name == "tc11_long" else FIXED_SPIKES.get(name, ())
    return assemble(position, measurements, outliers)


def monte_carlo(name, seed, split):
    if seed not in SPLITS[split]:
        raise ValueError(f"seed {seed} is outside the {split} range")
    return original_case(name, LabelledRNG(seed))


def fixed_cases():
    legacy = LabelledRNG(gen_vectors.SEED_V1)
    current = LabelledRNG(gen_vectors.SEED_V2)
    for name in CASES:
        rng = legacy if name in gen_vectors.LEGACY else current
        track = original_case(name, rng)
        path = gen_vectors.OUT / f"{name}_meas.hex"
        raw = path.read_bytes()
        words = np.array([[int(word, 16) for word in line.split()]
                          for line in raw.splitlines() if line.strip()], dtype=np.uint32)
        measurements = words.view(np.float32)
        if not np.array_equal(measurements, track.measurements, equal_nan=True):
            raise ValueError(f"fixed generator cannot reproduce {path}")
        track.measurements = measurements
        yield name, track, hashlib.sha256(raw).hexdigest()


def held_out(name, seed):
    """Generate reserved inputs for hashing. No filter is called here."""
    family = HELD_FAMILIES.index(name)
    if seed not in HELD_SEEDS:
        raise ValueError(f"seed {seed} is outside the HELD-OUT range")
    rng = np.random.default_rng(np.random.SeedSequence([seed, family]))
    t = np.arange(240, dtype=np.float64)
    angle = 2 * np.pi * t / 120
    # Shared nominal path for families that stress the observation process.
    position = np.column_stack((320 + 0.75 * t + 45 * np.sin(angle),
                                240 + 0.35 * t + 55 * np.cos(angle)))
    if name == "figure_8":
        position = np.column_stack((320 + 140 * np.sin(angle), 240 + 85 * np.sin(2 * angle)))
    elif name == "stop_and_go":
        increments = np.where((t.astype(int) // 24) % 2 == 0, 5.0, 0.0)
        distance = np.cumsum(increments)
        position = np.column_stack((80 + distance, 120 + 0.5 * distance))
    elif name == "ellipse":
        position = np.column_stack((320 + 178 * np.cos(angle), 240 + 53 * np.sin(angle)))
    elif name == "sharp_turns":
        headings = np.array([[1, 0], [-1, 1], [0, -1], [1, 1], [-1, 0], [0, 1]])
        direction = headings[t.astype(int) // 40]
        position = np.array([260, 200]) + np.cumsum(direction * 6.0, axis=0)
    elif name == "negative_large_coordinates":
        position = np.column_stack((-200_000 + 38 * t, 750_000 + 21 * t))

    noise = (rng.standard_t(3, position.shape) * (gen_vectors.SIGMA / np.sqrt(3.0))
             if name == "heavy_tailed_noise" else rng.normal(0, gen_vectors.SIGMA, position.shape))
    measurements = position + noise
    outliers = ()
    if name == "random_packet_loss":
        measurements[rng.random(len(t)) < 0.16] = np.nan
    elif name == "long_occlusion":
        start = rng.integers(60, 95)
        measurements[start:start + 70] = np.nan
    elif name == "outlier_during_reacquisition":
        start = rng.integers(60, 100)
        stop = start + 24
        measurements[start:stop] = np.nan
        measurements[stop] += (170, -160)
        outliers = (stop,)
    return assemble(position, measurements.astype(np.float32), outliers)


def add_to_digest(digest, name, seed, track):
    digest.update(f"{name}/{seed}\n".encode("ascii"))
    for value, dtype in ((track.position, "<f8"), (track.velocity, "<f8"),
                         (track.measurements, "<f4"), (track.outlier, "u1"),
                         (track.occluded, "u1")):
        item = np.array(value, dtype=dtype, order="C", copy=True)
        if item.dtype.kind == "f":
            item[np.isnan(item)] = np.nan
        digest.update(f"{item.dtype.str}:{item.shape}\n".encode("ascii"))
        digest.update(item.tobytes())


def held_manifest():
    whole = hashlib.sha256()
    hashes = {}
    for name in HELD_FAMILIES:
        family = hashlib.sha256()
        for seed in HELD_SEEDS:
            track = held_out(name, seed)
            add_to_digest(family, name, seed, track)
            add_to_digest(whole, name, seed, track)
        hashes[name] = family.hexdigest()
    return {"split": "held-out", "filter_runs": 0, "numpy": np.__version__,
            "seed_start": HELD_SEEDS.start, "seed_end_inclusive": HELD_SEEDS.stop - 1,
            "runs_per_family": len(HELD_SEEDS), "sha256": whole.hexdigest(), "families": hashes}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--held-out-manifest", type=Path, required=True)
    args = parser.parse_args()
    manifest = held_manifest()
    args.held_out_manifest.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(f"HELD-OUT input hash {manifest['sha256']} ({manifest['filter_runs']} filter runs)")
