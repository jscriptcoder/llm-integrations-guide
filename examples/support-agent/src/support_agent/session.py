"""Who is asking. Comes from the login session, so the model never sees or sets it."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Principal:
    user_id: str
    tenant_id: str  # the company whose data this person may see
