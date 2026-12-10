"""Identity normalisation shared by the agent and the App. No other dependencies, so the agent can import it."""
from __future__ import annotations

import re
import unicodedata

_INVISIBLE = re.compile(r"[\u200b-\u200f\u202a-\u202e\u2060-\u2069\ufeff\u00ad\u034f\u180e\U000e0000-\U000e007f]")
_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
SERVICE_PREFIX = "service:"


def normalise_identity(who: str | None) -> str:
    """NFKC, drop invisible characters, strip, casefold. Used on BOTH sides of every identity comparison."""
    s = unicodedata.normalize("NFKC", who or "")
    return _INVISIBLE.sub("", s).strip().casefold()


def is_human_identity(who: str) -> bool:
    """A normalised e-mail style identity that is not a service name."""
    return bool(_EMAIL.match(who)) and not who.startswith(SERVICE_PREFIX)


class MissingRequester(ValueError):
    """The endpoint was called without a usable requester identity."""


def requester_from_inputs(custom_inputs) -> str:
    """The human who asked, as forwarded by the App in custom_inputs['requested_by']. No default, no service names."""
    who = normalise_identity((custom_inputs or {}).get("requested_by") if isinstance(custom_inputs, dict) else "")
    if not is_human_identity(who):
        raise MissingRequester("requested_by (the signed-in user's e-mail) is required; nothing was queued.")
    return who
