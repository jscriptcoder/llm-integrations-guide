"""Human approvals for actions the agent may propose but not perform alone."""

import hashlib
import hmac
import json
from collections.abc import Callable, Iterable
from dataclasses import asdict, dataclass

from support_agent.messages import ToolUse
from support_agent.session import Principal

LIFETIME_SECONDS = 300


@dataclass(frozen=True)
class PendingAction:
    call: ToolUse
    principal: Principal
    effect: str  # what will really happen, built from our data and not the model's words


class Approvals:
    def __init__(self, *, key: bytes, now: Callable[[], float]) -> None:
        self._key = key
        self._now = now

    def sign(self, action: PendingAction) -> str:
        expires = str(int(self._now()) + LIFETIME_SECONDS)
        return f"{expires}.{self._signature(action, expires)}"

    def sign_all(self, actions: Iterable[PendingAction]) -> dict[str, str]:
        return {action.call["id"]: self.sign(action) for action in actions}

    def is_valid(self, token: str, action: PendingAction) -> bool:
        if not token.isascii():  # compare_digest rejects non-ASCII text
            return False
        expires, _, signature = token.partition(".")
        expected = self._signature(action, expires)
        if not hmac.compare_digest(signature, expected):
            return False
        return self._now() < int(expires)  # safe to parse: we signed it

    def _signature(self, action: PendingAction, expires: str) -> str:
        # Covers everything the person saw, so nothing can change between yes and run.
        payload = json.dumps(
            [action.call, asdict(action.principal), action.effect, expires], sort_keys=True
        )
        return hmac.new(self._key, payload.encode(), hashlib.sha256).hexdigest()
