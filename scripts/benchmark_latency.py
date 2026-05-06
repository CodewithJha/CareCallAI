#!/usr/bin/env python3
"""Compute latency percentiles (PRD: P95 end-of-speech → first audio ≤ 450 ms).

Live pipeline timings come from Pipecat metrics / ``CallLog`` rows.
This script validates statistical helpers used in CI gates.
"""

from __future__ import annotations


def percentile(sorted_vals: list[float], p: float) -> float:
    if not sorted_vals:
        return 0.0
    if p <= 0:
        return sorted_vals[0]
    if p >= 100:
        return sorted_vals[-1]
    k = (len(sorted_vals) - 1) * (p / 100.0)
    f = int(k)
    c = min(f + 1, len(sorted_vals) - 1)
    return sorted_vals[f] + (sorted_vals[c] - sorted_vals[f]) * (k - f)


def main():
    import argparse

    p = argparse.ArgumentParser()
    p.add_argument("--ci-gate-ms", type=float, default=450.0)
    p.add_argument(
        "samples",
        nargs="*",
        type=float,
        default=[120, 140, 160, 180, 200, 220, 240, 260, 280, 300, 320, 340, 360, 380, 400, 420, 440],
        help="Latency samples in milliseconds",
    )
    args = p.parse_args()
    s = sorted(args.samples)
    p50 = percentile(s, 50)
    p95 = percentile(s, 95)
    p99 = percentile(s, 99)
    print(f"n={len(s)} p50={p50:.1f}ms p95={p95:.1f}ms p99={p99:.1f}ms")
    if p95 > args.ci_gate_ms:
        raise SystemExit(f"P95 {p95:.1f}ms exceeds gate {args.ci_gate_ms}ms")


if __name__ == "__main__":
    main()
