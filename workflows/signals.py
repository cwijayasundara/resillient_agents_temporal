"""Signal and query models for human-in-the-loop workflows."""

from dataclasses import dataclass, field
from enum import StrEnum


class UserDecision(StrEnum):
    """User decision options for human-in-the-loop."""

    WAITING = "WAITING"  # Still waiting for user decision
    APPROVE = "APPROVE"  # Approve and continue to next phase
    EDIT = "EDIT"  # Edit with additional instructions
    REGENERATE = "REGENERATE"  # Regenerate current phase
    CANCEL = "CANCEL"  # Cancel the workflow


class WorkflowPhase(StrEnum):
    """Current phase of the research workflow."""

    INITIALIZED = "INITIALIZED"
    PLANNING = "PLANNING"
    PLANNING_REVIEW = "PLANNING_REVIEW"  # Waiting for user approval
    QUERY_GENERATION = "QUERY_GENERATION"
    SEARCHING = "SEARCHING"
    SEARCH_REVIEW = "SEARCH_REVIEW"  # Waiting for user approval
    SYNTHESIZING = "SYNTHESIZING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"


@dataclass
class UserDecisionSignal:
    """Signal data for user decisions."""

    decision: UserDecision = UserDecision.WAITING
    additional_instructions: str = ""
    phase: str = ""  # Which phase this decision is for


@dataclass
class WorkflowStatus:
    """Current status of the workflow for queries."""

    phase: WorkflowPhase
    question: str
    model: str
    plan_summary: str | None = None
    queries: list[str] = field(default_factory=list)
    search_results_count: int = 0
    successful_searches: int = 0
    failed_searches: int = 0
    error_message: str | None = None
    waiting_for_input: bool = False
    waiting_phase: str | None = None


@dataclass
class PartialResults:
    """Partial results available during workflow execution."""

    phase: WorkflowPhase
    plan: dict | None = None
    queries: list[str] = field(default_factory=list)
    search_results: dict | None = None  # query -> results summary
    report_draft: str | None = None
