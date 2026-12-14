"""Overview page. Run with: streamlit run frontend/Home.py (or python main.py ui)."""

from __future__ import annotations

import streamlit as st
from components.api_client import ApiError, get_client
from components.auth import require_authenticated_user

st.set_page_config(
    page_title="Talent Market Scout", page_icon=":material/travel_explore:", layout="wide"
)
require_authenticated_user()

st.title("Talent Market Scout")
st.markdown(
    "Turn a hiring request into an evidence-backed market brief: how many relevant jobs are "
    "open, who is hiring, what they pay, which skills they ask for, and how hard the role "
    "will be to fill. Every number in a brief is computed from the postings it lists."
)

client = get_client()
try:
    health = client.health()
except ApiError as exc:
    st.error(str(exc))
    st.stop()

config = health["config"]
col1, col2, col3 = st.columns(3)
col1.metric("Jobs data", "Adzuna (live)" if config["jobs_mode"] == "live" else "Mock (demo)")
col2.metric(
    "Reasoning",
    "LLM" if config["llm_provider"] != "offline" else "Offline rules",
    help=config.get("llm_model") or "No LLM key configured; deterministic reasoner",
)
try:
    runs = client.list_runs()
except ApiError:
    runs = []
col3.metric("Runs so far", len(runs))
if config["jobs_mode"] == "mock":
    st.warning(
        "No Adzuna credentials are configured, so searches use the labelled mock data "
        "source. Set ADZUNA_APP_ID and ADZUNA_APP_KEY in .env for live postings.",
        icon=":material/science:",
    )

st.page_link("pages/1_New_Search.py", label="Start a new market search", icon=":material/search:")

st.subheader("How the agent works")
st.markdown(
    "The agent is a LangGraph `StateGraph`. It pauses with `interrupt()` when a request is "
    "ambiguous (and optionally to let you approve the search plan), resumes on the same "
    "thread with `Command(resume=...)`, calls the jobs API through a tool bound to the model, "
    "broadens the search at most twice if too few postings come back, analyses postings in "
    "parallel batches, and validates the structured brief before returning it."
)
try:
    structure = client.graph()
except ApiError:
    structure = None
if structure:
    lines = ["digraph G {", "rankdir=TB;", 'node [shape=box, style="rounded", fontsize=11];']
    for edge in structure["edges"]:
        style = " [style=dashed]" if edge["conditional"] else ""
        lines.append(f'"{edge["source"]}" -> "{edge["target"]}"{style};')
    lines.append("}")
    st.graphviz_chart("\n".join(lines))
    st.caption("Dashed arrows are conditional edges (routing decisions made in the graph).")
