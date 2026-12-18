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

    @staticmethod
    def run_nondet_unsafe(leader_fn, validator_fn):
        return leader_fn()


class _Sender:
    as_hex = "0x0000000000000000000000000000000000000001"


class _Message:
    sender_address = _Sender()


class _Page:
    body = b"evidence page"


class _Web:
    @staticmethod
    def get(url):
        return _Page()


class _Nondet:
    web = _Web()

    @staticmethod
    def exec_prompt(prompt, response_format=None):
        return {"results": ["pass"]}


class _GL:
    Contract = _Contract
    public = _Public
    vm = _VM
    message = _Message()
    nondet = _Nondet()


genlayer.gl = _GL
genlayer.TreeMap = dict
genlayer.DynArray = list
genlayer.Address = str
genlayer.u256 = int
sys.modules["genlayer"] = genlayer
sys.path.insert(0, "contracts")

from acceptance_gate import (  # noqa: E402
    AcceptanceGate,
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


CREATOR = "0x0000000000000000000000000000000000000001"
DELIVERER = "0x0000000000000000000000000000000000000002"
STRANGER = "0x0000000000000000000000000000000000000003"


def _set_sender(address):
    genlayer.gl.message.sender_address.as_hex = address


def _new_gate_contract():
    _set_sender(CREATOR)
    contract = AcceptanceGate()
    contract.gates = {}
    contract.gate_ids = []
    return contract


def test_padded_gate_id_writes_under_stripped_key():
    # Regression: adjudicate(' g ') used to write the verdict under the
    # padded key while getters read 'g', leaving the verdict blank and
    # allowing a second adjudication.
    contract = _new_gate_contract()
    contract.create_gate("g", "Delivery", "work is done", CREATOR)
    contract.submit_evidence("g", "https://example.com/evidence")
    contract.adjudicate(" g ")
    assert contract.get_verdict("g") == "accepted"
    assert contract.get_verdict(" g ") == "accepted"
    assert list(contract.gates) == ["g"]
    for padded in ("g", " g "):
        try:
            contract.adjudicate(padded)
        except _UserError:
            continue
        raise AssertionError("gate adjudicated twice")


def test_padded_submit_evidence_writes_under_stripped_key():
    contract = _new_gate_contract()
    contract.create_gate("g", "Delivery", "work is done", CREATOR)
    contract.submit_evidence(" g ", "https://example.com/evidence")
    assert list(contract.gates) == ["g"]
    contract.adjudicate("g")
    assert contract.get_verdict("g") == "accepted"



def test_only_designated_deliverer_can_attach_or_replace_evidence():
    # Regression: submit_evidence used to check only status and URL
    # scheme, so an unrelated caller could replace the deliverer's URL
    # before adjudication and get the gate rejected on substitute
    # evidence.
    contract = _new_gate_contract()
    contract.create_gate("g", "Delivery", "work is done", DELIVERER)
    _set_sender(STRANGER)
    try:
        contract.submit_evidence("g", "https://example.com/substitute")
    except _UserError:
        pass
    else:
        raise AssertionError("stranger attached evidence")
    _set_sender(DELIVERER)
    contract.submit_evidence("g", "https://example.com/real")
    _set_sender(STRANGER)
    try:
        contract.submit_evidence("g", "https://example.com/substitute")
    except _UserError:
        pass
    else:
        raise AssertionError("stranger replaced evidence")
    import json as _json
    assert _json.loads(contract.get_gate("g"))["evidence_url"] == (
        "https://example.com/real"
    )
    # The designated deliverer may still replace their own evidence.
    _set_sender(DELIVERER)
    contract.submit_evidence("g", "https://example.com/final")
    assert _json.loads(contract.get_gate("g"))["evidence_url"] == (
        "https://example.com/final"
    )


def test_deliverer_address_is_normalized_and_validated():
    contract = _new_gate_contract()
    checksummed = "0x00000000000000000000000000000000000000Aa"
    contract.create_gate("g", "Delivery", "work is done", f" {checksummed} ")
    _set_sender(checksummed.lower())
    contract.submit_evidence("g", "https://example.com/real")
    for bad in ["", "deliverer", "0x1234", "0x" + "0" * 40,
                "0x" + "z" * 40]:
        try:
            contract.create_gate("bad", "Delivery", "work is done", bad)
        except _UserError:
            continue
        raise AssertionError(f"accepted invalid deliverer: {bad!r}")


def test_only_creator_or_deliverer_can_adjudicate():
    contract = _new_gate_contract()
    contract.create_gate("g", "Delivery", "work is done", DELIVERER)
    _set_sender(DELIVERER)
    contract.submit_evidence("g", "https://example.com/real")
    _set_sender(STRANGER)
    try:
        contract.adjudicate("g")
    except _UserError:
        pass
    else:
        raise AssertionError("stranger adjudicated the gate")
    _set_sender(CREATOR)
    contract.adjudicate("g")
    assert contract.get_verdict("g") == "accepted"
if __name__ == "__main__":
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    for t in tests:
        t()
        print(f"ok {t.__name__}")
    print(f"{len(tests)} passed")
