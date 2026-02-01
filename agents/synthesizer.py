"""Report synthesis agent.

Generates a comprehensive research report from search results.
"""

import json
from dataclasses import dataclass, field

from activities.models import LiteLLMRequest, LiteLLMResponse
from agents.planner import ResearchPlan
from agents.searcher import SearchResults


@dataclass
class ResearchReport:
    """Final research report output."""

    title: str
    executive_summary: str
    sections: list[dict[str, str]]  # {"heading": str, "content": str}
    key_findings: list[str]
    sources: list[str]
    limitations: str = ""
    suggestions_for_further_research: list[str] = field(default_factory=list)


SYNTHESIZER_SYSTEM_PROMPT = """You are a research report synthesizer. Your job is to create comprehensive, well-structured research reports from search results.

Given a research question, plan, and search results, create a detailed report that:
1. Answers the original research question
2. Synthesizes information from multiple sources
3. Identifies key findings and insights
4. Notes any limitations or gaps in the research
5. Suggests areas for further investigation

Respond in JSON format:
{
    "title": "Report title",
    "executive_summary": "2-3 paragraph summary of findings",
    "sections": [
        {"heading": "Section 1 Title", "content": "Section content..."},
        {"heading": "Section 2 Title", "content": "Section content..."}
    ],
    "key_findings": ["finding 1", "finding 2", ...],
    "sources": ["source url 1", "source url 2", ...],
    "limitations": "Notes on research limitations",
    "suggestions_for_further_research": ["suggestion 1", "suggestion 2", ...]
}

Guidelines:
- Be objective and evidence-based
- Cite sources when making claims
- Acknowledge uncertainty or conflicting information
- Structure the report logically
- Make it actionable and useful"""


class SynthesizerAgent:
    """Agent for synthesizing research reports."""

    def __init__(self, model: str = "gpt-5-mini"):
        self.model = model

    def create_request(
        self,
        plan: ResearchPlan,
        search_results: SearchResults,
    ) -> LiteLLMRequest:
        """Create an LLM request for report synthesis.

        Args:
            plan: The original research plan
            search_results: Aggregated search results

        Returns:
            LiteLLM request ready for the activity
        """
        context = f"""# Research Question
{plan.original_question}

# Research Plan
Sub-topics explored:
{chr(10).join(f'- {topic}' for topic in plan.sub_topics)}

Key concepts:
{chr(10).join(f'- {concept}' for concept in plan.key_concepts)}

# Search Results
{search_results.to_context_string()}

# Statistics
- Total search results: {search_results.total_results}
- Successful searches: {len(search_results.results_by_query)}
- Failed searches: {len(search_results.failed_queries)}"""

        return LiteLLMRequest(
            model=self.model,
            messages=[
                {"role": "system", "content": SYNTHESIZER_SYSTEM_PROMPT},
                {"role": "user", "content": context},
            ],
            temperature=0.4,
            max_tokens=4000,
            response_format={"type": "json_object"},
        )

    def parse_response(self, response: LiteLLMResponse) -> ResearchReport:
        """Parse the LLM response into a research report.

        Args:
            response: LLM response to parse

        Returns:
            Structured research report
        """
        try:
            data = json.loads(response.content)
            return ResearchReport(
                title=data.get("title", "Research Report"),
                executive_summary=data.get("executive_summary", ""),
                sections=data.get("sections", []),
                key_findings=data.get("key_findings", []),
                sources=data.get("sources", []),
                limitations=data.get("limitations", ""),
                suggestions_for_further_research=data.get(
                    "suggestions_for_further_research", []
                ),
            )
        except json.JSONDecodeError:
            # Fallback if JSON parsing fails
            return ResearchReport(
                title="Research Report",
                executive_summary=response.content,
                sections=[],
                key_findings=[],
                sources=[],
            )

    def format_report_as_markdown(self, report: ResearchReport) -> str:
        """Format the report as markdown for display.

        Args:
            report: The research report

        Returns:
            Markdown-formatted report string
        """
        lines = [
            f"# {report.title}",
            "",
            "## Executive Summary",
            report.executive_summary,
            "",
        ]

        # Add sections
        for section in report.sections:
            lines.append(f"## {section.get('heading', 'Section')}")
            lines.append(section.get("content", ""))
            lines.append("")

        # Key findings
        if report.key_findings:
            lines.append("## Key Findings")
            for finding in report.key_findings:
                lines.append(f"- {finding}")
            lines.append("")

        # Limitations
        if report.limitations:
            lines.append("## Limitations")
            lines.append(report.limitations)
            lines.append("")

        # Further research
        if report.suggestions_for_further_research:
            lines.append("## Suggestions for Further Research")
            for suggestion in report.suggestions_for_further_research:
                lines.append(f"- {suggestion}")
            lines.append("")

        # Sources
        if report.sources:
            lines.append("## Sources")
            for source in report.sources:
                lines.append(f"- {source}")
            lines.append("")

        return "\n".join(lines)
