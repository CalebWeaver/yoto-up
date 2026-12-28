"""Choose which Yoto client ID (app key) to sign in with.

Your own key from https://dashboard.yoto.dev/ is kept outside the source
tree so it is never committed. The first one found wins:

1. an explicit value (e.g. the ``--client-id`` CLI option)
2. the ``YOTO_CLIENT_ID`` environment variable
3. ``client_id.txt`` in the yoto-up config directory (next to tokens.json)
4. the built-in default
"""

import os

from yoto_up.paths import CLIENT_ID_FILE

DEFAULT_CLIENT_ID = "RslORm04nKbhf04qb91r2Pxwjsn3Hnd5"
ENV_VAR = "YOTO_CLIENT_ID"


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
