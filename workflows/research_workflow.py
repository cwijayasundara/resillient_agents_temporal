"""Main research workflow orchestrating multi-agent research.

This workflow implements a four-phase research process:
1. Planning Phase - Decompose research question into sub-topics
2. Query Generation - Create targeted search queries
3. Search Phase - Execute parallel web searches
4. Synthesis Phase - Generate comprehensive research report

Key resilience patterns:
- Activities for all LLM and search operations
- Parallel execution of searches with graceful degradation
- Configurable timeouts and retry policies
- Durable state that survives crashes

Human-in-the-loop features:
- Signal handlers for user approval/feedback
- Query handlers for workflow status
- Configurable review points after planning and search phases
"""

import asyncio
from dataclasses import dataclass, field
from datetime import timedelta

from temporalio import workflow
from temporalio.common import RetryPolicy

# Import activities and models
with workflow.unsafe.imports_passed_through():
    from activities.models import LiteLLMRequest, SearchRequest, SearchResponse
    from agents.planner import PlannerAgent, ResearchPlan
    from agents.query_generator import QueryGeneratorAgent, SearchQueries
    from agents.searcher import SearcherAgent, SearchResults
    from agents.synthesizer import SynthesizerAgent, ResearchReport
    from workflows.signals import (
        UserDecision,
        UserDecisionSignal,
        WorkflowPhase,
        WorkflowStatus,
        PartialResults,
    )


@dataclass
class ResearchWorkflowInput:
    """Input for the research workflow."""

    question: str
    model: str = "gpt-5-mini"
    max_search_queries: int = 6
    max_results_per_search: int = 5
    human_in_the_loop: bool = False  # Enable review points
    review_timeout_seconds: int = 3600  # 1 hour default timeout for reviews


@dataclass
class ResearchWorkflowOutput:
    """Output from the research workflow."""

    report_markdown: str
    report: ResearchReport | None = None
    plan: ResearchPlan | None = None
    queries: SearchQueries | None = None
    search_stats: dict | None = None
    was_cancelled: bool = False


@workflow.defn
class ResearchWorkflow:
    """Multi-agent research workflow with durable execution and human-in-the-loop.

    This workflow orchestrates four phases of research:
    1. Planning - Break down the research question
    2. Query Generation - Create search queries
    3. Search - Execute parallel searches
    4. Synthesis - Generate final report

    Human-in-the-loop:
    - After planning: Review and approve the research plan
    - After search: Review results before synthesis

    Signals:
    - user_decision: Send approval/edit/cancel decisions

    Queries:
    - get_status: Get current workflow status
    - get_partial_results: Get results collected so far
    """

    def __init__(self) -> None:
        self.planner = PlannerAgent()
        self.query_generator = QueryGeneratorAgent()
        self.searcher = SearcherAgent()
        self.synthesizer = SynthesizerAgent()

        # Workflow state
        self._phase = WorkflowPhase.INITIALIZED
        self._question = ""
        self._model = ""
        self._plan: ResearchPlan | None = None
        self._queries: SearchQueries | None = None
        self._search_results: SearchResults | None = None
        self._report: ResearchReport | None = None
        self._error_message: str | None = None

        # Human-in-the-loop state
        self._user_decision = UserDecisionSignal()
        self._waiting_for_input = False
        self._additional_instructions = ""

    # ==================== Signal Handlers ====================

    @workflow.signal
    async def user_decision(self, decision: UserDecisionSignal) -> None:
        """Receive user decision for human-in-the-loop.

        Args:
            decision: User's decision (approve, edit, regenerate, cancel)
        """
        workflow.logger.info(f"Received user decision: {decision.decision}")
        self._user_decision = decision
        if decision.additional_instructions:
            self._additional_instructions = decision.additional_instructions

    # ==================== Query Handlers ====================

    @workflow.query
    def get_status(self) -> WorkflowStatus:
        """Query the current workflow status.

        Returns:
            Current status including phase, progress, and waiting state
        """
        return WorkflowStatus(
            phase=self._phase,
            question=self._question,
            model=self._model,
            plan_summary=self._format_plan_summary() if self._plan else None,
            queries=self._queries.queries if self._queries else [],
            search_results_count=self._search_results.total_results if self._search_results else 0,
            successful_searches=len(self._search_results.results_by_query) if self._search_results else 0,
            failed_searches=len(self._search_results.failed_queries) if self._search_results else 0,
            error_message=self._error_message,
            waiting_for_input=self._waiting_for_input,
            waiting_phase=self._phase.value if self._waiting_for_input else None,
        )

    @workflow.query
    def get_partial_results(self) -> PartialResults:
        """Query partial results collected so far.

        Returns:
            Partial results including plan, queries, and search results
        """
        plan_dict = None
        if self._plan:
            plan_dict = {
                "original_question": self._plan.original_question,
                "sub_topics": self._plan.sub_topics,
                "research_areas": self._plan.research_areas,
                "key_concepts": self._plan.key_concepts,
                "suggested_depth": self._plan.suggested_depth,
            }

        search_summary = None
        if self._search_results:
            search_summary = {
                query: [
                    {"title": r.title, "url": r.url, "snippet": r.snippet[:100] + "..."}
                    for r in results[:3]  # First 3 results per query
                ]
                for query, results in self._search_results.results_by_query.items()
            }

        report_draft = None
        if self._report:
            report_draft = self.synthesizer.format_report_as_markdown(self._report)

        return PartialResults(
            phase=self._phase,
            plan=plan_dict,
            queries=self._queries.queries if self._queries else [],
            search_results=search_summary,
            report_draft=report_draft,
        )

    # ==================== Main Workflow ====================

    @workflow.run
    async def run(self, input: ResearchWorkflowInput) -> ResearchWorkflowOutput:
        """Execute the research workflow.

        Args:
            input: Workflow input with question and configuration

        Returns:
            Research output with report and metadata
        """
        workflow.logger.info(f"Starting research workflow for: {input.question}")

        # Initialize state
        self._question = input.question
        self._model = input.model

        # Configure agents with the specified model
        self.planner = PlannerAgent(model=input.model)
        self.query_generator = QueryGeneratorAgent(model=input.model)
        self.synthesizer = SynthesizerAgent(model=input.model)

        # Define retry policies
        llm_retry_policy = RetryPolicy(
            initial_interval=timedelta(seconds=1),
            backoff_coefficient=2.0,
            maximum_interval=timedelta(seconds=30),
            maximum_attempts=5,
        )

        search_retry_policy = RetryPolicy(
            initial_interval=timedelta(seconds=2),
            backoff_coefficient=2.0,
            maximum_interval=timedelta(seconds=60),
            maximum_attempts=3,
        )

        try:
            # Phase 1: Planning
            self._phase = WorkflowPhase.PLANNING
            workflow.logger.info("Phase 1: Planning research approach")
            self._plan = await self._execute_planning(
                input.question, llm_retry_policy
            )

            # Human-in-the-loop: Review plan
            if input.human_in_the_loop:
                self._phase = WorkflowPhase.PLANNING_REVIEW
                should_continue = await self._wait_for_user_decision(
                    "planning", input.review_timeout_seconds
                )
                if not should_continue:
                    return self._create_cancelled_output()

                # Handle regeneration request
                while self._user_decision.decision == UserDecision.REGENERATE:
                    self._phase = WorkflowPhase.PLANNING
                    additional = self._additional_instructions
                    modified_question = f"{input.question}\n\nAdditional instructions: {additional}" if additional else input.question
                    self._plan = await self._execute_planning(
                        modified_question, llm_retry_policy
                    )
                    self._phase = WorkflowPhase.PLANNING_REVIEW
                    self._user_decision = UserDecisionSignal()  # Reset
                    should_continue = await self._wait_for_user_decision(
                        "planning", input.review_timeout_seconds
                    )
                    if not should_continue:
                        return self._create_cancelled_output()

            # Phase 2: Query Generation
            self._phase = WorkflowPhase.QUERY_GENERATION
            workflow.logger.info("Phase 2: Generating search queries")

            # Apply any additional instructions from plan review
            plan_for_queries = self._plan
            if self._additional_instructions and input.human_in_the_loop:
                # Add instructions to key concepts for better query generation
                plan_for_queries = ResearchPlan(
                    original_question=self._plan.original_question,
                    sub_topics=self._plan.sub_topics,
                    research_areas=self._plan.research_areas,
                    key_concepts=self._plan.key_concepts + [self._additional_instructions],
                    suggested_depth=self._plan.suggested_depth,
                )
                self._additional_instructions = ""  # Reset

            self._queries = await self._execute_query_generation(
                plan_for_queries, llm_retry_policy
            )

            # Limit queries if needed
            search_queries = self._queries.queries[: input.max_search_queries]

            # Phase 3: Parallel Search
            self._phase = WorkflowPhase.SEARCHING
            workflow.logger.info(f"Phase 3: Executing {len(search_queries)} searches")
            self._search_results = await self._execute_parallel_searches(
                search_queries, input.max_results_per_search, search_retry_policy
            )

            # Human-in-the-loop: Review search results
            if input.human_in_the_loop:
                self._phase = WorkflowPhase.SEARCH_REVIEW
                self._user_decision = UserDecisionSignal()  # Reset
                should_continue = await self._wait_for_user_decision(
                    "search", input.review_timeout_seconds
                )
                if not should_continue:
                    return self._create_cancelled_output()

                # Handle request for more searches
                while self._user_decision.decision == UserDecision.REGENERATE:
                    self._phase = WorkflowPhase.SEARCHING
                    additional_queries = [self._additional_instructions] if self._additional_instructions else []
                    if additional_queries:
                        additional_results = await self._execute_parallel_searches(
                            additional_queries, input.max_results_per_search, search_retry_policy
                        )
                        # Merge results
                        for query, results in additional_results.results_by_query.items():
                            self._search_results.results_by_query[query] = results
                            self._search_results.total_results += len(results)

                    self._phase = WorkflowPhase.SEARCH_REVIEW
                    self._user_decision = UserDecisionSignal()
                    self._additional_instructions = ""
                    should_continue = await self._wait_for_user_decision(
                        "search", input.review_timeout_seconds
                    )
                    if not should_continue:
                        return self._create_cancelled_output()

            # Check if we have enough results to continue
            if not self.searcher.should_continue_with_partial_results(self._search_results):
                self._phase = WorkflowPhase.FAILED
                self._error_message = "Insufficient search results"
                workflow.logger.error("Insufficient search results, aborting synthesis")
                return ResearchWorkflowOutput(
                    report_markdown="# Research Failed\n\nInsufficient search results to generate a meaningful report.",
                    plan=self._plan,
                    queries=self._queries,
                    search_stats=self._get_search_stats(),
                )

            # Phase 4: Synthesis
            self._phase = WorkflowPhase.SYNTHESIZING
            workflow.logger.info("Phase 4: Synthesizing research report")

            # Apply any additional focus from search review
            synthesis_plan = self._plan
            if self._additional_instructions and input.human_in_the_loop:
                synthesis_plan = ResearchPlan(
                    original_question=f"{self._plan.original_question}\n\nFocus on: {self._additional_instructions}",
                    sub_topics=self._plan.sub_topics,
                    research_areas=self._plan.research_areas,
                    key_concepts=self._plan.key_concepts,
                    suggested_depth=self._plan.suggested_depth,
                )

            self._report = await self._execute_synthesis(
                synthesis_plan, self._search_results, llm_retry_policy
            )

            # Format the final report
            report_markdown = self.synthesizer.format_report_as_markdown(self._report)

            self._phase = WorkflowPhase.COMPLETED
            workflow.logger.info("Research workflow completed successfully")

            return ResearchWorkflowOutput(
                report_markdown=report_markdown,
                report=self._report,
                plan=self._plan,
                queries=self._queries,
                search_stats=self._get_search_stats(),
            )

        except Exception as e:
            self._phase = WorkflowPhase.FAILED
            self._error_message = str(e)
            raise

    # ==================== Helper Methods ====================

    async def _wait_for_user_decision(
        self, phase_name: str, timeout_seconds: int
    ) -> bool:
        """Wait for user decision with timeout.

        Args:
            phase_name: Name of the phase waiting for review
            timeout_seconds: Maximum time to wait

        Returns:
            True if should continue, False if cancelled
        """
        self._waiting_for_input = True
        self._user_decision = UserDecisionSignal(decision=UserDecision.WAITING)

        workflow.logger.info(f"Waiting for user decision on {phase_name} phase...")

        try:
            await workflow.wait_condition(
                lambda: self._user_decision.decision != UserDecision.WAITING,
                timeout=timedelta(seconds=timeout_seconds),
            )
        except asyncio.TimeoutError:
            workflow.logger.info(f"Review timeout, auto-approving {phase_name}")
            self._user_decision = UserDecisionSignal(decision=UserDecision.APPROVE)

        self._waiting_for_input = False

        if self._user_decision.decision == UserDecision.CANCEL:
            workflow.logger.info("Workflow cancelled by user")
            return False

        return True

    def _create_cancelled_output(self) -> ResearchWorkflowOutput:
        """Create output for cancelled workflow."""
        self._phase = WorkflowPhase.CANCELLED
        return ResearchWorkflowOutput(
            report_markdown="# Research Cancelled\n\nThe research workflow was cancelled by user.",
            plan=self._plan,
            queries=self._queries,
            search_stats=self._get_search_stats(),
            was_cancelled=True,
        )

    def _get_search_stats(self) -> dict:
        """Get search statistics."""
        if not self._search_results:
            return {"total_results": 0, "successful_queries": 0, "failed_queries": 0}
        return {
            "total_results": self._search_results.total_results,
            "successful_queries": len(self._search_results.results_by_query),
            "failed_queries": len(self._search_results.failed_queries),
        }

    def _format_plan_summary(self) -> str:
        """Format plan as a summary string."""
        if not self._plan:
            return ""
        return (
            f"Sub-topics: {', '.join(self._plan.sub_topics[:3])}... | "
            f"Areas: {', '.join(self._plan.research_areas[:2])}... | "
            f"Depth: {self._plan.suggested_depth}"
        )

    async def _execute_planning(
        self, question: str, retry_policy: RetryPolicy
    ) -> ResearchPlan:
        """Execute the planning phase."""
        from activities import llm_completion

        request = self.planner.create_request(question)
        response = await workflow.execute_activity(
            llm_completion,
            request,
            start_to_close_timeout=timedelta(seconds=120),
            retry_policy=retry_policy,
        )
        return self.planner.parse_response(question, response)

    async def _execute_query_generation(
        self, plan: ResearchPlan, retry_policy: RetryPolicy
    ) -> SearchQueries:
        """Execute the query generation phase."""
        from activities import llm_completion

        request = self.query_generator.create_request(plan)
        response = await workflow.execute_activity(
            llm_completion,
            request,
            start_to_close_timeout=timedelta(seconds=120),
            retry_policy=retry_policy,
        )
        return self.query_generator.parse_response(response)

    async def _execute_parallel_searches(
        self,
        queries: list[str],
        max_results: int,
        retry_policy: RetryPolicy,
    ) -> SearchResults:
        """Execute parallel searches with graceful degradation."""
        from activities import web_search

        results = self.searcher.create_search_results_container()

        async def execute_single_search(query: str) -> tuple[str, SearchResponse | Exception]:
            try:
                request = SearchRequest(query=query, max_results=max_results)
                response = await workflow.execute_activity(
                    web_search,
                    request,
                    start_to_close_timeout=timedelta(seconds=60),
                    retry_policy=retry_policy,
                )
                return (query, response)
            except Exception as e:
                workflow.logger.warning(f"Search failed for '{query}': {e}")
                return (query, e)

        search_tasks = [execute_single_search(query) for query in queries]
        search_results = await asyncio.gather(*search_tasks, return_exceptions=True)

        for result in search_results:
            if isinstance(result, Exception):
                workflow.logger.warning(f"Search task exception: {result}")
                continue

            query, response = result
            if isinstance(response, Exception):
                results.add_failure(query, str(response))
            else:
                results.add_results(query, response)

        workflow.logger.info(
            f"Search phase complete: {results.total_results} results from "
            f"{len(results.results_by_query)} successful searches, "
            f"{len(results.failed_queries)} failed"
        )

        return results

    async def _execute_synthesis(
        self,
        plan: ResearchPlan,
        search_results: SearchResults,
        retry_policy: RetryPolicy,
    ) -> ResearchReport:
        """Execute the synthesis phase."""
        from activities import llm_completion

        request = self.synthesizer.create_request(plan, search_results)
        response = await workflow.execute_activity(
            llm_completion,
            request,
            start_to_close_timeout=timedelta(seconds=300),
            retry_policy=retry_policy,
        )
        return self.synthesizer.parse_response(response)
