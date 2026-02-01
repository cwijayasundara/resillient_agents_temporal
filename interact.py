"""Interact with running research workflows.

This script allows you to:
- Query workflow status and partial results
- Send approval/edit/cancel signals for human-in-the-loop

Usage:
    uv run python interact.py status <workflow-id>
    uv run python interact.py results <workflow-id>
    uv run python interact.py approve <workflow-id>
    uv run python interact.py edit <workflow-id> "additional instructions"
    uv run python interact.py regenerate <workflow-id> "try a different approach"
    uv run python interact.py cancel <workflow-id>

Requirements:
    - Temporal server running (temporal server start-dev)
    - .env file with API keys (copy from .env.example)
"""

import argparse
import asyncio
import json
import logging
import sys
from pathlib import Path

from dotenv import load_dotenv
from temporalio.client import Client

# Load environment variables from .env file
env_path = Path(__file__).parent / ".env"
load_dotenv(env_path)

from workflows import (
    ResearchWorkflow,
    UserDecision,
    UserDecisionSignal,
    WorkflowStatus,
    PartialResults,
)

# Configure logging
logging.basicConfig(
    level=logging.WARNING,  # Less verbose for interactive use
    format="%(message)s",
)
logger = logging.getLogger(__name__)


async def get_workflow_handle(client: Client, workflow_id: str):
    """Get a handle to an existing workflow."""
    return client.get_workflow_handle(workflow_id)


async def query_status(workflow_id: str) -> None:
    """Query and display the current workflow status."""
    client = await Client.connect("localhost:7233")
    handle = await get_workflow_handle(client, workflow_id)

    try:
        status: WorkflowStatus = await handle.query(ResearchWorkflow.get_status)

        print("\n" + "=" * 60)
        print(f"WORKFLOW STATUS: {workflow_id}")
        print("=" * 60)
        print(f"\nPhase: {status.phase}")
        print(f"Question: {status.question}")
        print(f"Model: {status.model}")

        if status.waiting_for_input:
            print(f"\n⏳ WAITING FOR INPUT at {status.waiting_phase} phase")
            print("\nActions available:")
            print(f"  - Approve:    uv run python interact.py approve {workflow_id}")
            print(f"  - Edit:       uv run python interact.py edit {workflow_id} 'instructions'")
            print(f"  - Regenerate: uv run python interact.py regenerate {workflow_id} 'try X'")
            print(f"  - Cancel:     uv run python interact.py cancel {workflow_id}")

        if status.plan_summary:
            print(f"\nPlan: {status.plan_summary}")

        if status.queries:
            print(f"\nQueries ({len(status.queries)}):")
            for i, q in enumerate(status.queries[:5], 1):
                print(f"  {i}. {q}")
            if len(status.queries) > 5:
                print(f"  ... and {len(status.queries) - 5} more")

        if status.search_results_count > 0:
            print(f"\nSearch Results:")
            print(f"  - Total results: {status.search_results_count}")
            print(f"  - Successful searches: {status.successful_searches}")
            print(f"  - Failed searches: {status.failed_searches}")

        if status.error_message:
            print(f"\n❌ Error: {status.error_message}")

        print("")

    except Exception as e:
        print(f"Error querying workflow: {e}")
        sys.exit(1)


async def query_results(workflow_id: str) -> None:
    """Query and display partial results."""
    client = await Client.connect("localhost:7233")
    handle = await get_workflow_handle(client, workflow_id)

    try:
        results: PartialResults = await handle.query(ResearchWorkflow.get_partial_results)

        print("\n" + "=" * 60)
        print(f"PARTIAL RESULTS: {workflow_id}")
        print("=" * 60)
        print(f"\nCurrent Phase: {results.phase}")

        if results.plan:
            print("\n--- RESEARCH PLAN ---")
            print(f"Question: {results.plan['original_question']}")
            print(f"\nSub-topics:")
            for topic in results.plan['sub_topics']:
                print(f"  - {topic}")
            print(f"\nResearch Areas:")
            for area in results.plan['research_areas']:
                print(f"  - {area}")
            print(f"\nKey Concepts:")
            for concept in results.plan['key_concepts']:
                print(f"  - {concept}")
            print(f"\nSuggested Depth: {results.plan['suggested_depth']}")

        if results.queries:
            print("\n--- SEARCH QUERIES ---")
            for i, query in enumerate(results.queries, 1):
                print(f"  {i}. {query}")

        if results.search_results:
            print("\n--- SEARCH RESULTS (Preview) ---")
            for query, items in results.search_results.items():
                print(f"\nQuery: {query}")
                for item in items:
                    print(f"  • {item['title']}")
                    print(f"    {item['snippet']}")

        if results.report_draft:
            print("\n--- REPORT DRAFT ---")
            print(results.report_draft[:2000])
            if len(results.report_draft) > 2000:
                print("\n... (truncated)")

        print("")

    except Exception as e:
        print(f"Error querying results: {e}")
        sys.exit(1)


async def send_decision(
    workflow_id: str,
    decision: UserDecision,
    additional_instructions: str = "",
) -> None:
    """Send a decision signal to the workflow."""
    client = await Client.connect("localhost:7233")
    handle = await get_workflow_handle(client, workflow_id)

    try:
        # First check if workflow is waiting for input
        status: WorkflowStatus = await handle.query(ResearchWorkflow.get_status)

        if not status.waiting_for_input:
            print(f"Workflow is not waiting for input (current phase: {status.phase})")
            print("No action needed.")
            return

        signal_data = UserDecisionSignal(
            decision=decision,
            additional_instructions=additional_instructions,
            phase=status.waiting_phase or "",
        )

        await handle.signal(ResearchWorkflow.user_decision, signal_data)

        action_map = {
            UserDecision.APPROVE: "approved",
            UserDecision.EDIT: "edited with instructions",
            UserDecision.REGENERATE: "requested regeneration",
            UserDecision.CANCEL: "cancelled",
        }

        print(f"\n✓ Workflow {action_map.get(decision, 'updated')}")
        if additional_instructions:
            print(f"  Instructions: {additional_instructions}")
        print(f"\nWorkflow will continue from {status.waiting_phase} phase.")

    except Exception as e:
        print(f"Error sending signal: {e}")
        sys.exit(1)


def main() -> None:
    """Parse arguments and execute commands."""
    parser = argparse.ArgumentParser(
        description="Interact with running research workflows",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Commands:
  status <id>                    Show workflow status
  results <id>                   Show partial results
  approve <id>                   Approve current phase and continue
  edit <id> "instructions"       Approve with additional instructions
  regenerate <id> "instructions" Regenerate current phase with changes
  cancel <id>                    Cancel the workflow

Examples:
    uv run python interact.py status research-abc123
    uv run python interact.py approve research-abc123
    uv run python interact.py edit research-abc123 "focus more on safety"
    uv run python interact.py regenerate research-abc123 "include more recent sources"
    uv run python interact.py cancel research-abc123
        """,
    )

    parser.add_argument(
        "command",
        type=str,
        choices=["status", "results", "approve", "edit", "regenerate", "cancel"],
        help="Command to execute",
    )

    parser.add_argument(
        "workflow_id",
        type=str,
        help="Workflow ID to interact with",
    )

    parser.add_argument(
        "instructions",
        type=str,
        nargs="?",
        default="",
        help="Additional instructions (for edit/regenerate commands)",
    )

    args = parser.parse_args()

    if args.command == "status":
        asyncio.run(query_status(args.workflow_id))

    elif args.command == "results":
        asyncio.run(query_results(args.workflow_id))

    elif args.command == "approve":
        asyncio.run(send_decision(args.workflow_id, UserDecision.APPROVE))

    elif args.command == "edit":
        if not args.instructions:
            print("Error: 'edit' command requires instructions")
            print("Usage: uv run python interact.py edit <workflow-id> 'instructions'")
            sys.exit(1)
        asyncio.run(send_decision(
            args.workflow_id,
            UserDecision.EDIT,
            args.instructions,
        ))

    elif args.command == "regenerate":
        asyncio.run(send_decision(
            args.workflow_id,
            UserDecision.REGENERATE,
            args.instructions,
        ))

    elif args.command == "cancel":
        asyncio.run(send_decision(args.workflow_id, UserDecision.CANCEL))


if __name__ == "__main__":
    main()
