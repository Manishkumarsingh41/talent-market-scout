"""All runs, including paused ones that are waiting for an answer."""

from __future__ import annotations

import pandas as pd
import streamlit as st
from components.api_client import ApiError, get_client
from components.auth import require_authenticated_user
from components.views import STATUS_LABELS

st.set_page_config(page_title="History - Talent Market Scout", layout="wide")
require_authenticated_user()
st.title("Search history")
client = get_client()

try:
    runs = client.list_runs(200)
except ApiError as exc:
    st.error(str(exc))
    st.stop()
if not runs:
    st.info("No runs yet.")
    st.stop()

df = pd.DataFrame(runs)
df["status"] = df["status"].map(lambda s: STATUS_LABELS.get(s, s))
st.dataframe(
    df[
        [
            "created_at",
            "request_text",
            "status",
            "outlook",
            "postings_analysed",
            "data_source",
            "thread_id",
        ]
    ],
    hide_index=True,
    width="stretch",
)

choice = st.selectbox(
    "Open a run",
    [r["thread_id"] for r in runs],
    format_func=lambda t: next(
        f"{r['request_text']} ({STATUS_LABELS.get(r['status'], r['status'])})"
        for r in runs
        if r["thread_id"] == t
    ),
)
selected = next(r for r in runs if r["thread_id"] == choice)
col1, col2 = st.columns(2)
if col1.button("Open brief", disabled=selected["status"] != "completed"):
    st.session_state["thread_id"] = choice
    st.switch_page("pages/2_Market_Brief.py")
if col2.button("Open in execution view (resume / continue)"):
    st.session_state["thread_id"] = choice
    st.switch_page("pages/1_New_Search.py")
