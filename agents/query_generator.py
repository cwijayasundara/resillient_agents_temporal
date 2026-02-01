"""Query generation agent.

Generates search queries based on the research plan.
"""

import json
from dataclasses import dataclass

from activities.models import LiteLLMRequest, LiteLLMResponse
from agents.planner import ResearchPlan


@dataclass
class SearchQueries:
    """Output from the query generator agent."""

    queries: list[str]
    query_purposes: dict[str, str]  # query -> purpose/rationale


QUERY_GENERATOR_SYSTEM_PROMPT = """You are a search query optimization specialist. Your job is to generate effective web search queries based on a research plan.

Given a research plan with sub-topics, areas, and key concepts, generate 5-8 targeted search queries that will find relevant, high-quality information.

Guidelines:
- Make queries specific and targeted
- Include key terminology from the domain
- Vary query structures (questions, statements, comparisons)
- Consider different perspectives on the topic
- Include at least one query for recent developments/news

Respond in JSON format:
{
    "queries": ["query1", "query2", ...],
    "query_purposes": {
        "query1": "why this query is useful",
        "query2": "why this query is useful"
    }
}"""


class QueryGeneratorAgent:
    """Agent for generating search queries."""

    def __init__(self, model: str = "gpt-5-mini"):
        self.model = model

    def create_request(self, plan: ResearchPlan) -> LiteLLMRequest:
        """Create an LLM request for query generation.

        Args:
            plan: The research plan to generate queries for

        Returns:
            LiteLLM request ready for the activity
        """
        plan_summary = f"""Research Question: {plan.original_question}

Sub-topics to explore:
{chr(10).join(f'- {topic}' for topic in plan.sub_topics)}

Research areas:
{chr(10).join(f'- {area}' for area in plan.research_areas)}

Key concepts:
{chr(10).join(f'- {concept}' for concept in plan.key_concepts)}

Suggested depth: {plan.suggested_depth}"""

        return LiteLLMRequest(
            model=self.model,
            messages=[
                {"role": "system", "content": QUERY_GENERATOR_SYSTEM_PROMPT},
                {"role": "user", "content": plan_summary},
            ],
            temperature=0.5,
            response_format={"type": "json_object"},
        )

    def parse_response(self, response: LiteLLMResponse) -> SearchQueries:
        """Parse the LLM response into search queries.

        Args:
            response: LLM response to parse

        Returns:
            Structured search queries
        """
        try:
            data = json.loads(response.content)
            return SearchQueries(
                queries=data.get("queries", []),
                query_purposes=data.get("query_purposes", {}),
            )
        except json.JSONDecodeError:
            # Fallback if JSON parsing fails
            return SearchQueries(
                queries=[],
                query_purposes={},
            )
