import base64
import json
import time

import pytest

from yoto_up import yoto_api
from yoto_up.yoto_api import YotoAPI


def _jwt(claims):
    body = base64.urlsafe_b64encode(json.dumps(claims).encode()).rstrip(b"=").decode()
    return f"x.{body}.y"


@pytest.fixture
def token_file(tmp_path, monkeypatch):
    path = tmp_path / "tokens.json"
    monkeypatch.setattr(YotoAPI, "TOKEN_FILE", path)
    return path


def _write(path, azp=None):
    claims = {"exp": time.time() + 3600}
    if azp:
        claims["azp"] = azp
    path.write_text(json.dumps({"access_token": _jwt(claims), "refresh_token": "r"}))


def test_keeps_tokens_from_same_client(token_file):
    _write(token_file, azp="mine")
    assert YotoAPI("mine", auto_start_authentication=False).access_token


def test_keeps_tokens_without_client_claim(token_file):
    _write(token_file)
    assert YotoAPI("mine", auto_start_authentication=False).access_token


def test_drops_tokens_from_another_client(token_file):
    _write(token_file, azp="someone-else")
    api = YotoAPI("mine", auto_start_authentication=False)
    assert api.access_token is None and api.refresh_token is None


def test_refresh_rejected_key_explains_fix(token_file, monkeypatch):
    _write(token_file, azp="mine")
    api = YotoAPI("mine", auto_start_authentication=False)

    class Resp:
        is_success = False
        status_code = 403
        text = '{"error":"unauthorized_client"}'

    monkeypatch.setattr(yoto_api.httpx, "post", lambda *a, **k: Resp())
    with pytest.raises(Exception, match="set-client-id"):
        api.refresh_tokens()
