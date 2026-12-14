"""Reusable Streamlit renderers for run progress, the two pauses, and the brief."""

from __future__ import annotations

import json
from typing import Any

import altair as alt
import pandas as pd
import streamlit as st
from components.api_client import ApiClient, ApiError

SERIES_COLOR = "#257de0"  # single-series charts use one hue; values live in tooltips
CONFIDENCE_COLORS = {"High": "green", "Medium": "orange", "Low": "gray"}
OUTLOOK_ICONS = {
    "Favourable": ":material/thumb_up:",
    "Competitive": ":material/groups:",
    "Hard to fill": ":material/warning:",
}
STATUS_LABELS = {
    "running": "Running",
    "awaiting_input": "Waiting for your input",
    "completed": "Completed",
    "failed": "Failed",
    "interrupted": "Interrupted",
}


def money(amount: float | None, currency: str) -> str:
    if amount is None:
        return "-"
    if currency == "INR":
        return f"₹{amount / 1e5:.1f}L" if amount >= 1e5 else f"₹{amount:,.0f}"
    symbol = {"USD": "$", "GBP": "£", "EUR": "€"}.get(currency, f"{currency} ")
    return f"{symbol}{amount / 1e3:.0f}k" if amount >= 1e4 else f"{symbol}{amount:,.0f}"


def render_progress(run: dict[str, Any], expanded: bool) -> None:
    status = run["status"]
    state = {
        "running": "running",
        "completed": "complete",
        "failed": "error",
        "interrupted": "error",
    }.get(status, "complete")
    label = f"Agent execution - {STATUS_LABELS.get(status, status)}"
    with st.status(label, state=state, expanded=expanded):
        for event in run.get("events", []):
            st.markdown(f"`{event['node']}` {event['detail']}")


def render_clarification(client: ApiClient, run: dict[str, Any]) -> None:
    pending = run["pending"]
    st.subheader("The agent needs a little more detail")
    st.caption(
        f"Round {pending['round']} of {pending['max_rounds']}. "
        "Answers go straight back into the paused LangGraph thread."
    )
    for issue in pending.get("issues", []):
        st.markdown(f"- {issue}")
    with st.form(f"clarify-{run['thread_id']}-{pending['round']}"):
        answers: dict[str, str] = {}
        for question in pending["questions"]:
            options = question.get("options") or []
            choice = None
            if options:
                choice = st.radio(
                    question["question"],
                    [*options, "Other (type below)"],
                    key=f"q-{question['id']}-{pending['round']}",
                )
            else:
                st.markdown(f"**{question['question']}**")
            typed = st.text_input(
                "Your answer",
                key=f"t-{question['id']}-{pending['round']}",
                max_chars=200,
                placeholder="Type an answer" if not options else "Optional",
            )
            answers[question["id"]] = (
                typed.strip()
                if (typed.strip() or not choice or choice.startswith("Other"))
                else choice
            )
        if st.form_submit_button("Submit answers and resume", type="primary"):
            try:
                client.resume(run["thread_id"], {"answers": answers})
            except ApiError as exc:
                st.error(str(exc))
            else:
                st.rerun()


def render_plan_review(client: ApiClient, run: dict[str, Any]) -> None:
    plan = run["pending"]["plan"]
    st.subheader("Review the search plan")
    st.caption("Nothing has been fetched yet. Approve the plan or edit it first.")
    st.markdown(f"**Location:** {plan['location_label']}  \n**Rationale:** {plan['rationale']}")
    with st.form(f"plan-{run['thread_id']}"):
        titles = st.text_area("Title variants (one per line)", "\n".join(plan["title_variants"]))
        location = st.text_input("Location (blank = whole country)", plan.get("location") or "")
        days = st.number_input("Max days old", 1, 365, int(plan["max_days_old"]))
        target = st.number_input("Target postings", 10, 1000, int(plan["target_postings"]))
        approve = st.form_submit_button("Approve plan", type="primary")
        edit = st.form_submit_button("Apply edits and continue")
    if approve or edit:
        body: dict[str, Any] = {"action": "approve"}
        if edit:
            body = {
                "action": "edit",
                "plan": {
                    "title_variants": [t.strip() for t in titles.splitlines() if t.strip()],
                    "location": location.strip(),
                    "max_days_old": int(days),
                    "target_postings": int(target),
                },
            }
        try:
            client.resume(run["thread_id"], body)
        except ApiError as exc:
            st.error(str(exc))
        else:
            st.rerun()


def _bar(df: pd.DataFrame, label: str, value: str, title: str, tooltip: list) -> alt.Chart:
    return (
        alt.Chart(df)
        .mark_bar(color=SERIES_COLOR, cornerRadiusEnd=4, size=14)
        .encode(
            x=alt.X(f"{value}:Q", title=title, axis=alt.Axis(grid=True, tickCount=5)),
            y=alt.Y(
                f"{label}:N",
                sort="-x",
                title=None,
                axis=alt.Axis(labelLimit=220, labelOverlap=False),
            ),
            tooltip=tooltip,
        )
        .properties(height=max(140, 30 * len(df)))
    )


def render_salary(stats: dict[str, Any]) -> None:
    pay = stats["compensation"]
    currency = pay["currency"]
    cols = st.columns([1, 1.6, 1])
    cols[0].metric("Median (annual)", money(pay["median"], currency))
    cols[1].metric(
        "Middle 50% (P25-P75)", f"{money(pay['p25'], currency)}-{money(pay['p75'], currency)}"
    )
    cols[2].metric(
        "Publish pay",
        f"{pay['disclosure_rate'] * 100:.0f}%",
        help=f"{pay['sample_size']} postings used in the statistics",
    )
    if pay["minimum"] is not None:
        st.caption(
            f"Full advertised range: {money(pay['minimum'], currency)} to "
            f"{money(pay['maximum'], currency)} per year, {currency}."
        )
    points = pay.get("points") or []
    if not points:
        st.info("No postings published usable pay, so there is no distribution to show.")
    else:
        df = pd.DataFrame(points)
        df["annual_k"] = df["annual_mid"] / 1000
        hist = (
            alt.Chart(df)
            .mark_bar(color=SERIES_COLOR, cornerRadiusTopLeft=4, cornerRadiusTopRight=4)
            .encode(
                x=alt.X(
                    "annual_k:Q",
                    bin=alt.Bin(maxbins=20),
                    title=f"Annualised pay midpoint ({currency}, thousands)",
                ),
                y=alt.Y("count():Q", title="Postings"),
                tooltip=[
                    alt.Tooltip("count():Q", title="Postings"),
                    alt.Tooltip("annual_k:Q", bin=alt.Bin(maxbins=20), title="Range (k)"),
                ],
            )
        )
        marks = pd.DataFrame(
            {
                "value": [pay["p25"] / 1000, pay["median"] / 1000, pay["p75"] / 1000],
                "label": ["P25", "Median", "P75"],
            }
        )
        rules = (
            alt.Chart(marks)
            .mark_rule(strokeDash=[4, 3], strokeWidth=2, color="gray")
            .encode(
                x="value:Q", tooltip=["label:N", alt.Tooltip("value:Q", format=",.0f", title="k")]
            )
        )
        st.altair_chart(hist + rules, width="stretch")
        st.caption(
            "Dashed lines: P25, median and P75. Each posting contributes the midpoint of "
            "its advertised range."
        )
    with st.expander("How pay was normalised"):
        for note in pay.get("notes", []):
            st.markdown(f"- {note}")


def render_skills(stats: dict[str, Any]) -> None:
    skills = stats["skills"]
    top = skills.get("top_skills") or []
    if not top:
        st.info("No skills could be extracted from these postings.")
        return
    df = pd.DataFrame(top)
    df["share_pct"] = (df["share"] * 100).round(0)
    st.altair_chart(
        _bar(
            df,
            "skill",
            "postings",
            "Postings mentioning the skill",
            ["skill", "postings", alt.Tooltip("share_pct:Q", title="% of postings")],
        ),
        width="stretch",
    )
    methods = ", ".join(
        f"{count} by {name.replace('+', ' + ')}"
        for name, count in (skills.get("methods") or {}).items()
    )
    st.caption(
        f"Each skill is counted once per posting; spelling variants are merged. "
        f"{skills['postings_with_skills']} of {skills['postings_annotated']} postings "
        f"named at least one skill (annotated {methods}). "
        f"{skills.get('dropped_unsupported', 0)} model-extracted skills were dropped "
        "because the posting text did not mention them."
    )


def render_demand(stats: dict[str, Any]) -> None:
    demand = stats["demand"]
    cols = st.columns(4)
    cols[0].metric("Relevant postings", demand["relevant_postings"])
    cols[1].metric("Distinct employers", demand["distinct_employers"])
    cols[2].metric("Posted in last 7 days", demand["posted_last_7_days"])
    cols[3].metric("Median age (days)", demand["median_age_days"] or "-")
    if demand.get("top_employers"):
        st.markdown("**Most active employers**")
        df = pd.DataFrame(demand["top_employers"]).rename(columns={"label": "employer"})
        st.altair_chart(
            _bar(df, "employer", "postings", "Postings", ["employer", "postings"]), width="stretch"
        )
    if demand.get("top_titles"):
        st.markdown("**Most common advertised titles**")
        titles = pd.DataFrame(demand["top_titles"]).rename(columns={"label": "title"})
        titles["share"] = (titles["share"] * 100).round(0).astype(int).astype(str) + "%"
        st.dataframe(titles, hide_index=True, width="stretch")


EVIDENCE = {
    "live_postings": ("success", "Live Adzuna postings", ":material/verified:"),
    "mock_demonstration_data": (
        "warning",
        "MOCK DEMONSTRATION DATA: built from the synthetic mock job source, not live Adzuna "
        "postings. Do not share it as job-market evidence.",
        ":material/science:",
    ),
    "no_postings_found": (
        "warning",
        "The jobs API answered but returned no relevant postings, even after broadening.",
        ":material/search_off:",
    ),
    "jobs_api_failed": (
        "error",
        "Every jobs API request failed, so this brief has no market evidence. See Run notes.",
        ":material/cloud_off:",
    ),
}


def render_brief(run: dict[str, Any]) -> None:
    brief, stats = run["brief"], run["stats"]
    notes = brief["run_notes"]
    kind, message, icon = EVIDENCE[notes["evidence_status"]]
    getattr(st, kind)(message, icon=icon)
    outlook = brief["hiring_outlook"]
    st.markdown(f"### {OUTLOOK_ICONS.get(outlook['label'], '')} Hiring outlook: {outlook['label']}")
    st.markdown(
        f"{outlook['reason']}  \n:{CONFIDENCE_COLORS[outlook['confidence']]}-badge"
        f"[{outlook['confidence']} confidence]"
    )
    st.markdown(brief["summary"])

    down1, down2, _ = st.columns([1, 1, 3])
    down1.download_button(
        "Download JSON",
        json.dumps(brief, indent=2),
        file_name=f"market-brief-{run['thread_id'][:8]}.json",
        mime="application/json",
    )
    down2.download_button(
        "Download Markdown",
        run.get("markdown") or "",
        file_name=f"market-brief-{run['thread_id'][:8]}.md",
        mime="text/markdown",
    )

    tabs = st.tabs(
        ["Insights", "Salary", "Skills", "Demand", "Recommendations", "Run notes", "Sources"]
    )
    with tabs[0]:
        for insight in brief["insights"]:
            color = CONFIDENCE_COLORS[insight["confidence"]]
            st.markdown(
                f"**{insight['finding']}**  \n:{color}-badge[{insight['confidence']}] "
                f"&nbsp; {insight['supporting_postings']} supporting postings "
                f"&nbsp; · &nbsp; {insight['dimension']}"
            )
            examples = ", ".join(insight.get("example_posting_ids", [])[:3]) or "-"
            st.caption(
                f"{insight['explanation']}  \nEvidence: fact {insight['fact_id']} · "
                f"{insight['basis']} · Example postings: {examples}"
            )
    with tabs[1]:
        render_salary(stats)
    with tabs[2]:
        render_skills(stats)
    with tabs[3]:
        render_demand(stats)
    with tabs[4]:
        rec = brief["recommendations"]
        st.markdown(f"**Job title to advertise:** {rec['job_title']}")
        if rec.get("title_basis"):
            st.caption(rec["title_basis"])
        band = rec.get("salary_band")
        if band:
            st.markdown(
                f"**Salary band:** {money(band['low'], band['currency'])} - "
                f"{money(band['high'], band['currency'])} per year. {band['basis']}"
            )
        else:
            st.markdown(f"**Salary band:** not recommended. {rec.get('salary_note') or ''}")
        detail = rec.get("top_skills_detail") or []
        if detail:
            st.markdown(
                "**Lead the job description with:** "
                + ", ".join(f"{d['skill']} ({d['postings']} postings)" for d in detail)
            )
    with tabs[5]:
        st.markdown(
            f"- **Data source and mode:** {notes['evidence_status'].replace('_', ' ')}"
            f"\n- **Reasoning model:** {notes['llm_mode']}"
            f"\n- **Jobs API calls:** {notes['api_calls']} made, {notes['api_errors']} failed"
            f"\n- **Postings:** {notes['postings_fetched']} fetched, "
            f"{notes['duplicates_removed']} duplicates removed, "
            f"{notes['irrelevant_filtered']} off-target titles filtered, "
            f"{notes['postings_analysed']} analysed"
            f"\n- **Search attempts:** {notes['search_attempts']}"
            + (" (sample below target)" if notes["limited_sample"] else "")
        )
        sections = [
            (
                "Questions asked",
                [f"{q['question']} -> **{q['answer']}**" for q in notes["questions_asked"]],
            ),
            ("Broadening steps", notes["broadening_steps"]),
            ("Assumptions", notes["assumptions"]),
            ("Warnings", notes["warnings"]),
            ("Queries", notes["queries"]),
        ]
        for title, items in sections:
            if items:
                st.markdown(f"**{title}**")
                st.markdown("\n".join(f"- {item}" for item in items))
    with tabs[6]:
        sources = pd.DataFrame(brief["sources"])
        if sources.empty:
            st.info("No postings were analysed.")
        else:
            st.dataframe(
                sources[["posting_id", "title", "company", "location", "created_at", "url"]],
                hide_index=True,
                width="stretch",
                column_config={"url": st.column_config.LinkColumn("Posting")},
            )
