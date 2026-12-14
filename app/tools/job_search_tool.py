"""The jobs API exposed to the model as a LangChain tool."""

from __future__ import annotations

from langchain_core.tools import BaseTool, tool
from pydantic import BaseModel, Field

from app.analysis.geo import country_name
from app.schemas.postings import SearchResult
from app.tools.adzuna_client import JobQuery, JobsClient

TOOL_NAME = "search_jobs"


class SearchJobsInput(BaseModel):
    title: str = Field(
        min_length=2, max_length=80, description="Job title keywords, e.g. 'Data Analyst'"
    )
    country_code: str = Field(description="Two-letter Adzuna country code, e.g. 'in', 'us', 'gb'")
    location: str | None = Field(
        None, max_length=80, description="City or region; omit to search the whole country"
    )
    page: int = Field(1, ge=1, le=10, description="Results page, starting at 1 (50 per page)")
    max_days_old: int = Field(30, ge=1, le=365, description="Only postings newer than this")
    title_only: bool = Field(
        True,
        description="True: keywords must appear in the job title (precise). "
        "False: keywords may appear anywhere in the ad (broader).",
    )


def build_search_jobs_tool(client: JobsClient, results_per_page: int, max_pages: int) -> BaseTool:
    """Create the `search_jobs` tool bound to a concrete jobs client (live or mock)."""

    @tool(TOOL_NAME, args_schema=SearchJobsInput, response_format="content_and_artifact")
    def search_jobs(
        title: str,
        country_code: str,
        location: str | None = None,
        page: int = 1,
        max_days_old: int = 30,
        title_only: bool = True,
    ) -> tuple[str, SearchResult]:
        """Search job postings for a title and location.

        Returns a one-line summary (results on this page and total matching ads); the
        normalised postings are attached as the tool artifact. Use one call per title
        variant and page.
        """
        if page > max_pages:
            raise ValueError(f"page must be <= {max_pages} for this run")
        query = JobQuery(
            country_code=country_code,
            title=title,
            location=location,
            page=page,
            results_per_page=results_per_page,
            max_days_old=max_days_old,
            title_only=title_only,
        )
        result = client.search(query)
        where = query.location or country_name(query.country_code)
        total = "unknown" if result.total_available is None else str(result.total_available)
        more = (result.total_available or 0) > page * results_per_page
        summary = (
            f"'{query.title}' in {where}, page {page}: {len(result.postings)} postings returned; "
            f"{total} matching ads in total; "
            f"{'more pages available' if more else 'no further pages'}."
        )
        if result.skipped_malformed:
            summary += f" {result.skipped_malformed} malformed results were skipped."
        return summary, result

    return search_jobs
