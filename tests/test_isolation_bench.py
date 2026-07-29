"""The bench must reproduce our claims from the certs — and must FAIL when they don't hold.

Provenance for every figure asserted below:
  results/data/statefabric/gpu/inengine_weave.json   (the 208 / 0 / 208 data-path contrast)
  results/data/statefabric/gpu/timing_oracle_apc.json (the AUCs and their intervals)
Both are registered in oss/provenance.py::CLAIMS. Corrections: oss/AUDIT.md F3/F5/F6.
"""
import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src"))
import isolation_bench as ib  # noqa: E402


def test_verify_passes_on_the_shipped_certs():
    assert ib.main(["--verify"]) == 0


def test_data_path_contrast_is_the_published_one():
    fails = ib.check_data_path(verbose=False)
    assert fails == [], fails
    c = ib.load(ib.WEAVE)
    assert c["apc_probe"]["evilcorp_cached_tokens_with_apc_on"] == 208
    assert c["salt_close"]["cross_tenant_cached_tokens"] == 0
    assert c["salt_close"]["same_tenant_cached_tokens"] == 208


def test_hanley_mcneil_ci_matches_the_stored_interval():
    c = ib.load(ib.TIMING)
    s = c["arms"]["salted"]
    lo, hi = ib.auc_ci(s["auc_attacker_advantage"], s["n_hit_candidate"], s["n_control"])
    assert (round(lo, 3), round(hi, 3)) == (0.321, 0.651)


def test_the_salted_null_is_reported_as_underpowered():
    """The whole point: the upper bound must be shown reaching the pre-registered threshold."""
    c = ib.load(ib.TIMING)
    s = c["arms"]["salted"]
    _, hi = ib.auc_ci(s["auc_attacker_advantage"], s["n_hit_candidate"], s["n_control"])
    assert hi < ib.PREREG_ORACLE_AUC, "the null would not have been declared closed"
    assert hi > 0.60, ("the interval must be wide enough that we report it as underpowered — if this "
                       "ever tightens below 0.60, the honest-limits text needs revisiting")


def test_a_leak_that_did_not_close_is_caught(monkeypatch):
    """A benchmark that cannot fail is a press release. Prove it fails."""
    real = ib.load

    def fake(path):
        d = real(path)
        if path == ib.WEAVE:
            d["salt_close"]["cross_tenant_cached_tokens"] = 208   # isolation did NOT hold
        return d

    monkeypatch.setattr(ib, "load", fake)
    fails = ib.check_data_path(verbose=False)
    assert any("isolation FAILED" in f for f in fails), fails


def test_same_tenant_regression_is_caught(monkeypatch):
    """Refusing everything would 'isolate' vacuously — that must not pass."""
    real = ib.load

    def fake(path):
        d = real(path)
        if path == ib.WEAVE:
            d["salt_close"]["same_tenant_cached_tokens"] = 0      # reuse destroyed
        return d

    monkeypatch.setattr(ib, "load", fake)
    fails = ib.check_data_path(verbose=False)
    assert any("same-tenant reuse NOT preserved" in f for f in fails), fails


def test_honest_limits_retract_zero_cache_cost():
    joined = " ".join(ib.LIMITS).lower()
    assert "zero cache cost" in joined and "retracted" in joined
    assert "safekv" in joined, "the corrected SafeKV comparison must ship with the tool"
    assert "untested" in joined, "continuous batching must be disclosed as untested"


@pytest.mark.parametrize("auc,n,expect_wide", [(0.5, 24, True), (0.5, 2400, False)])
def test_ci_narrows_with_n(auc, n, expect_wide):
    lo, hi = ib.auc_ci(auc, n, n)
    assert ((hi - lo) > 0.25) == expect_wide
