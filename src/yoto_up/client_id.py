"""Choose which Yoto client ID (app key) to sign in with.

Your own key from https://dashboard.yoto.dev/ is kept outside the source
tree so it is never committed. The first one found wins:

1. an explicit value (e.g. the ``--client-id`` CLI option)
2. the ``YOTO_CLIENT_ID`` environment variable
3. ``client_id.txt`` in the yoto-up config directory (next to tokens.json)
4. the built-in default
"""

import os

from yoto_up.paths import CLIENT_ID_FILE, atomic_write

DEFAULT_CLIENT_ID = "RslORm04nKbhf04qb91r2Pxwjsn3Hnd5"
ENV_VAR = "YOTO_CLIENT_ID"
SETUP_HELP = (
    "Yoto refused this app's client ID. Create your own (free) at "
    "https://dashboard.yoto.dev/ as a public app with the redirect URL "
    "http://localhost:8550/oauth_callback, then run: yoto set-client-id <your-id>"
)


def _read_file() -> str | None:
    try:
        lines = CLIENT_ID_FILE.read_text().splitlines()
    except OSError:
        return None
    return next((s for s in map(str.strip, lines) if s and not s.startswith("#")), None)


def resolve_client_id(explicit: str | None = None) -> str:
    for candidate in (explicit, os.environ.get(ENV_VAR), _read_file()):
        if candidate and (candidate := candidate.strip()):
            return candidate
    return DEFAULT_CLIENT_ID


def save_client_id(value: str) -> None:
    """Store the user's own client ID in the config dir (used by `yoto set-client-id`)."""
    value = (value or "").strip()
    if not value:
        raise ValueError("client ID must not be blank")
    atomic_write(CLIENT_ID_FILE, value + "\n")
    CLIENT_ID_FILE.chmod(0o600)


def explain_auth_error(text: str) -> str:
    """Add setup help to a Yoto auth error that means the client ID was rejected."""
    return f"{text}\n\n{SETUP_HELP}" if "unauthorized_client" in (text or "") else text
