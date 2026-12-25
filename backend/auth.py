"""Module 1: pairing token for the WebSocket server and dashboard."""
import hmac
import os
import secrets
from pathlib import Path
from urllib.parse import parse_qs, urlparse


def get_token() -> str:
    env = os.environ.get("CODERX_PAIRING_TOKEN")
    if env:
        return env
    path = Path(os.environ.get("CODERX_HOME", Path.home() / ".coderx")) / "token"
    try:
        token = path.read_text().strip()
        if token:
            return token
    except FileNotFoundError:
        pass
    path.parent.mkdir(parents=True, exist_ok=True)
    token = secrets.token_urlsafe(24)
    path.write_text(token)
    os.chmod(path, 0o600)
    return token


def check_token(candidate) -> bool:
    return bool(candidate) and hmac.compare_digest(str(candidate).encode(), get_token().encode())


def token_from_path(path: str) -> str:
    return parse_qs(urlparse(path or "").query).get("token", [""])[0]


if __name__ == "__main__":
    print(get_token())
