import tomllib

import pytest

from scripts.start_ui import build_auth_secrets


def test_auth_secrets_quote_values_and_use_render_callback_url():
    secrets = build_auth_secrets(
        {
            "GOOGLE_OAUTH_CLIENT_ID": 'client"id',
            "GOOGLE_OAUTH_CLIENT_SECRET": "client-secret",
            "STREAMLIT_COOKIE_SECRET": "cookie-secret",
            "RENDER_EXTERNAL_URL": "https://scout.onrender.com/",
        }
    )

    parsed = tomllib.loads(secrets)
    assert parsed["auth"]["redirect_uri"] == "https://scout.onrender.com/oauth2callback"
    assert parsed["auth"]["cookie_secret"] == "cookie-secret"
    assert parsed["auth"]["google"]["client_id"] == 'client"id'


def test_auth_secrets_reject_non_https_external_redirect():
    with pytest.raises(ValueError, match="HTTPS"):
        build_auth_secrets(
            {
                "GOOGLE_OAUTH_CLIENT_ID": "client-id",
                "GOOGLE_OAUTH_CLIENT_SECRET": "client-secret",
                "STREAMLIT_COOKIE_SECRET": "cookie-secret",
                "RENDER_EXTERNAL_URL": "http://scout.example.com",
            }
        )


def test_auth_secrets_reject_redirect_uri_with_query():
    with pytest.raises(ValueError, match="query or fragment"):
        build_auth_secrets(
            {
                "GOOGLE_OAUTH_CLIENT_ID": "client-id",
                "GOOGLE_OAUTH_CLIENT_SECRET": "client-secret",
                "STREAMLIT_COOKIE_SECRET": "cookie-secret",
                "STREAMLIT_REDIRECT_URI": "https://scout.example.com/oauth2callback?next=/",
            }
        )
