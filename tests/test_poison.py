import asyncio, json
import pytest
from healring.poison import ValidationError, recv_loop, recv_loop_naive


def msg(**kw):
    return json.dumps(kw).encode()

GOOD1 = msg(sender="a", kind="chunk", id=1)
GOOD2 = msg(sender="a", kind="chunk", id=2)
POISON = msg(sender="mini", kind="chunk")          # missing id
GARBAGE = b"\xff\xfenot json"


async def feed(items):
    for i in items:
        yield i


def run(coro):
    return asyncio.run(coro)


def drive(loop_fn, items):
    got, log = [], []
    async def go():
        async def handler(m):
            got.append(m["id"])
        await loop_fn(feed(items), handler, log.append)
    return got, log, go


def test_naive_loop_dies_on_one_poison_message():
    got, log, go = drive(recv_loop_naive, [GOOD1, POISON, GOOD2])
    with pytest.raises(ValidationError):
        run(go())
    assert got == [1]            # the good message after the poison one never arrives


def test_loop_survives_poison_and_delivers_next_good_message():
    got, log, go = drive(recv_loop, [GOOD1, POISON, GOOD2])
    run(go())
    assert got == [1, 2]


def test_poison_is_logged_with_sender():
    got, log, go = drive(recv_loop, [POISON])
    run(go())
    assert len(log) == 1 and log[0].startswith("POISON sender=mini ")


def test_undecodable_bytes_are_dropped_with_unknown_sender():
    got, log, go = drive(recv_loop, [GARBAGE, GOOD1])
    run(go())
    assert got == [1] and log[0].startswith("POISON sender=unknown ")


def test_same_poison_resent_is_dropped_every_time():
    got, log, go = drive(recv_loop, [POISON, GOOD1, POISON, GOOD2, POISON])
    run(go())
    assert got == [1, 2] and len(log) == 3


def test_handler_bugs_are_not_swallowed():
    async def go():
        async def handler(m):
            raise RuntimeError("handler bug")
        await recv_loop(feed([GOOD1]), handler, lambda s: None)
    with pytest.raises(RuntimeError):
        run(go())
