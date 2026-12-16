"""Unit tests for AcceptanceGate's deterministic logic.

The GenVM `genlayer` module only exists inside the runner, so these
tests stub it and exercise the pure functions that define the consensus
shape: criteria parsing, judgment normalization, and the equivalence
rule validators apply. Run with: python3 -m pytest tests/ -q
(or plain `python3 tests/test_acceptance_gate.py`).
"""

import sys
import types

# --- stub the GenVM standard library -----------------------------------
genlayer = types.ModuleType("genlayer")


class _UserError(Exception):
    pass


class _Contract:
    pass


class _Public:
    write = staticmethod(lambda f: f)
    view = staticmethod(lambda f: f)


class _VM:
    UserError = _UserError
    Return = object


class _GL:
    Contract = _Contract
    public = _Public
    vm = _VM


genlayer.gl = _GL
genlayer.TreeMap = dict
genlayer.DynArray = list
genlayer.Address = str
genlayer.u256 = int
sys.modules["genlayer"] = genlayer
sys.path.insert(0, "contracts")

from acceptance_gate import (  # noqa: E402
    _judgments_equivalent,
    _normalize_judgment,
    _parse_criteria,
)


def test_parse_criteria_trims_and_splits():
    assert _parse_criteria(" tests pass | docs updated |") == [
        "tests pass",
        "docs updated",
    ]


def test_parse_criteria_rejects_empty_and_too_many():
    for bad in ["", "  |  ", "|".join(["x"] * 9)]:
        try:
            _parse_criteria(bad)
        except _UserError:
            continue
        raise AssertionError(f"accepted invalid criteria: {bad!r}")


def test_all_pass_is_accepted():
    j = _normalize_judgment({"results": ["pass", "PASS"]}, 2)
    assert j == {"verdict": "accepted", "passes": 2, "results": ["pass", "pass"]}


def test_any_fail_is_rejected():
    j = _normalize_judgment({"results": ["pass", "fail", "unclear"]}, 3)
    assert j["verdict"] == "rejected" and j["passes"] == 1


def test_unclear_without_fail_is_inconclusive():
    j = _normalize_judgment({"results": ["pass", "unclear"]}, 2)
    assert j["verdict"] == "inconclusive"


def test_normalize_rejects_malformed_llm_output():
    for bad in [
        "accepted",
        {},
        {"results": ["pass"]},               # wrong length
        {"results": ["yes", "pass"]},        # off-vocabulary
        {"results": "pass,pass"},            # not a list
    ]:
        try:
            _normalize_judgment(bad, 2)
        except _UserError:
            continue
        raise AssertionError(f"accepted malformed judgment: {bad!r}")


def test_equivalence_requires_same_verdict():
    leader = {"verdict": "accepted", "passes": 3}
    own = {"verdict": "rejected", "passes": 2}
    assert not _judgments_equivalent(leader, own)


def test_equivalence_allows_one_criterion_drift():
    leader = {"verdict": "rejected", "passes": 1}
    assert _judgments_equivalent(leader, {"verdict": "rejected", "passes": 2})
    assert not _judgments_equivalent(leader, {"verdict": "rejected", "passes": 3})


def test_equivalence_rejects_off_enum_leader():
    leader = {"verdict": "hacked", "passes": 3}
    assert not _judgments_equivalent(leader, {"verdict": "accepted", "passes": 3})


if __name__ == "__main__":
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    for t in tests:
        t()
        print(f"ok {t.__name__}")
    print(f"{len(tests)} passed")
