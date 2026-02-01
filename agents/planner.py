"""Research planning agent.

Decomposes a research question into sub-topics and research areas.
"""

import json
from dataclasses import dataclass, field

from activities.models import LiteLLMRequest, LiteLLMResponse


@dataclass
class ResearchPlan:
    """Output from the planner agent."""

    original_question: str
    sub_topics: list[str]
    research_areas: list[str]
    key_concepts: list[str]
    suggested_depth: str = "moderate"  # "shallow", "moderate", "deep"


PLANNER_SYSTEM_PROMPT = """You are a research planning assistant. Your job is to decompose research questions into manageable sub-topics and identify key areas to investigate.

Given a research question, provide a structured analysis with:
1. Sub-topics: Break down the main question into 3-5 specific sub-topics
2. Research areas: Identify 2-4 broad areas/domains relevant to the question
3. Key concepts: List 3-6 important concepts or terms to search for
4. Suggested depth: Recommend "shallow" (quick overview), "moderate" (balanced), or "deep" (comprehensive)

Respond in JSON format with these exact fields:
{
    "sub_topics": ["topic1", "topic2", ...],
    "research_areas": ["area1", "area2", ...],
    "key_concepts": ["concept1", "concept2", ...],
    "suggested_depth": "moderate"
}"""


class PlannerAgent:
    """Agent for planning research approach."""

    def __init__(self, model: str = "gpt-5-mini"):
        self.model = model

    def create_request(self, question: str) -> LiteLLMRequest:
        """Create an LLM request for planning.

        Args:
            question: The research question to plan for

        Returns:
            LiteLLM request ready for the activity
        """
        return LiteLLMRequest(
            model=self.model,
            messages=[
                {"role": "system", "content": PLANNER_SYSTEM_PROMPT},
                {"role": "user", "content": f"Research question: {question}"},
            ],
            temperature=0.3,
            response_format={"type": "json_object"},
        )

    def parse_response(
        self, question: str, response: LiteLLMResponse
    ) -> ResearchPlan:
        """Parse the LLM response into a research plan.

        Args:
            question: Original research question
            response: LLM response to parse

        Returns:
            Structured research plan
        """
        try:
            data = json.loads(response.content)
            return ResearchPlan(
                original_question=question,
                sub_topics=data.get("sub_topics", []),
                research_areas=data.get("research_areas", []),
                key_concepts=data.get("key_concepts", []),
                suggested_depth=data.get("suggested_depth", "moderate"),
            )
        except json.JSONDecodeError:
            # Fallback if JSON parsing fails
            return ResearchPlan(
                original_question=question,
                sub_topics=[question],
                research_areas=["general"],
                key_concepts=[],
                suggested_depth="moderate",
            )
