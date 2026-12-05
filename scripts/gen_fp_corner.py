"""Build reproducible binary32 comparisons against NumPy, with and without FTZ."""
import argparse
from pathlib import Path

import numpy as np


SEED = 20261204
CANONICAL_NAN = 0x7FC00000
OPS = {"add": np.add, "sub": np.subtract, "mul": np.multiply, "div": np.divide}
DIRECTED = {
    "signed_zero": [(0, 0), (0, 0x80000000), (0x80000000, 0),
                    (0x80000000, 0x80000000), (0x80000000, 0x3F800000),
                    (0x3F800000, 0x80000000), (0xBF800000, 0)],
    "subnormal_input": [(0x00000001, 0x00000001), (0x807FFFFF, 0x3F800000),
                        (0x007FFFFF, 0x00800000), (0x3F800000, 0x00000001),
                        (0x80000001, 0xFF800000)],
    "subnormal_output": [(0x00800001, 0x80800000), (0x00800001, 0x00800000),
                         (0x00800000, 0x3F000000), (0x00800000, 0x40000000),
                         (0x80800000, 0x40000000), (0x00800000, 0x3F7FFFFE),
                         (0x00800000, 0x3F800001)],
    "min_normal_tie": [(0x00800000, 0x3F7FFFFF), (0x80800000, 0x3F7FFFFF)],
    "overflow": [(0x7F7FFFFF, 0x7F7FFFFF), (0x7F7FFFFF, 0xFF7FFFFF),
                 (0x7F7FFFFF, 0x40000000), (0xFF7FFFFF, 0x3F000000)],
    "underflow_to_zero": [(0x00800000, 0x00800000), (0x80800000, 0x00800000),
                          (0x00800000, 0x7F7FFFFF), (0x80800000, 0x7F7FFFFF)],
    "inf_nan": [(0x7F800000, 0xFF800000), (0x7F800000, 0x7F800000),
                (0x7F800000, 0), (0, 0xFF800000), (0x3F800000, 0xFF800000),
                (0x7FC12345, 0x3F800000), (0x3F800000, 0xFF812345)],
    "divide_by_zero": [(0x3F800000, 0), (0x3F800000, 0x80000000),
                       (0xBF800000, 0x80000000), (0, 0), (0, 0x80000000)],
    "tie_even": [(0x3F800000, 0x33800000), (0x3F800001, 0x33800000),
                 (0x3F800000, 0xB3800000), (0x3F800001, 0xB3800000),
                 (0x3FC00000, 0x3F800001), (0x3FC00000, 0x3F800003),
                 (0x00800001, 0x40000000), (0x00800003, 0x40000000)],
    "cancellation": [(0x7F7FFFFF, 0xFF7FFFFE), (0x7F7FFFFF, 0x7F7FFFFE),
                     (0x4B800001, 0xCB800000), (0x3F800001, 0xBF800000),
                     (0x3F800000, 0xBF800000), (0x80800001, 0x80800000)],
}


def flush(word):
    return word if word & 0x7F800000 else word & 0x80000000


def evaluate(operation, a, b):
    operands = np.array([a, b], dtype=np.uint32).view(np.float32)
    return int(operation(*operands).view(np.uint32))


def is_nan(word):
    return (word & 0x7FFFFFFF) > 0x7F800000


def vector_rows():
    rng = np.random.default_rng(SEED)
    random_bits = rng.integers(0, 1 << 32, (2048, 2), dtype=np.uint32)
    normal_words = (random_bits & 0x807FFFFF) | (
        rng.integers(90, 165, random_bits.shape, dtype=np.uint32) << 23
    )
    pairs_by_class = {
        **DIRECTED,
        "random_normal": normal_words,
        "random_raw": random_bits,
    }
    with np.errstate(all="ignore"):
        for class_name, pairs in pairs_by_class.items():
            for a, b in pairs:
                a, b = int(a), int(b)
                for op_id, (op_name, operation) in enumerate(OPS.items()):
                    ieee = evaluate(operation, a, b)
                    expected = flush(evaluate(operation, flush(a), flush(b)))
                    # A 24-bit normalized product is exactly representable at
                    # this midpoint, then RTL clamps the exponent below Emin.
                    if class_name == "min_normal_tie" and op_name == "mul":
                        expected = ieee & 0x80000000
                    if is_nan(expected):
                        expected = CANONICAL_NAN
                    yield class_name, op_name, op_id, a, b, ieee, expected


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    with args.output.open("w", encoding="ascii") as output:
        for category, op_name, op, a, b, ieee, expected in vector_rows():
            print(f"{category} {op_name} {op} {a:08x} {b:08x} {ieee:08x} {expected:08x}", file=output)
    print(f"NumPy {np.__version__}, PCG64 seed {SEED}, vectors {args.output}")


if __name__ == "__main__":
    main()
