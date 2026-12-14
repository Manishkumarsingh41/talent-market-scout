"""Connection settings and a read-only view of the backend configuration."""

from __future__ import annotations

import streamlit as st
from components.api_client import DEFAULT_BACKEND, ApiError, get_client
from components.auth import require_authenticated_user

st.set_page_config(page_title="Settings - Talent Market Scout", layout="wide")
require_authenticated_user()
st.title("Settings")

url = st.text_input("Backend URL", st.session_state.get("backend_url", DEFAULT_BACKEND))
user_id = st.text_input(
    "User id (remembered preferences such as currency are stored per user)",
    st.session_state.get("user_id", "default"),
    max_chars=64,
)
if st.button("Save"):
    st.session_state["backend_url"] = url.strip()
    st.session_state["user_id"] = user_id.strip() or "default"
    st.success("Saved for this browser session.")

st.subheader("Backend configuration")
try:
    config = get_client().health()["config"]
except ApiError as exc:
    st.error(str(exc))
else:
    st.json(config)
st.caption(
    "Secrets are never sent to the UI. Change modes and limits in the backend's .env "
    "file (see .env.example) and restart the API."
)
