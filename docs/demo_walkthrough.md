# Demo walkthrough script (2-3 minutes)

A screen recording script. Times are cumulative targets. Lines in quotes are what to say;
the rest is what to show. Before recording: `python main.py api` and `python main.py ui` in
two terminals, a fresh browser tab on <http://localhost:8501>, and `app/graph/builder.py` open
in the editor. If you have keys, run `python main.py check` first and use live data; otherwise
say clearly that the demo uses mock data.

---

**0:00-0:15 · What it is** (Streamlit Home page)

> "This is Talent Market Scout. It takes a hiring request and returns a short market brief:
> how many relevant jobs are open, who is hiring, what they pay, which skills they want, and
> how hard the role will be to fill. Every number traces back to real postings."

Point at the *Jobs data* metric: **Adzuna (live)** or **Mock (demo)**.
If mock: *"No Adzuna key in this recording, so this is labelled mock data. The pipeline is
identical."*

**0:15-0:45 · The graph** (editor: `app/graph/builder.py`, then the diagram on Home)

> "It's an explicit LangGraph StateGraph with a typed state. The two decisions from the brief
> are conditional edges: is the request clear, and did we find enough postings. If not
> enough, it broadens the search, at most twice. The model and tool loop is in the graph
> too, and so is the brief validation loop. Analysis fans out with the Send API, one batch per
> 50 postings, running in parallel."

**0:45-1:25 · Human in the loop** (New Search page)

Type `Engineer, Texas`, tick *Let me review the search plan*, click **Run agent**.

> "'Engineer' could be software, civil or mechanical, and 'Texas' could mean the whole state
> or one city. So the graph calls interrupt() and pauses. The state is checkpointed under this
> thread id."

Choose **Software Engineer** and **Austin**, submit.

> "The answers go back with Command(resume=...) on the same thread. The node re-runs, merges
> the answers and loops back to the clarity check. Now the second pause: I can approve or edit
> the search plan before any API call."

Click **Approve plan**. Point at the progress feed: tool calls, dedupe, the parallel batches.

**1:25-2:10 · The brief** (Market Brief page)

> "The hiring outlook comes from rules on the evidence, so the same data always gives the same
> label. The LLM only writes the reason."

Open **Insights**:

> "Each insight shows the postings behind it, a confidence tag and how it was calculated.
> Numbers are computed in Python. The model writes prose around those facts and must cite them,
> and a validator rejects any number that isn't in a fact."

Open **Salary**, then **Skills**:

> "Pay is normalised to an annual figure in the market currency, and estimated salaries are
> excluded. Skills are counted once per posting, with variants merged, like Postgres and
> PostgreSQL."

Open **Run notes**:

> "Run notes record the questions and answers, every API call, assumptions and warnings, and
> the evidence status: live, mock, no postings or API failed."

Click **Download JSON** and **Download Markdown**.

**2:10-2:45 · Robustness and honesty** (terminal)

> "Every LLM call is schema-bound with one retry and a rule-based fallback. A circuit breaker
> stops after a bad key or an outage, so the run still finishes. The Adzuna client handles
> timeouts, 429s with Retry-After, and malformed results. There are 154 offline tests, and
> `python main.py check` verifies the live services with real calls."

Run `pytest -q` (about 6 seconds) and show the pass line.

> "What I'd do next: calibrate the outlook against real time-to-fill data, and use embeddings
> for title relevance. Thanks."
