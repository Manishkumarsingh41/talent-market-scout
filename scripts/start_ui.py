"""Write runtime OIDC settings and start the Streamlit frontend."""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from urllib.parse import urlsplit

APP_UID = 10001
APP_GID = 10001


def build_auth_secrets(env: dict[str, str]) -> str:
    required = ("GOOGLE_OAUTH_CLIENT_ID", "GOOGLE_OAUTH_CLIENT_SECRET", "STREAMLIT_COOKIE_SECRET")
    missing = [key for key in required if not env.get(key)]
    if missing:
        raise ValueError(f"Missing UI authentication settings: {', '.join(missing)}")

    redirect_uri = env.get("STREAMLIT_REDIRECT_URI")
    if not redirect_uri:
        base_url = env.get("RENDER_EXTERNAL_URL", "http://localhost:8501")
        redirect_uri = f"{base_url.rstrip('/')}/oauth2callback"
    parsed = urlsplit(redirect_uri)
    if not parsed.hostname or parsed.query or parsed.fragment:
        raise ValueError(
            "The Google sign-in redirect URI must be complete and contain no query or fragment."
        )
    if parsed.path != "/oauth2callback":
        raise ValueError("STREAMLIT_REDIRECT_URI must end in /oauth2callback.")
    if parsed.scheme != "https" and parsed.hostname not in {"localhost", "127.0.0.1"}:
        raise ValueError("The Google sign-in redirect URI must use HTTPS.")

    def quote(value: str) -> str:
        return json.dumps(value, ensure_ascii=False)

    return (
        "[auth]\n"
        f"redirect_uri = {quote(redirect_uri)}\n"
        f"cookie_secret = {quote(env['STREAMLIT_COOKIE_SECRET'])}\n\n"
        "[auth.google]\n"
        f"client_id = {quote(env['GOOGLE_OAUTH_CLIENT_ID'])}\n"
        f"client_secret = {quote(env['GOOGLE_OAUTH_CLIENT_SECRET'])}\n"
        'server_metadata_url = "https://accounts.google.com/.well-known/openid-configuration"\n'
    )


def main() -> None:
    require_auth = os.getenv("REQUIRE_UI_AUTH", "").strip().lower() in {"1", "true", "yes"}
    if require_auth:
        if not os.getenv("UI_ALLOWED_EMAILS", "").strip():
            raise SystemExit("UI_ALLOWED_EMAILS must contain at least one approved email.")
        if not os.getenv("SCOUT_API_TOKEN"):
            raise SystemExit("SCOUT_API_TOKEN is required when UI authentication is enabled.")
        try:
            secrets = build_auth_secrets(dict(os.environ))
        except ValueError as exc:
            raise SystemExit(str(exc)) from exc
        secrets_path = Path(".streamlit/secrets.toml")
        secrets_path.write_text(secrets, encoding="utf-8")
        secrets_path.chmod(0o600)
        if hasattr(os, "geteuid") and os.geteuid() == 0:
            os.chown(secrets_path, APP_UID, APP_GID)

    try:
        port = int(os.getenv("PORT", "8501"))
    except ValueError as exc:
        raise SystemExit("PORT must be an integer.") from exc
    if not 1 <= port <= 65535:
        raise SystemExit("PORT must be between 1 and 65535.")

    if hasattr(os, "geteuid") and os.geteuid() == 0:
        os.setgroups([APP_GID])
        os.setgid(APP_GID)
        os.setuid(APP_UID)

    command = [
        sys.executable,
        "-m",
        "streamlit",
        "run",
        "frontend/Home.py",
        "--server.port",
        str(port),
        "--server.address",
        "0.0.0.0",
        "--server.headless",
        "true",
    ]
    os.execv(sys.executable, command)


if __name__ == "__main__":
    main()
