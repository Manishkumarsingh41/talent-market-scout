"""Google sign-in and email allowlisting for hosted Streamlit pages."""

from __future__ import annotations

import os
from pathlib import Path

import streamlit as st


def require_authenticated_user() -> None:
    required = os.getenv("REQUIRE_UI_AUTH", "").strip().lower() in {"1", "true", "yes"}
    if not required:
        return

    if not Path(".streamlit/secrets.toml").is_file():
        st.error("Sign-in is not configured for this service. Contact the owner.")
        st.stop()

    allowed_emails = {
        email.strip().casefold()
        for email in os.getenv("UI_ALLOWED_EMAILS", "").split(",")
        if email.strip()
    }
    if not allowed_emails:
        st.error("No authorized email addresses are configured for this service.")
        st.stop()

    if not st.user.is_logged_in:
        st.title("Talent Market Scout")
        st.info("Sign in with an approved Google account to continue.")
        if st.button("Sign in with Google", type="primary"):
            st.login("google")
        st.stop()

    email = str(st.user.get("email", "")).strip().casefold()
    email_verified = st.user.get("email_verified") is True
    if not email_verified or email not in allowed_emails:
        st.error("This Google account is not authorized to use this demo.")
        if st.button("Sign out"):
            st.logout()
        st.stop()

    if st.sidebar.button("Sign out", key="scout_sign_out"):
        st.logout()
