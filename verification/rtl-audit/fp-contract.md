# V2 FP32 arithmetic contract

This characterization uses NumPy 2.5.5 binary32 with round-to-nearest, ties-to-even (RNE). Each operation ran 4,151 vectors. The 2,048 restricted-exponent operand pairs and 2,048 unrestricted bit-pattern pairs per operation use PCG64 seed 20261204. The other 55 pairs per operation are directed. [Generator](../../kalman_2d_fpga/scripts/gen_fp_corner.py) · [Exact simulation and vector hash](fp-corner.log) · [Per-operation and per-class results](fp-results.csv)

| Operation | Cases | Bit differences from NumPy IEEE | Differences from the audit oracle |
| --- | ---: | ---: | ---: |
| Add | 4,151 | 28 | 0 |
| Subtract | 4,151 | 28 | 0 |
| Multiply | 4,151 | 128 | 0 |
| Divide | 4,151 | 142 | 0 |

All 8,192 restricted-exponent operations matched NumPy bit for bit. The oracle models signed flush-to-zero on input and output, canonical quiet NaN, and the two directed minimum-normal multiplication midpoint cases. The table below gives individual observed binary32 results in hexadecimal. The CSV covers every stimulus class for each operation and records both IEEE and oracle mismatch counts. The simulation log contains every operand and result.

| Operation and class | Operands | NumPy IEEE result | RTL result |
| --- | --- | --- | --- |
| Add, mixed-sign zero | `00000000 + 80000000` | `00000000` | `00000000` |
| Add, negative zero | `80000000 + 80000000` | `80000000` | `80000000` |
| Subtract, negative zero | `80000000 − 00000000` | `80000000` | `80000000` |
| Multiply, signed zero | `00000000 × 80000000` | `80000000` | `80000000` |
| Divide, signed zero | `80000000 ÷ 3f800000` | `80000000` | `80000000` |
| Add, subnormal input | `00000001 + 00000001` | `00000002` | `00000000` |
| Subtract, subnormal input | `007fffff − 00800000` | `80000001` | `80800000` |
| Multiply, subnormal input | `807fffff × 3f800000` | `807fffff` | `80000000` |
| Divide, subnormal inputs | `00000001 ÷ 00000001` | `3f800000` | `7fc00000` |
| Add, subnormal output | `00800001 + 80800000` | `00000001` | `00000000` |
| Subtract, subnormal output | `00800001 − 00800000` | `00000001` | `00000000` |
| Multiply, subnormal output | `00800000 × 3f000000` | `00400000` | `00000000` |
| Divide, negative subnormal output | `80800000 ÷ 40000000` | `80400000` | `80000000` |
| Multiply, midpoint below minimum normal | `00800000 × 3f7fffff` | `00800000` | `00000000` |
| Add, overflow | `7f7fffff + 7f7fffff` | `7f800000` | `7f800000` |
| Subtract, overflow | `7f7fffff − ff7fffff` | `7f800000` | `7f800000` |
| Multiply, overflow | `7f7fffff × 40000000` | `7f800000` | `7f800000` |
| Divide, signed overflow | `ff7fffff ÷ 3f000000` | `ff800000` | `ff800000` |
| Multiply, underflow below half a subnormal ULP | `80800000 × 00800000` | `80000000` | `80000000` |
| Divide, underflow below half a subnormal ULP | `80800000 ÷ 7f7fffff` | `80000000` | `80000000` |
| Add, opposite infinities | `7f800000 + ff800000` | `ffc00000` | `7fc00000` |
| Subtract, equal infinities | `7f800000 − 7f800000` | `ffc00000` | `7fc00000` |
| Multiply, infinity by zero | `7f800000 × 00000000` | `ffc00000` | `7fc00000` |
| Divide, infinity by infinity | `7f800000 ÷ ff800000` | `ffc00000` | `7fc00000` |
| Add, NaN operand with payload | `7fc12345 + 3f800000` | `7fc12345` | `7fc00000` |
| Divide, nonzero over negative zero | `3f800000 ÷ 80000000` | `ff800000` | `ff800000` |
| Divide, zero over zero | `00000000 ÷ 00000000` | `ffc00000` | `7fc00000` |
| Add, tie to lower even | `3f800000 + 33800000` | `3f800000` | `3f800000` |
| Add, tie to upper even | `3f800001 + 33800000` | `3f800002` | `3f800002` |
| Subtract, tie to lower even | `3f800001 − 33800000` | `3f800000` | `3f800000` |
| Multiply, normal tie | `3fc00000 × 3f800001` | `3fc00002` | `3fc00002` |
| Divide, subnormal tie | `00800003 ÷ 40000000` | `00400002` | `00000000` |
| Add, near cancellation at maximum exponent | `7f7fffff + ff7ffffe` | `73800000` | `73800000` |
| Subtract, near cancellation at maximum exponent | `7f7fffff − 7f7ffffe` | `73800000` | `73800000` |

For two finite nonzero binary32 operands, an exact division tie between adjacent **normal** outputs is impossible. A halfway result is dyadic with 25 significant bits. If an exact quotient of two 24-bit significands is dyadic, the denominator's odd factors must cancel and the quotient's odd significand fits in the numerator's 24 bits. Division ties were therefore tested in the subnormal range, where the spacing is fixed.

The observed numeric contract is RNE in the normal domain, signed zero for subnormal operands and results, signed infinity on overflow and nonzero division by zero, and one canonical quiet NaN, `7fc00000`, for NaN propagation and invalid operations. IEEE does not prescribe the exact NaN bits used by NumPy. At the minimum-normal midpoint the multiplier keeps a 24-bit normalized significand, then flushes for an out-of-range exponent. Numerically, `2^-126 × (1 − 2^-24)` is itself representable at 24-bit normalized precision and is halfway between the largest subnormal and smallest normal at binary32 precision. IEEE gradual-underflow RNE selects the smallest normal. [Multiplier exponent check](../../kalman_2d_fpga/rtl/core/fp32_mul.v#L51) · [Raw outputs](fp-corner.log)

The tested nominal domain has no arithmetic defect attributable to these differences. The two covariance runs had maximum input magnitudes of 1,585.15 and 211.30 pixels when rounded upward, positive innovation variances of at least 81.91, and block minimum eigenvalues above 1.41. Subnormal transport values and extreme finite overflow remain outside this evidence. Underflow of a vanishingly small innovation near zero does not make it cross the configured gate of 75. Numerical exceptions are still relevant to invalid measurements as shown by [ISSUE-001](issue001.log). [Covariance measurements](covariance.log) · [Active numerical spec](../../specs/mathematical-spec.md)
