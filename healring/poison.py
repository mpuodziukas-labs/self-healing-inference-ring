"""Class 1: one message that fails validation must not kill the receive loop."""
import json


class ValidationError(Exception):
    def __init__(self, sender, reason):
        super().__init__(reason)
        self.sender, self.reason = sender, reason


def validate(raw):
    try:
        msg = json.loads(raw)
    except ValueError:
        raise ValidationError("unknown", "not json")
    if not isinstance(msg, dict):
        raise ValidationError("unknown", "not an object")
    sender = str(msg.get("sender", "unknown"))
    for key in ("sender", "kind", "id"):
        if key not in msg:
            raise ValidationError(sender, f"missing {key}")
    return msg


async def recv_loop_naive(source, handler, log):
    """The bug: validation errors escape the loop and take the process down."""
    async for raw in source:
        await handler(validate(raw))


async def recv_loop(source, handler, log):
    """The fix: drop and log the poison message with its sender, keep receiving."""
    async for raw in source:
        try:
            msg = validate(raw)
        except ValidationError as e:
            log(f"POISON sender={e.sender} reason={e.reason}")
            continue
        await handler(msg)
