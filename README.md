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

1. **Create a gate** — `create_gate(gate_id, title, criteria)` where
   `criteria` is a pipe-separated list (max 8). Criteria are frozen at
   creation, so the goalposts cannot move after delivery.
2. **Submit evidence** — `submit_evidence(gate_id, evidence_url)`
   attaches a public URL (repo, report, deployed app, …). It can be
   replaced until adjudication.
3. **Adjudicate** — `adjudicate(gate_id)` runs the non-deterministic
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
)

# 2. Deliverer submits evidence
submit_evidence("logo-v1", "https://example.com/delivery/logo-v1")

# 3. Anyone triggers adjudication; verdict lands on-chain
adjudicate("logo-v1")
get_verdict("logo-v1")   # "accepted" | "rejected" | "inconclusive"
```

## Deployment (Studionet)

- Contract: `contracts/acceptance_gate.py`
- Address: `0xDd910162415142A8681E2E3D14927c7e10e67b5C`
- Deploy transaction: `0x2159ddffe167317932115cbc9aa4e13f08dda8e86d6e44301ae9312d35e4a152`
- Live verification: a demo gate judging this README against three
  documentation criteria returned verdict `accepted` with 3/3 criteria
  passing (adjudicate transaction
  `0xe5cf6e30da05c0340ed87127df3391dac13c073544f85ee1f43364c39fec2bcc`).

## Tests

Deterministic logic (criteria parsing, judgment normalization, the
equivalence rule) is unit-tested with a stubbed GenVM module:

```bash
python3 tests/test_acceptance_gate.py
# or: python3 -m pytest tests/ -q
```

## License

MIT
