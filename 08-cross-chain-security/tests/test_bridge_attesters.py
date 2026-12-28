"""Module 08 - bridge message encoding, attesters (finality, two RPC sources) and relayer. Test IDs BRG-PY-xx."""

from __future__ import annotations

import dataclasses

import pytest
from app.crypto.bridge import (
    MESSAGE_TYPEHASH,
    BridgeDomain,
    BridgeMessage,
    attest,
    lab_attester_address,
    lab_attester_key,
    recover,
)
from app.services.bridge_relayer import (
    AttesterPolicy,
    AttesterRefused,
    Relayer,
    SimulatedBridgeAttester,
    decode_message_sent,
)
from app.tools import bridge_fixture
from app.tools.bridge_sim import MemoryChain
from eth_utils import keccak

SRC = "0x00000000000000000000000000000000000b0001"
DST = "0x00000000000000000000000000000000000b0002"
ALICE = "0x00000000000000000000000000000000000a11ce"
MALLORY = "0x000000000000000000000000000000000000bad0"
DEPTH = 3


def msg(nonce: int = 1, amount: int = 5_000 * 10**6, **kw) -> BridgeMessage:
    base = dict(
        src_chain_id=31337,
        src_endpoint=SRC,
        dst_chain_id=31338,
        dst_endpoint=DST,
        nonce=nonce,
        sender=ALICE,
        recipient=ALICE,
        amount=amount,
    )
    base.update(kw)
    return BridgeMessage(**base)


def setup(n_attesters: int = 3):
    primary, secondary = MemoryChain(31337, "rpc-1"), MemoryChain(31337, "rpc-2")
    policy = AttesterPolicy(31337, SRC, 31338, DST, DEPTH, 1_000_000 * 10**6)
    attesters = [SimulatedBridgeAttester(n, policy, primary, secondary) for n in range(1, n_attesters + 1)]
    return primary, secondary, attesters


def _topic() -> str:
    from app.crypto.bridge import MESSAGE_SENT_TOPIC

    return MESSAGE_SENT_TOPIC


def test_BRG_PY_01_typehash_matches_solidity_type_string():
    assert MESSAGE_TYPEHASH == keccak(
        text="BridgeMessage(uint256 srcChainId,address srcEndpoint,uint256 dstChainId,address dstEndpoint,"
        "uint64 nonce,address sender,address recipient,uint256 amount)"
    )


def test_BRG_PY_02_id_and_digest_change_with_every_field():
    base = msg()
    variants = [
        dataclasses.replace(base, src_chain_id=31338, dst_chain_id=31337),
        dataclasses.replace(base, src_endpoint=MALLORY),
        dataclasses.replace(base, dst_endpoint=MALLORY),
        dataclasses.replace(base, nonce=2),
        dataclasses.replace(base, sender=MALLORY),
        dataclasses.replace(base, recipient=MALLORY),
        dataclasses.replace(base, amount=base.amount + 1),
    ]
    assert len({base.message_id(), *(v.message_id() for v in variants)}) == len(variants) + 1
    assert len({base.digest(), *(v.digest() for v in variants)}) == len(variants) + 1


def test_BRG_PY_03_messages_outside_the_lab_chains_are_refused():
    with pytest.raises(ValueError):
        msg(src_chain_id=1)
    with pytest.raises(ValueError):
        msg(dst_chain_id=31337)  # same chain
    with pytest.raises(ValueError):
        BridgeDomain(11155111, DST)
    with pytest.raises(ValueError):
        msg(amount=0)


def test_BRG_PY_04_attester_key_derivation_matches_foundry():
    from eth_account import Account

    assert Account.from_key(lab_attester_key(1)).address == lab_attester_address(1)
    m = msg()
    assert recover(m, attest(m, lab_attester_key(2))) == lab_attester_address(2)


def test_BRG_PY_05_attester_signs_only_after_confirmation_depth():
    primary, secondary, (a1, *_rest) = setup()
    m = msg()
    for c in (primary, secondary):
        c.emit(m)  # depth 1
    obs = decode_message_sent(primary.logs(SRC, _topic(), 0, 99)[0], 31337)
    with pytest.raises(AttesterRefused) as e:
        a1.sign(obs)
    assert e.value.code == "FINALITY"
    for c in (primary, secondary):
        c.mine(DEPTH - 1)
    assert recover(m, a1.sign(obs)) == a1.address


def test_BRG_PY_06_lagging_secondary_source_holds_back_the_signature():
    primary, secondary, (a1, *_rest) = setup()
    m = msg()
    primary.emit(m)
    primary.mine(DEPTH)
    secondary.emit(m)  # the second RPC has only just seen it
    obs = decode_message_sent(primary.logs(SRC, _topic(), 0, 99)[0], 31337)
    with pytest.raises(AttesterRefused) as e:
        a1.sign(obs)
    assert e.value.code == "FINALITY"


def test_BRG_PY_07_sources_that_disagree_block_the_attestation():
    primary, secondary, (a1, *_rest) = setup()
    m = msg()
    primary.emit(m)
    primary.mine(DEPTH)
    secondary.fork = 99  # a different chain history on the second source: no such log, other block hashes
    secondary.mine(DEPTH + 1)
    obs = decode_message_sent(primary.logs(SRC, _topic(), 0, 99)[0], 31337)
    with pytest.raises(AttesterRefused) as e:
        a1.sign(obs)
    assert e.value.code == "RPC_MISMATCH"
    assert a1.audit_log[-1].outcome == "RPC_MISMATCH"


def test_BRG_PY_08_reorg_after_observation_drops_the_message():
    primary, secondary, (a1, *_rest) = setup()
    m = msg()
    for c in (primary, secondary):
        c.emit(m)
    obs = decode_message_sent(primary.logs(SRC, _topic(), 0, 99)[0], 31337)
    for c in (primary, secondary):
        c.reorg(obs.block_number)  # the block with the event is replaced on both sources
        c.mine(DEPTH)
    with pytest.raises(AttesterRefused) as e:
        a1.sign(obs)
    assert e.value.code == "REORGED"
    assert primary.logs(SRC, _topic(), 0, 99) == []


def test_BRG_PY_09_forged_log_id_wrong_route_and_limit_refused():
    primary, secondary, (a1, a2, a3) = setup()
    m = msg()
    for c in (primary, secondary):
        c.emit(m, log_id=keccak(text="forged"))
        c.mine(DEPTH)
    obs = decode_message_sent(primary.logs(SRC, _topic(), 0, 99)[0], 31337)
    with pytest.raises(AttesterRefused) as e:
        a1.sign(obs)
    assert e.value.code == "ID_MISMATCH"
    other = dataclasses.replace(obs, message=dataclasses.replace(m, dst_endpoint=MALLORY))
    with pytest.raises(AttesterRefused) as e:
        a2.sign(other)
    assert e.value.code == "ROUTE"
    big = msg(amount=2_000_000 * 10**6)
    big_obs = dataclasses.replace(obs, message=big, log_id=big.message_id())
    with pytest.raises(AttesterRefused) as e:
        a3.sign(big_obs)
    assert e.value.code == "LIMIT"


def test_BRG_PY_10_each_message_is_signed_once():
    primary, secondary, (a1, *_rest) = setup()
    for c in (primary, secondary):
        c.emit(msg())
        c.mine(DEPTH)
    obs = decode_message_sent(primary.logs(SRC, _topic(), 0, 99)[0], 31337)
    a1.sign(obs)
    with pytest.raises(AttesterRefused) as e:
        a1.sign(obs)
    assert e.value.code == "ALREADY_SIGNED"


def test_BRG_PY_11_relayer_needs_threshold_and_sorts_attestations():
    primary, secondary, attesters = setup()
    for c in (primary, secondary):
        c.emit(msg(nonce=1))
        c.emit(msg(nonce=2))
        c.mine(DEPTH)
    relayer = Relayer(primary, SRC, attesters, threshold=2)
    found = relayer.scan()
    assert [o.message.nonce for o in found] == [1, 2]
    assert relayer.scan() == []  # nothing new
    d = relayer.collect(found[0])
    assert d is not None and len(d.attestations) == 3
    assert d.attesters == sorted(d.attesters, key=lambda a: int(a, 16))
    assert [recover(d.message, s) for s in d.attestations] == d.attesters
    # Two attesters already signed message 2 elsewhere: below threshold, no delivery.
    for a in attesters[:2]:
        a.sign(found[1])
    assert relayer.collect(found[1]) is None


def test_BRG_PY_12_cross_language_fixture_is_current():
    committed = bridge_fixture.FIXTURE_PATH.read_text(encoding="utf-8")
    assert committed == bridge_fixture.render(), "run: uv run python -m app.tools.bridge_fixture"
