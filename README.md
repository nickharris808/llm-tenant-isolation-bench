# llm-tenant-isolation-bench

**A cross-tenant isolation result you can recompute yourself — no GPU, no network, about a
second.**

[![tests](https://github.com/nickharris808/llm-tenant-isolation-bench/actions/workflows/tests.yml/badge.svg)](https://github.com/nickharris808/llm-tenant-isolation-bench/actions/workflows/tests.yml)
[![License](https://img.shields.io/badge/license-Apache--2.0-blue.svg)](LICENSE)
[![Python](https://img.shields.io/badge/python-3.9%2B-blue.svg)](https://www.python.org/)
[![Dependencies](https://img.shields.io/badge/dependencies-none-brightgreen.svg)](pyproject.toml)

Cross-tenant KV-cache isolation is asserted far more often than it is demonstrated, and almost
never in a form a buyer can re-derive. This ships the certificates, recomputes every figure from
the values recorded in them, and **exits 1 if any disagrees** — on a laptop, offline, in about a
second.

It also reports the **confidence interval on each null**, which is the field's standard blind
spot: "no leak detected" and "we could not have detected a leak" produce the same clean-looking
result, and only the interval tells them apart.

**Not yet on PyPI.** The command below is the one that works today. It installs from this repository, pinned to a tag.

```bash
pip install "git+https://github.com/nickharris808/llm-tenant-isolation-bench@v0.1.0"
```

`pip install llm-tenant-isolation-bench` is the intended command once the name is published. **It 404s today**, which is why it is not the first step above. The tag is pinned rather than `@main` so a reader installs the exact code this README documents.

## Why this exists

A benchmark whose headline you cannot recompute is a press release.

This reads the certificates we publish, recomputes each number from the values actually recorded
in them, and **fails if any disagrees**. No GPU, no network, no engine — so a reviewer can falsify
us in about a second, which is the only reason to believe the numbers at all.

It also recomputes the Hanley–McNeil interval on the salted arm and reports that the interval
reaches the threshold we said we cleared — our own null is underpowered at this sample size, and
the tool says so rather than leaving a reader to assume otherwise. That disclosure is the
demonstration: a harness that will not report a limit in its authors' own headline number is not
one you should point at a vendor's.

## Provenance

Every figure here resolves through `oss/provenance.py` to a committed certificate: the 208 → 0
data-path contrast to `results/data/statefabric/gpu/inengine_weave.json` (registered as
`cross_tenant_tokens_unsalted` / `cross_tenant_tokens_salted`), the AUCs to
`gpu/timing_oracle_apc.json` (`timing_auc_unsalted` / `timing_auc_salted`). Both are bundled under
`fixtures/`, so `--verify` recomputes them with no parent repository.

The bundled copies carry every **measured value** unchanged. Two strings that named an internal
module and a compiled artifact were **redacted** from the published copy — they point at the
licensed implementation and at no number this tool verifies. The fixture says so in a
`_PUBLISHED_COPY_NOTE` field.

## Install

**Not yet on PyPI.** The command below is the one that works today. It installs from this repository, pinned to a tag.

```bash
pip install "git+https://github.com/nickharris808/llm-tenant-isolation-bench@v0.1.0"
```

`pip install llm-tenant-isolation-bench` is the intended command once the name is published. **It 404s today**, which is why it is not the first step above. The tag is pinned rather than `@main` so a reader installs the exact code this README documents.

## 30-second quickstart

```bash
llm-tenant-isolation-bench --verify    # exit 1 if any published figure fails to reproduce
llm-tenant-isolation-bench --report    # the full result, with honest limits attached
```

## Worked example

```console
$ llm-tenant-isolation-bench --report
ARM 1 — data path (cross-tenant KV reuse)
    unsalted, cross-tenant served ... 208
    salted,   cross-tenant served ... 0
    salted,   same-tenant served ... 208
    => leak reproduced (208), closed under salting (0), same-tenant reuse preserved (208). OK

ARM 2 — timing oracle (distinguisher advantage, never throughput)
    unsalted  AUC=1.0    95% CI=[1.000, 1.000]  n=24/24  oracle_present=True
    salted    AUC=0.4861 95% CI=[0.321, 0.651]  n=24/24  oracle_present=False

    HONEST READING: the salted null EXCLUDES an oracle of AUC >= 0.7;
    it does NOT exclude a weaker exploitable one (upper bound 0.651).
```

That `HONEST READING` block is the point. The salted point estimate is 0.486 — comfortably chance.
The **interval runs to 0.651**, against a pre-registered oracle threshold of 0.70. So the result
excludes a *strong* oracle and does **not** exclude a usable one, and the tool says so on every
run rather than letting the point estimate speak alone.

> **Correction (this README was wrong).** An earlier version of this block showed an extra line —
> `^ NOTE: the upper bound reaches the 0.7 oracle threshold.` — that the tool does not print here,
> and which was false anyway: 0.651 does not reach 0.70. That line only fires when the interval
> genuinely crosses the threshold. The `HONEST READING` block above is the real output and carries
> the same caution accurately. Found while adding `--json`, by diffing the machine output against
> the human one.

## Machine-readable output

```console
$ llm-tenant-isolation-bench --json
{
  "artifact": "llm_tenant_isolation_bench",
  "verdict": "PASS",
  "exit_code": 0,
  "data_path": {
    "unsalted_cross_tenant_cached_tokens": 208,
    "salted_cross_tenant_cached_tokens": 0,
    "salted_same_tenant_cached_tokens": 208
  },
  "timing_oracle": {
    "prereg_oracle_auc_threshold": 0.7,
    "unsalted": {"auc": 1.0, "n_hit_candidate": 24, "n_control": 24,
                 "oracle_present": true, "auc_95ci": [1.0, 1.0]},
    "salted":   {"auc": 0.4861, "n_hit_candidate": 24, "n_control": 24,
                 "oracle_present": false, "auc_95ci": [0.3212, 0.651]}
  },
  "failures": [],
  "honest_limits": ["..."]
}
```

The **interval and the honest limits travel in the JSON**, not only in the prose. A dashboard that
reads `auc: 0.4861` and stops there would draw a stronger conclusion than the measurement
supports; `auc_95ci` and `honest_limits` are in the payload so that is a choice rather than an
accident. Both the human and JSON renderings come from one `verify_data()` call, so they cannot
disagree — which is how the missing-`NOTE` defect above was caught.

## Honest limits

The tool prints eight of these on every `--report`. The load-bearing ones:

- **The data-path arm is n = 1 per condition**, on `opt-125m`, a 125M toy model.
- **"Zero cache cost" is retracted.** Same-tenant reuse is preserved, but the cost of
  tenant-salting *is* the cross-tenant sharing it eliminates — and the measured workload contains
  none of it.
- **`cache_salt` is vLLM's own documented API**, and the vendor docs already claim both the
  timing-attack prevention and the no-performance-cost property. We contribute the measurement and
  the fail-closed binding, not the mechanism.
- **Static co-batching only.** Continuous/dynamic batching is untested.
- **The unsalted AUC of 1.00 hands the attacker the victim's exact strings**, so it is an upper
  bound on oracle strength, not a reproduction of the published attack's difficulty.

## Scanning your own stack

This verifies *our* certificates. To probe your own serving stack — with the residency precondition
that refuses to report a meaningless null — use [`kvleak`](https://github.com/nickharris808/kvleak).

## The commercial edition

This benchmark, and the scanner, are the **diagnosis**, and both are free.

The **fix** — binding a partition key to an authenticated principal at the admission decision, the
ordered composite key, the separator hardening — is covered by filed claims and licensed
separately.

**Reading is free. The fix is licensed.**

## Licence

Apache-2.0 · **CLEAN**. Baseline result: [`results/baseline.json`](results/baseline.json).

<!-- HONEST-SCOPE -->
## Honest scope — what a passing run proves, and what it does not

The two halves are inseparable. A tool that states only the first half is marketing.

**It proves:**

- that our published isolation figures follow from the certificates, intervals included

**It does NOT prove:**

- that YOUR stack is isolated — use kvleak for that
- that the salted null excludes a usable oracle: it excludes AUC >= 0.70, and the interval still runs to 0.651
- anything about continuous/dynamic batching, which is untested

Full CLI reference, generated from `--help`: [`docs/CLI.md`](docs/CLI.md)
<!-- /HONEST-SCOPE -->

## Contributing

Bug reports and pull requests welcome — see [CONTRIBUTING.md](CONTRIBUTING.md).

**A false accusation is a defect of equal severity to a missed detection.** If this tool flags something correct, open an issue with the input and the verdict you expected: over-refusal trains people to bypass refusals, which destroys the tool.

Citation metadata is in [CITATION.cff](CITATION.cff).

<!-- PORTFOLIO -->
---

## The rest of the portfolio

24 artifacts, one idea: **a measurement you cannot check is a press release.** Every tool
here reports; none of them gates.

**Tools**

| | |
|---|---|
| [`abstain-bench`](https://github.com/nickharris808/abstain-bench) | how often does a verifier pass input it could not check? |
| [`evidence`](https://github.com/nickharris808/evidence) | run the whole portfolio over your repo — the weakest leg, never the mean |
| [`floorgen`](https://github.com/nickharris808/floorgen) | what must your system remember? an exact lower bound |
| [`formal-proof-mcp`](https://github.com/nickharris808/formal-proof-mcp) | a proof kernel for your coding agent |
| [`gatecount`](https://github.com/nickharris808/gatecount) | exactly how many states does removing this check admit? |
| [`gridlock`](https://github.com/nickharris808/gridlock) | certify a wait-for relation cannot wedge |
| [`honestbench`](https://github.com/nickharris808/honestbench) | measure your CI's escape rate |
| [`kvleak`](https://github.com/nickharris808/kvleak) | cross-tenant leak scanner |
| [`kvprobe`](https://github.com/nickharris808/kvprobe) | model-substitution detector with a measured FPR |
| [`preregister`](https://github.com/nickharris808/preregister) | refuses to seal a plan whose conclusion is already fixed |
| [`proof-carrying-ci`](https://github.com/nickharris808/proof-carrying-ci) | the whole portfolio as one CI check, with SARIF |
| [`proof-to-code-drift`](https://github.com/nickharris808/proof-to-code-drift) | fail the build when the proof stops matching |
| [`sf-verify`](https://github.com/nickharris808/sf-verify) | re-derive admission decisions offline |
| [`signoff-cert`](https://github.com/nickharris808/signoff-cert) | certificates that carry their own false-pass bound |
| [`tokencount`](https://github.com/nickharris808/tokencount) | a token count both parties can recompute |

**Benchmarks** — each recomputes one of our own published numbers from its certificate

| | |
|---|---|
| [`illusion-bench`](https://github.com/nickharris808/illusion-bench) | how many broken kernels does your oracle admit? |
| [`kv-reuse-econ-bench`](https://github.com/nickharris808/kv-reuse-econ-bench) | recompute our economics headline |
| [`llm-tenant-isolation-bench`](https://github.com/nickharris808/llm-tenant-isolation-bench) | recompute our isolation figures ← you are here |

**Datasets**

| | |
|---|---|
| [`abstain-corpus`](https://huggingface.co/datasets/nickh007/abstain-corpus) | 32 inputs a verifier must NOT pass |
| [`kv-reuse-econ-traces`](https://huggingface.co/datasets/nickh007/kv-reuse-econ-traces) | per-workload reuse accounting + the closed form |
| [`kv-tenant-isolation-bench`](https://huggingface.co/datasets/nickh007/kv-tenant-isolation-bench) | isolation observations, uninterpretable rows included |
| [`llm-precision-fingerprints`](https://huggingface.co/datasets/nickh007/llm-precision-fingerprints) | precision-labelled logprobs with a negative control |

**Try it in a browser** — no install, no GPU

| | |
|---|---|
| [`tenant-leak-demo`](https://huggingface.co/spaces/nickh007/tenant-leak-demo) | the residency calculator |
| [`wait-for-visualiser`](https://huggingface.co/spaces/nickh007/wait-for-visualiser) | paste a wait-for graph, see the cycle |

### Documentation

Everything above, explained in one place: **<https://nickharris808.github.io/evidence-docs/>** —
the [tutorial](https://nickharris808.github.io/evidence-docs/start/tutorial/),
[what this proves and what it does not](https://nickharris808.github.io/evidence-docs/concepts/what-this-proves/),
and a [CLI reference](https://nickharris808.github.io/evidence-docs/reference/cli/) generated by
running `--help` on every published command.

### The commercial edition

Everything above is **measure-only** and Apache-2.0: it tells you what is true and never acts on
it. The **enforcement** side — binding a partition key at the admission decision, the compiled gate
corpus, and the certificate-*issuing* faucet — is covered by filed patents and licensed separately.

**Reading is free. Enforcing is licensed.**
<!-- /PORTFOLIO -->

<!-- BEGIN VERIFY-IN-TEN-MINUTES (generated by oss/tools/gen_readme_standard.py) -->

## Verify this in ten minutes

### 1. Install the version that exists today

```bash
pip install "git+https://github.com/nickharris808/llm-tenant-isolation-bench@v0.1.0"
```

*not on PyPI; the git tag is pinned so a reader installs the exact code this README documents.*

### 2. Run one command

```bash
llm-tenant-isolation-bench --help
```

Prints how to check this estate's tenant-isolation numbers.

### 3. Where the numbers come from

Numbers in this README carry paths like `results/data/...`. **Those receipts live in a private research monorepo and you cannot open them** — they are cited so you can see exactly what was measured and where, not because the link resolves. What is public, and what you can check yourself, is: this package's own tests and `--selftest`; the benchmarks, which recompute the headline numbers from published inputs; and the Hugging Face datasets, whose every row names the certificate it came from. If a number here matters to you and none of those covers it, treat it as unverified.

---

Version 0.1.0 in the source tree · Apache-2.0 · cite via `CITATION.cff` in this repository · this block is generated by `oss/tools/gen_readme_standard.py` from a measurement of PyPI, the git tags and this tree, and `--check` fails if anyone edits it by hand.

<!-- END VERIFY-IN-TEN-MINUTES -->
