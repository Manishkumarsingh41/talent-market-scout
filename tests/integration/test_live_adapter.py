"""The live Adzuna client wired into the graph, with HTTP served by httpx.MockTransport."""

import json
from pathlib import Path

import httpx

from app.graph.builder import run_config
from app.tools.adzuna_client import AdzunaClient

TEMPLATE = json.loads(
    (Path(__file__).parents[1] / "fixtures" / "adzuna_search_response.json").read_text()
)["results"][0]


def handler(request: httpx.Request) -> httpx.Response:
    page = int(request.url.path.rsplit("/", 1)[-1])
    title = request.url.params.get("title_only", "")
    results = []
    if title == "Data Analyst":
        for i in range(40):
            item = dict(TEMPLATE)
            item["id"] = str(1000 * page + i)
            item["company"] = {"display_name": f"Employer {i % 12}"}
            item["redirect_url"] = f"https://www.adzuna.in/details/{item['id']}"
            item["description"] = f"Role {i}: SQL, Python and Tableau. {item['description']}"
            results.append(item)
    return httpx.Response(200, json={"count": len(results), "results": results})


def test_graph_runs_against_the_adzuna_adapter(make_graph):
    client = AdzunaClient("id", "key", transport=httpx.MockTransport(handler), sleep=lambda _: None)
    graph, _ = make_graph(jobs_client=client)
    result = graph.invoke({"request_text": "Data Analyst, Bangalore"}, run_config("adapter"))
    brief = result["brief"]
    assert result["data_source"] == "adzuna"
    assert not brief.run_notes.is_demo_data and "MOCK" not in result["markdown"]
    assert brief.run_notes.evidence_status == "live_postings"
    assert brief.run_notes.api_calls >= 1 and brief.run_notes.api_errors == 0
    assert brief.run_notes.postings_analysed == 40
    assert all(s.url.startswith("https://www.adzuna.in/") for s in brief.sources)
    top = {s.skill for s in result["stats"].skills.top_skills}
    assert {"SQL", "Python", "Tableau", "PostgreSQL", "Power BI"} <= top
