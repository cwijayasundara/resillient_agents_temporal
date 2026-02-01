"""Searcher agent.

Coordinates parallel web searches and aggregates results.
"""

from dataclasses import dataclass, field

from activities.models import SearchResponse, SearchResult


@dataclass
class SearchResults:
    """Aggregated search results from multiple queries."""

    results_by_query: dict[str, list[SearchResult]] = field(default_factory=dict)
    failed_queries: list[str] = field(default_factory=list)
    total_results: int = 0

    def add_results(self, query: str, response: SearchResponse) -> None:
        """Add results from a search response."""
        if response.error:
            self.failed_queries.append(query)
        else:
            self.results_by_query[query] = response.results
            self.total_results += len(response.results)

    def add_failure(self, query: str, error: str) -> None:
        """Record a failed search."""
        self.failed_queries.append(query)

    def get_all_results(self) -> list[SearchResult]:
        """Get all results flattened into a single list."""
        all_results = []
        for results in self.results_by_query.values():
            all_results.extend(results)
        return all_results

    def get_unique_results(self) -> list[SearchResult]:
        """Get unique results by URL."""
        seen_urls: set[str] = set()
        unique_results: list[SearchResult] = []

        for result in self.get_all_results():
            if result.url not in seen_urls:
                seen_urls.add(result.url)
                unique_results.append(result)

        return unique_results

    def to_context_string(self) -> str:
        """Convert results to a context string for the synthesizer."""
        lines = []
        for query, results in self.results_by_query.items():
            lines.append(f"\n## Search: {query}\n")
            for i, result in enumerate(results, 1):
                lines.append(f"### [{i}] {result.title}")
                lines.append(f"URL: {result.url}")
                lines.append(f"{result.snippet}\n")

        if self.failed_queries:
            lines.append(f"\n*Note: {len(self.failed_queries)} searches failed*")

        return "\n".join(lines)


class SearcherAgent:
    """Agent for coordinating parallel searches.

    Note: The actual search execution is handled by Temporal activities.
    This agent provides utilities for aggregating and processing results.
    """

    def __init__(self, max_results_per_query: int = 5):
        self.max_results_per_query = max_results_per_query

    def create_search_results_container(self) -> SearchResults:
        """Create a new container for search results."""
        return SearchResults()

    def should_continue_with_partial_results(
        self, results: SearchResults, min_results: int = 3
    ) -> bool:
        """Determine if we have enough results to continue.

        Implements graceful degradation - continue if we have some results
        even if not all searches succeeded.

        Args:
            results: Current search results
            min_results: Minimum number of results needed

        Returns:
            True if we should continue, False if we should abort
        """
        return results.total_results >= min_results

    def filter_relevant_results(
        self, results: SearchResults, max_total: int = 20
    ) -> list[SearchResult]:
        """Filter and deduplicate results, keeping the most relevant.

        Args:
            results: All search results
            max_total: Maximum number of results to keep

        Returns:
            Filtered list of unique, relevant results
        """
        unique = results.get_unique_results()
        return unique[:max_total]
