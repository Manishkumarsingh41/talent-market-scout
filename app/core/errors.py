"""Domain exceptions. Messages are safe to show to users: they never contain secrets."""


class ScoutError(Exception):
    """Base class for expected, explainable failures."""


class ConfigurationError(ScoutError):
    """Missing or contradictory configuration."""


class JobsAPIError(ScoutError):
    """The jobs API could not be used for this query."""


class JobsAPIRateLimitError(JobsAPIError):
    """The jobs API kept returning HTTP 429 after retries."""


class JobsAPITimeoutError(JobsAPIError):
    """The jobs API did not respond within the configured timeout."""


class JobsAPIResponseError(JobsAPIError):
    """The jobs API returned an error status or a payload we could not parse."""


class LLMOutputError(ScoutError):
    """The LLM failed or kept returning output that did not match the schema."""


class RunNotFoundError(ScoutError):
    """No run exists for the given thread id."""


class RunStateError(ScoutError):
    """The run exists but is not in a state that allows the requested action."""
