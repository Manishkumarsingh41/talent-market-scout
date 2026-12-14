"""Market insights, salary and skills analysis for a completed run."""

from __future__ import annotations

import streamlit as st
from components.api_client import ApiError, get_client
from components.auth import require_authenticated_user
from components.views import render_brief

st.set_page_config(page_title="Market brief - Talent Market Scout", layout="wide")
require_authenticated_user()
st.title("Market brief")
client = get_client()

try:
    completed = [r for r in client.list_runs() if r["status"] == "completed"]
except ApiError as exc:
    st.error(str(exc))
    st.stop()
if not completed:
    st.info("No completed runs yet. Start one on the New Search page.")
    st.stop()

labels = {
    r["thread_id"]: f"{r['request_text']} - {r['outlook']} - {r['created_at'][:16]}"
    for r in completed
}
ids = list(labels)
current = st.session_state.get("thread_id")
selected = st.selectbox(
    "Run", ids, index=ids.index(current) if current in ids else 0, format_func=labels.get
)
st.session_state["thread_id"] = selected

try:
    run = client.get_run(selected)
except ApiError as exc:
    st.error(str(exc))
    st.stop()
st.header(f"{run['brief']['role']} - {run['brief']['location']}")
render_brief(run)
