"""Render and verify the saved single-run HELD-OUT outputs without filtering."""
import json
import math
from pathlib import Path


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]


def f(value):
    return "—" if value is None else f"{value:,.3f}"


def rate(value):
    return "—" if value is None else f"{100 * value:.2f}%"


def recovery(item):
    return f"{f(item['mean_samples'])} ({item['recovered']}/{item['gaps']})"


def render(summary, manifest):
    families = summary["metrics"]["ref_fullmatrix"]
    estimate = summary["comparisons"]["ref_fullmatrix"]
    low, high = estimate["score_ci95"]
    lines = ["# EXP-0007 — Final HELD-OUT evaluation", "",
             "100 paired seeds per family (9000–9099). Values below are from the independent full-matrix "
             "float64 backend. [Both backends and all metrics](metrics.json) · [Seed ranges and hashes](dataset.json)",
             "", f"V2/V1 geometric mean M1 ratio **{estimate['score']:.6f}** "
                 f"(95% paired-bootstrap CI {low:.6f}–{high:.6f}).", "",
             "## RMSE in pixels", "",
             "| Family | Measurements | M1 V1 / V2 | M2 V1 / V2 | M3 h5 V1 / V2 | M3 h10 V1 / V2 | M4 V1 / V2 |",
             "| --- | ---: | ---: | ---: | ---: | ---: | ---: |"]
    for family, models in families.items():
        vals = list(models.values())
        pairs = ["/".join(f(value[key]) for value in vals) for key in ("M1", "M2")]
        pairs.extend("/".join(f(value["M3"][h]) for value in vals) for h in ("5", "10"))
        pairs.append("/".join(f(value["M4"]["rmse_px"]) for value in vals))
        lines.append(f"| {family} | {f(summary['measurement_rmse_px'][family])} | {' | '.join(pairs)} |")
    lines.extend(["", "Measurement RMSE uses the same visible samples as M2. "
                  "M4 excludes the time before the first valid pair. A dash denotes no eligible samples.",
                  "", "## Tail error in pixels", "",
                  "| Family | M1 V1 max / P95 / P99 | M1 V2 max / P95 / P99 | M2 V1 max / P95 / P99 | M2 V2 max / P95 / P99 |",
                  "| --- | ---: | ---: | ---: | ---: |"])
    for family, models in families.items():
        cells = [" / ".join(f(models[label]["M5"][metric][q]) for q in ("max", "p95", "p99"))
                 for metric in ("M1", "M2") for label in ("v1", "v2")]
        lines.append(f"| {family} | {' | '.join(cells)} |")
    lines.extend(["", "## Robustness and consistency", "",
                  "| Family | M6 V1 / V2 | M7 true rejection V1 / V2 | M7 false rejection V1 / V2 | Reacq. V1 / V2 | Mean NIS V1 / V2 |",
                  "| --- | ---: | ---: | ---: | ---: | ---: |"])
    for family, models in families.items():
        vals = list(models.values())
        items = [" / ".join(rate(value["M6"]["rate"]) for value in vals)]
        items.extend(" / ".join(rate(value["M7"][key]) for value in vals)
                     for key in ("true_rejection_rate", "false_rejection_rate"))
        items.append(" / ".join(recovery(value["reacquisition"]) for value in vals))
        items.append(" / ".join(f(value["M8"]["mean_nis"]) for value in vals))
        lines.append(f"| {family} | {' | '.join(items)} |")
    lines.extend(["", "Reacquisition shows mean frames for recovered gaps, with recovered/eligible counts. "
                  "Unrecovered gaps are censored and excluded from that mean.", "",
                  "## Layer-B precision on V2", "",
                  "Seeds 9000–9009 per family. Position comparison uses posteriors on common tracked samples. "
                  "M1 uses all common post-init predictions. The FP32 prior uses the CV transition in FP32.",
                  "", "| Family | Post. max (px) | Post. RMS (px) | M1 FP32 (px) | M1 FP64 (px) | ΔM1 (px) |",
                  "| --- | ---: | ---: | ---: | ---: | ---: |"])
    for family, gap in summary["fp32_vs_fp64_v2"].items():
        lines.append(f"| {family} | {gap['post_position_max_px']:.8f} | {gap['post_position_rms_px']:.8f} | "
                     f"{gap['M1_fp32_px']:.8f} | {gap['M1_fp64_px']:.8f} | {gap['M1_fp32_minus_fp64_px']:+.8f} |")
    vals = summary["fp32_vs_fp64_v2"].values()
    pos_rms = math.sqrt(sum(x["post_position_rms_px"]**2 * x["position_samples"] for x in vals)
                        / sum(x["position_samples"] for x in vals))
    m1_32, m1_64 = (math.sqrt(sum(x[key]**2 * x["prediction_samples"] for x in vals)
                               / sum(x["prediction_samples"] for x in vals))
                     for key in ("M1_fp32_px", "M1_fp64_px"))
    pos_max = max(x["post_position_max_px"] for x in vals)
    lines.extend(["", f"Pooled FP32 posterior position difference is **{pos_rms:.8f} px RMS**, "
                  f"maximum **{pos_max:.8f} px**. Pooled M1 is {m1_32:.8f} px FP32 and "
                  f"{m1_64:.8f} px FP64 (difference {m1_32-m1_64:+.8f} px).",
                  "", f"Registered full input hash `{manifest['registered_sha256']}` matched. "
                  f"The scored 100-seed prefix has SHA-256 `{manifest['evaluation_sha256']}`.", ""])
    return "\n".join(lines)


def main():
    manifest = json.loads((HERE / "dataset.json").read_text())
    summary = json.loads((HERE / "metrics.json").read_text())
    registered = json.loads((ROOT / "research/experiments/EXP-0001/held-out.json").read_text())
    assert manifest["registered_sha256"] == registered["sha256"]
    assert manifest["registered_family_sha256"] == registered["families"]
    assert manifest["evaluation_sha256"] == summary["dataset_sha256"]
    assert manifest["evaluation_seeds"] == summary["seeds"] == list(range(9000, 9100))
    assert manifest["fp32_seeds"] == list(range(9000, 9010))
    assert summary["float64_agreement"]["pass"]
    assert len(summary["fp32_vs_fp64_v2"]) == 9
    for backend, families in summary["metrics"].items():
        assert set(families) == set(registered["families"]), backend
        for models in families.values():
            for scores in models.values():
                assert scores["M6"]["runs"] == 100
    (HERE / "summary.md").write_text(render(summary, manifest), encoding="utf-8")
    print("PASS manifest and recorded state tolerance, seed counts, and saved metrics")
    print("Rendered from saved results with no filter calls")


if __name__ == "__main__":
    main()
