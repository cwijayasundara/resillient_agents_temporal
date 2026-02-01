"""Web search activity for Temporal workflows.

Uses DuckDuckGo search for web queries with proper error handling.
"""

from temporalio import activity
from temporalio.exceptions import ApplicationError

from .models import SearchRequest, SearchResult, SearchResponse


@activity.defn
async def web_search(request: SearchRequest) -> SearchResponse:
    """Execute a web search query.

    Args:
        request: Search parameters including query and max results

    Returns:
        Search response with results or error

    Raises:
        ApplicationError: For non-retryable errors
        Exception: For retryable errors (Temporal will retry)
    """
    activity.logger.info(f"Searching for: {request.query}")

    try:
        from ddgs import DDGS

        results = []
        with DDGS() as ddgs:
            search_results = list(
                ddgs.text(request.query, max_results=request.max_results)
            )

            for result in search_results:
                results.append(
                    SearchResult(
                        title=result.get("title", ""),
                        url=result.get("href", ""),
                        snippet=result.get("body", ""),
                    )
                )

        activity.logger.info(f"Found {len(results)} results for: {request.query}")

        return SearchResponse(
            query=request.query,
            results=results,
            error=None,
        )

    except ImportError as exc:
        # Missing dependency - non-retryable
        activity.logger.error(f"Search dependency missing: {exc}")
        raise ApplicationError(
            "DuckDuckGo search library not installed",
            non_retryable=True,
        ) from exc

    except Exception as exc:
        # Network errors, rate limits - let Temporal retry
        activity.logger.warning(f"Search error (will retry): {type(exc).__name__}: {exc}")
        raise


class SearchActivities:
    """Container for search activities."""

    @activity.defn
    async def search(self, request: SearchRequest) -> SearchResponse:
        """Execute web search."""
        return await web_search(request)
