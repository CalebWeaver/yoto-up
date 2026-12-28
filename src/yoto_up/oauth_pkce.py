"""Browser sign-in for Yoto using the OAuth authorization code + PKCE flow.

Local replacement for a module missing from upstream commit b713251
(https://github.com/xkjq/yoto-up/issues/10). Follows
https://yoto.dev/authentication/headless-cli-auth/
"""

import base64
import hashlib
import secrets
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs, urlencode, urlsplit

import httpx

AUTHORIZE_URL = "https://login.yotoplay.com/authorize"
TOKEN_URL = "https://login.yotoplay.com/oauth/token"
AUDIENCE = "https://api.yotoplay.com"
SCOPE = "offline_access family:library:view user:content:manage"
CALLBACK_PORT = 8550
CALLBACK_PATH = "/oauth_callback"
REDIRECT_URI = f"http://localhost:{CALLBACK_PORT}{CALLBACK_PATH}"


class AuthFlowError(Exception):
    """Sign-in was refused or could not be completed."""


def make_pkce_pair():
    verifier = secrets.token_urlsafe(64)
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    return verifier, base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")


def build_authorization_url(client_id, challenge, state):
    return f"{AUTHORIZE_URL}?" + urlencode(
        {
            "audience": AUDIENCE,
            "scope": SCOPE,
            "response_type": "code",
            "client_id": client_id,
            "code_challenge": challenge,
            "code_challenge_method": "S256",
            "redirect_uri": REDIRECT_URI,
            "state": state,
        }
    )


def _make_handler(state, result):
    class Handler(BaseHTTPRequestHandler):
        timeout = 5  # do not let an idle browser connection block the loop

        def do_GET(self):
            parts = urlsplit(self.path)
            query = {k: v[0] for k, v in parse_qs(parts.query).items()}
            # Ignore anything that is not the answer to this sign-in attempt.
            if parts.path != CALLBACK_PATH or not secrets.compare_digest(
                query.get("state", "").encode(), state.encode()
            ):
                self._reply(404, "Not found.")
                return
            if query.get("code"):
                result["code"] = query["code"]
                self._reply(200, "Signed in. You can close this tab.")
            else:
                result["error"] = (
                    query.get("error_description")
                    or query.get("error")
                    or "No authorization code was returned"
                )
                self._reply(400, "Sign-in failed. You can close this tab.")

        def _reply(self, status, text):
            body = text.encode()
            self.send_response(status)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            pass  # request lines contain the authorization code

    return Handler


def run_browser_auth(
    client_id, on_authorization_url=None, open_browser=True, timeout=600
):
    """Sign in through the browser and return the token response dict."""
    verifier, challenge = make_pkce_pair()
    state = secrets.token_urlsafe(32)
    url = build_authorization_url(client_id, challenge, state)
    result = {}

    try:
        server = HTTPServer(("127.0.0.1", CALLBACK_PORT), _make_handler(state, result))
    except OSError as e:
        raise AuthFlowError(f"Could not listen on port {CALLBACK_PORT}: {e}") from e

    with server:
        server.timeout = 1
        if on_authorization_url is not None:
            on_authorization_url(url)
        if open_browser:
            webbrowser.open(url)
        deadline = time.monotonic() + timeout
        while not result:
            if time.monotonic() > deadline:
                raise TimeoutError("Timed out waiting for sign-in")
            server.handle_request()

    if "error" in result:
        raise AuthFlowError(result["error"])

    response = httpx.post(
        TOKEN_URL,
        data={
            "grant_type": "authorization_code",
            "client_id": client_id,
            "code_verifier": verifier,
            "code": result["code"],
            "redirect_uri": REDIRECT_URI,
        },
        timeout=30,
    )
    if not response.is_success:
        raise AuthFlowError(
            f"Token exchange failed ({response.status_code}): {response.text}"
        )
    tokens = response.json()
    if not tokens.get("access_token"):
        raise AuthFlowError("Token response did not include an access token")
    return tokens
