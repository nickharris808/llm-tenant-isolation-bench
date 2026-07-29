"""isolation_bench.py — check our tenant-isolation claims against our own certificates, offline.

WHY THIS EXISTS. A benchmark whose headline you cannot recompute is a press release. This reads the
certificates we publish, recomputes every number we quote from the values actually recorded in them,
and FAILS if any of them disagrees. It needs no GPU, no network, and no engine -- so a reviewer can
falsify us in about a second.

It also does something a marketing benchmark never would: it recomputes the CONFIDENCE INTERVAL on
the salted arm and reports that our own null is UNDERPOWERED. See --report.

Stdlib only.
"""
from __future__ import annotations

__version__ = "0.1.0"

import argparse
import json
import math
import os
import sys

# Inside the package, so `pip install` carries them. A flat module cannot ship package
# data, which is how an earlier layout produced a wheel that installed cleanly and could
# verify nothing at all.
FIXTURES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures")


# The certs live in the parent repo; walk up until we find results/data.
def _find_root(start: str) -> str:
    d = start
    for _ in range(8):
        if os.path.isdir(os.path.join(d, "results", "data")):
            return d
        d = os.path.dirname(d)
    raise SystemExit("could not locate the repo root (no results/data/ within 8 levels)")


try:
    ROOT = _find_root(os.path.dirname(os.path.abspath(__file__)))
except SystemExit:
    ROOT = None          # standalone checkout: the bundled fixtures are authoritative

def _resolve(*parts: str) -> str:
    """Prefer the parent repository's live certificate; fall back to the bundled fixture.

    This benchmark is published as its own repository, where `results/data/` does not exist. The
    bundled fixture under `fixtures/` carries every MEASURED value from the committed certificate,
    so a stranger recomputes the same answer we do. Where a certificate also carried internal
    module paths or the name of a compiled artifact, those strings are redacted in the published
    copy -- they point at the licensed implementation, not at any number this tool checks. In-tree
    the live cert wins, so a change to the real certificate shows up here immediately instead of
    being masked by a stale copy.
    """
    live = os.path.join(ROOT, "results", "data", *parts) if ROOT else None
    if live and os.path.exists(live):
        return live
    return os.path.join(FIXTURES, parts[-1])

WEAVE = _resolve("statefabric", "gpu", "inengine_weave.json")
TIMING = _resolve("statefabric", "gpu", "timing_oracle_apc.json")

# The pre-registered threshold above which the attacker is deemed to have an oracle.
PREREG_ORACLE_AUC = 0.70


def hanley_mcneil_se(auc: float, n1: int, n2: int) -> float:
    """Standard error of an AUC (Hanley & McNeil 1982). Exact under the exponential assumption."""
    q1 = auc / (2.0 - auc)
    q2 = 2.0 * auc * auc / (1.0 + auc)
    var = (auc * (1 - auc) + (n1 - 1) * (q1 - auc ** 2) + (n2 - 1) * (q2 - auc ** 2)) / (n1 * n2)
    return math.sqrt(max(0.0, var))


def auc_ci(auc: float, n1: int, n2: int, z: float = 1.96) -> tuple[float, float]:
    se = hanley_mcneil_se(auc, n1, n2)
    return max(0.0, auc - z * se), min(1.0, auc + z * se)


def load(path: str) -> dict:
    if not os.path.exists(path):
        raise SystemExit(f"missing certificate: {path}")
    return json.load(open(path, encoding="utf-8"))


def check_data_path(verbose: bool = True) -> list[str]:
    """Arm 1 — the data path. Recompute the contrast from the recorded token counts."""
    c = load(WEAVE)
    sc = c.get("salt_close") or c
    # The unsalted control lives in the apc_probe arm: native APC on, no tenant binding.
    cross_unsalted = (c.get("apc_probe") or {}).get("evilcorp_cached_tokens_with_apc_on")
    cross_salted = sc.get("cross_tenant_cached_tokens")
    same_salted = sc.get("same_tenant_cached_tokens")
    fails = []
    if verbose:
        print("ARM 1 — data path (cross-tenant KV reuse)")
        print(f"    unsalted, cross-tenant served ... {cross_unsalted}")
        print(f"    salted,   cross-tenant served ... {cross_salted}")
        print(f"    salted,   same-tenant served ... {same_salted}")
    if cross_unsalted is None or cross_salted is None or same_salted is None:
        fails.append("data-path arm: cert does not record all three token counts")
        return fails
    if not (cross_unsalted > 0):
        fails.append(f"data-path arm: the LEAK was not reproduced (unsalted cross-tenant = {cross_unsalted})")
    if cross_salted != 0:
        fails.append(f"data-path arm: isolation FAILED (salted cross-tenant = {cross_salted}, expected 0)")
    if same_salted != cross_unsalted:
        fails.append(f"data-path arm: same-tenant reuse NOT preserved "
                     f"({same_salted} != {cross_unsalted})")
    if verbose and not fails:
        print(f"    => leak reproduced ({cross_unsalted}), closed under salting (0), "
              f"same-tenant reuse preserved ({same_salted}). OK")
    return fails


def check_timing(verbose: bool = True) -> list[str]:
    """Arm 2 — the timing oracle. Recompute the CI and re-derive the oracle verdict."""
    c = load(TIMING)
    fails = []
    if verbose:
        print("\nARM 2 — timing oracle (distinguisher advantage, never throughput)")
    for arm in ("unsalted", "salted"):
        a = c["arms"][arm]
        auc, n1, n2 = a["auc_attacker_advantage"], a["n_hit_candidate"], a["n_control"]
        lo, hi = auc_ci(auc, n1, n2)
        present = a.get("oracle_present")
        if verbose:
            print(f"    {arm:9s} AUC={auc:<6} 95% CI=[{lo:.3f}, {hi:.3f}]  n={n1}/{n2}  "
                  f"oracle_present={present}")
        # the cert's stored interval, where present, must match what we recompute
        stored = a.get("auc_95ci")
        if stored and (abs(stored[0] - lo) > 5e-4 or abs(stored[1] - hi) > 5e-4):
            fails.append(f"timing arm {arm}: stored CI {stored} != recomputed [{lo:.4f}, {hi:.4f}]")
        # the recorded verdict must follow from the recorded AUC and the pre-registered threshold
        derived = auc >= PREREG_ORACLE_AUC or auc <= (1.0 - PREREG_ORACLE_AUC)
        if present is not None and bool(present) != bool(derived):
            fails.append(f"timing arm {arm}: oracle_present={present} does not follow from "
                         f"AUC={auc} at the pre-registered threshold {PREREG_ORACLE_AUC}")
        if arm == "salted" and hi >= PREREG_ORACLE_AUC and verbose:
            print(f"      ^ NOTE: the upper bound reaches the {PREREG_ORACLE_AUC} oracle threshold.")
    if verbose:
        s = c["arms"]["salted"]
        lo, hi = auc_ci(s["auc_attacker_advantage"], s["n_hit_candidate"], s["n_control"])
        print(f"\n    HONEST READING: the salted null EXCLUDES an oracle of AUC >= {PREREG_ORACLE_AUC};")
        print(f"    it does NOT exclude a weaker exploitable one (upper bound {hi:.3f}).")
    return fails


LIMITS = [
    "STATIC co-batching only. Continuous/dynamic batching -- composition changing mid-decode, which "
    "is the regime the widely-cited reports describe -- is UNTESTED.",
    "cache_salt is vLLM's OWN documented public API. The vendor doc already states it prevents "
    "timing-based inference and does so 'without compromising performance', and RFC #16016 already "
    "recommends per-organization salting. We contribute the MEASUREMENT and the fail-closed binding "
    "at admission -- not the mechanism, not the threat model, not the zero-cost property.",
    "'ZERO CACHE COST' IS RETRACTED. Same-tenant reuse is preserved, but the cost of tenant-salting "
    "IS the cross-tenant sharing it eliminates (shared system prompts, documents, few-shot "
    "preambles) -- and the measured workload contains none of it. Tenant-bound salting is MORE "
    "restrictive than SafeKV (arXiv 2508.08438), which selectively isolates only sensitive blocks "
    "'while recovering most of the performance benefits of global sharing'.",
    "The data-path arm is n = 1 per condition, on opt-125m (a 125M toy). No replicate, no interval.",
    "The timing arms are ONE run each with FIXED arm order (unsalted first, same container). Our own "
    "control medians differ 3.3% BETWEEN arms vs a 0.03% within-arm class separation.",
    "The pre-registered 10% two-sided crop deletes the FAST TAIL -- exactly where a PARTIAL cache hit "
    "would appear -- so it caps the detectable leak rate at >10%, and leaves n=24/class.",
    "The unsalted AUC=1.00 hands the attacker the victim's EXACT strings, so it is an UPPER BOUND on "
    "oracle strength, not a reproduction of the published attack's difficulty (that work audits "
    "black-box APIs where the attacker must GUESS).",
    "The partition removes the CONTENT oracle. Shared-resource contention -- eviction or memory "
    "pressure from another tenant -- is NOT closed.",
]


def verify_data() -> dict:
    """Recompute every published figure and return it as data.

    Both the human report and `--json` render from this, so the two cannot disagree. The
    interval on the salted arm is included deliberately: its UPPER bound reaches the
    pre-registered oracle threshold, and a machine consumer that only reads the point
    estimate would miss exactly the caveat this benchmark exists to surface.
    """
    weave, timing = load(WEAVE), load(TIMING)
    sc = weave.get("salt_close") or weave
    cross_unsalted = (weave.get("apc_probe") or {}).get("evilcorp_cached_tokens_with_apc_on")

    fails = check_data_path(verbose=False) + check_timing(verbose=False)

    d = {
        "artifact": "llm_tenant_isolation_bench",
        "verdict": "PASS" if not fails else "FAIL",
        "exit_code": 0 if not fails else 1,
        "data_path": {
            "unsalted_cross_tenant_cached_tokens": cross_unsalted,
            "salted_cross_tenant_cached_tokens": sc.get("cross_tenant_cached_tokens"),
            "salted_same_tenant_cached_tokens": sc.get("same_tenant_cached_tokens"),
        },
        "timing_oracle": {"prereg_oracle_auc_threshold": PREREG_ORACLE_AUC},
        "failures": fails,
        "honest_limits": list(LIMITS),
    }

    # Read from the SAME keys check_timing() uses. An earlier draft of this function invented
    # its own path into the cert and silently emitted nulls where real numbers existed --
    # a machine-readable output that disagrees with the human one is worse than none.
    for arm in ("unsalted", "salted"):
        a = (timing.get("arms") or {}).get(arm) or {}
        auc = a.get("auc_attacker_advantage")
        n1, n2 = a.get("n_hit_candidate"), a.get("n_control")
        entry = {"auc": auc, "n_hit_candidate": n1, "n_control": n2,
                 "oracle_present": a.get("oracle_present")}
        if auc is not None and n1 and n2:
            lo, hi = auc_ci(float(auc), int(n1), int(n2))
            entry["auc_95ci"] = [round(lo, 4), round(hi, 4)]
            # The caveat that matters, carried in the DATA and not only in the prose: the
            # salted interval's upper bound reaches the pre-registered threshold, so a
            # consumer reading only the point estimate would draw a stronger conclusion
            # than the measurement supports.
            if arm == "salted" and hi >= PREREG_ORACLE_AUC:
                entry["ci_upper_reaches_threshold"] = True
                entry["note"] = (f"the salted null excludes an oracle of AUC >= "
                                 f"{PREREG_ORACLE_AUC}; it does NOT exclude a weaker "
                                 f"exploitable one (upper bound {hi:.3f})")
        d["timing_oracle"][arm] = entry
    return d


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--verify", action="store_true",
                    help="recompute every published figure from the certs; exit 1 on any mismatch")
    ap.add_argument("--report", action="store_true", help="print the full result with honest limits")
    ap.add_argument("--json", action="store_true",
                    help="emit the result as JSON for CI dashboards and downstream tooling")
    args = ap.parse_args(argv)
    if args.json:
        d = verify_data()
        print(json.dumps(d, indent=2))
        return d["exit_code"]
    if not (args.verify or args.report):
        args.report = True

    verbose = args.report
    fails = check_data_path(verbose) + check_timing(verbose)

    if verbose:
        print("\nHONEST LIMITS — read these before citing anything above:")
        for i, lim in enumerate(LIMITS, 1):
            print(f"  {i}. {lim}")
        print("\nFull adversarial audit of these claims: oss/AUDIT.md")

    if fails:
        print("\nFAIL — the certificates do not support the published claims:")
        for f in fails:
            print(f"  - {f}")
        return 1
    print("\nOK — every published isolation figure reproduces from its certificate.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
