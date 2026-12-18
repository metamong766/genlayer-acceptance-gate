# AcceptanceGate

A reusable GenLayer Intelligent Contract primitive for **criteria-based
delivery adjudication**: freeze acceptance criteria on-chain, submit an
evidence URL, and let validators reach consensus on whether the work
meets the criteria.

Escrows, bounty boards, and agent marketplaces all need the same
missing piece — a shared, enforceable answer to *"was this delivered as
agreed?"* when the agreement is written in natural language and the
evidence lives on the web. AcceptanceGate is that piece, as a standalone
contract other contracts can read.

## How it works

1. **Create a gate** — `create_gate(gate_id, title, criteria, deliverer)`
   where `criteria` is a pipe-separated list (max 8) and `deliverer` is
   the only address allowed to submit evidence. Criteria and the
   designated deliverer are frozen at creation, so the goalposts cannot
   move after delivery and nobody else can substitute evidence.
2. **Submit evidence** — `submit_evidence(gate_id, evidence_url)`
   attaches a public URL (repo, report, deployed app, …). Only the
   designated deliverer may attach or replace it, until adjudication.
3. **Adjudicate** — `adjudicate(gate_id)`, callable by the gate creator
   or the designated deliverer, runs the non-deterministic
   block: validators fetch the evidence and judge every criterion as
   `pass`, `fail`, or `unclear`.
4. **Read the verdict** — `get_verdict(gate_id)` returns `accepted`
   (all criteria pass), `rejected` (at least one fails), or
   `inconclusive` (no fails, but some criteria could not be settled).
   `get_gate(gate_id)` returns the full JSON record, including the
   per-criterion results. An escrow contract can gate fund release on
   this verdict.

## Consensus / equivalence design

The leader's free-form reasoning never enters consensus. The
non-deterministic block returns only a small comparable shape — the
verdict enum plus a pass count — derived deterministically from the
per-criterion results.

Validators **do not trust the leader**. Each validator independently
re-fetches the evidence and re-judges it, then accepts the leader's
result only if:

- the verdict is identical, and
- the pass count is within one criterion of its own count.

That tolerance absorbs LLM noise on borderline criteria without ever
letting the decision itself flip. Off-vocabulary LLM output is rejected
by normalization before it can be proposed, and the evidence page is
treated as untrusted data: the prompt forbids following instructions
inside it, and the output vocabulary is fixed regardless.

State transitions (`create_gate`, `submit_evidence`, recording the
verdict) are deterministic and happen outside the non-deterministic
block; only evidence fetching and judging happen inside it.

## Usage

```python
# 1. Freeze the criteria
create_gate(
    "logo-v1",
    "Logo design delivery",
    "SVG and PNG files are provided|"
    "The design uses the agreed brand colors|"
    "A usage guide is included",
    "0x0000000000000000000000000000000000000002",  # designated deliverer
)

# 2. The designated deliverer (and only they) submits evidence
submit_evidence("logo-v1", "https://example.com/delivery/logo-v1")

# 3. Creator or deliverer triggers adjudication; verdict lands on-chain
adjudicate("logo-v1")
get_verdict("logo-v1")   # "accepted" | "rejected" | "inconclusive"
```

## Deployment (Studionet)

- Contract: `contracts/acceptance_gate.py`
- Address: `0x382C1865f7929D8A8E92A4F337F28737844Eaf14`
- Deploy transaction: `0x05b85d1be2576e53d24ea99f52c9c163748874168948c1dadec46112ca5c46ab`
- Live verification (2026-12-19): a demo gate judging this README
  against three documentation criteria returned verdict `accepted`
  with 3/3 criteria passing (adjudicate transaction
  `0xd2c239267b7c8e8d17ced5fe2d34639313d1b291ed5c0fa4a3c9593790f066e1`).
- Authorization fix (2026-12-19): `create_gate` now records a
  designated `deliverer` (validated and lowercased), and only that
  sender may attach or replace evidence; only the creator or the
  designated deliverer may adjudicate. Previously any unrelated caller
  could replace the deliverer's evidence URL before adjudication —
  `submit_evidence` checked status and URL scheme, not sender — and
  get the gate permanently rejected on substitute evidence. Verified
  live on this deployment: on gate `deliverer-auth-check`, whose
  designated deliverer is a different address, the creator's
  `submit_evidence` attempt was rejected and the gate's
  `evidence_url` stayed empty with status `open`.
- Bug fix (2026-12-17, still verified live on this deployment):
  `submit_evidence` and `adjudicate` strip `gate_id` before both
  lookup and write, matching `create_gate` and the getters.
  Previously `adjudicate(" g ")` wrote the verdict under the padded
  key while getters read `"g"`, leaving the verdict blank and
  allowing re-adjudication. Verified live: evidence submitted under
  `padded-gate-check`, adjudicated via `" padded-gate-check "`
  (transaction
  `0x93957fb8b5e11e1d3c4490484f7fd3de321211bebe2d830e83edad8fbfe659b8`),
  verdict `accepted` readable under both spellings, and a second
  adjudication attempt was rejected. Regression tests cover both
  fixes.
- Earlier deployments `0x80FDC6C18995e5938e09b0162D576E08F3b0b9CA` and
  `0xDd910162415142A8681E2E3D14927c7e10e67b5C` are buggy versions
  (unauthorized evidence replacement, and the padded gate_id bug
  respectively); do not use them as evidence.

## Tests

Deterministic logic (criteria parsing, judgment normalization, the
equivalence rule, gate_id normalization, and deliverer authorization
for evidence submission and adjudication) is unit-tested with a
stubbed GenVM module (14 tests):

```bash
python3 tests/test_acceptance_gate.py
# or: python3 -m pytest tests/ -q
```

## License

MIT
