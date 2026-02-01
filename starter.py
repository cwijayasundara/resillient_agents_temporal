"""Workflow starter for the research workflow.

Starts a research workflow execution and waits for the result.

Usage:
    uv run python starter.py "Your research question here"
    uv run python starter.py --model gpt-5-mini "Your research question"
    uv run python starter.py --human-in-the-loop "Your research question"
    uv run python starter.py --async "Your research question"  # Don't wait for result

Requirements:
    - Temporal server running (temporal server start-dev)
    - Worker running (uv run python worker.py)
    - .env file with API keys (copy from .env.example)
"""

import argparse
import asyncio
import logging
import sys
import uuid
from pathlib import Path

from dotenv import load_dotenv
from temporalio.client import Client

# Load environment variables from .env file
env_path = Path(__file__).parent / ".env"
load_dotenv(env_path)

from workflows import ResearchWorkflow, ResearchWorkflowInput

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)

# Task queue name (must match worker)
TASK_QUEUE = "research-task-queue"


async def start_workflow(
    question: str,
    model: str = "gpt-5-mini",
    max_queries: int = 6,
    wait_for_result: bool = True,
    human_in_the_loop: bool = False,
    review_timeout: int = 3600,
) -> str | None:
    """Start the research workflow.

    Args:
        question: Research question to investigate
        model: LLM model to use
        max_queries: Maximum number of search queries
        wait_for_result: Whether to wait for workflow completion
        human_in_the_loop: Enable human review points
        review_timeout: Timeout for human reviews in seconds

    Returns:
        Workflow ID if async, None otherwise
    """
    logger.info("Connecting to Temporal server...")
    client = await Client.connect("localhost:7233")

    # Create workflow input
    workflow_input = ResearchWorkflowInput(
        question=question,
        model=model,
        max_search_queries=max_queries,
        max_results_per_search=5,
        human_in_the_loop=human_in_the_loop,
        review_timeout_seconds=review_timeout,
    )

    # Generate unique workflow ID
    workflow_id = f"research-{uuid.uuid4().hex[:8]}"

    logger.info(f"Starting workflow: {workflow_id}")
    logger.info(f"Question: {question}")
    logger.info(f"Model: {model}")
    if human_in_the_loop:
        logger.info("Human-in-the-loop: ENABLED")
        logger.info(f"Review timeout: {review_timeout}s")

    # Start the workflow
    handle = await client.start_workflow(
        ResearchWorkflow.run,
        workflow_input,
        id=workflow_id,
        task_queue=TASK_QUEUE,
    )

    logger.info(f"Workflow started with ID: {handle.id}")

    if human_in_the_loop and not wait_for_result:
        print(f"\nWorkflow started with human-in-the-loop: {handle.id}")
        print("\nUse the interact.py script to review and approve phases:")
        print(f"  uv run python interact.py status {handle.id}")
        print(f"  uv run python interact.py approve {handle.id}")
        print(f"  uv run python interact.py edit {handle.id} 'focus on X'")
        return handle.id

    if wait_for_result:
        if human_in_the_loop:
            print("\nHuman-in-the-loop mode enabled.")
            print("The workflow will pause for your review after planning and search phases.")
            print(f"\nTo interact with the workflow, use:")
            print(f"  uv run python interact.py status {handle.id}")
            print(f"  uv run python interact.py approve {handle.id}")
            print("")

        logger.info("Waiting for workflow to complete...")
        result = await handle.result()

        # Print the report
        print("\n" + "=" * 80)
        if result.was_cancelled:
            print("WORKFLOW CANCELLED")
        else:
            print("RESEARCH REPORT")
        print("=" * 80 + "\n")
        print(result.report_markdown)

        # Print stats
        if result.search_stats:
            print("\n" + "-" * 40)
            print("Search Statistics:")
            print(f"  - Total results: {result.search_stats['total_results']}")
            print(f"  - Successful queries: {result.search_stats['successful_queries']}")
            print(f"  - Failed queries: {result.search_stats['failed_queries']}")
        return None
    else:
        print(f"Workflow started asynchronously: {handle.id}")
        print(f"Use 'temporal workflow show -w {handle.id}' to check status")
        return handle.id


def main() -> None:
    """Parse arguments and run the workflow."""
    parser = argparse.ArgumentParser(
        description="Start a research workflow",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
    uv run python starter.py "What are the latest developments in AI agents?"
    uv run python starter.py --model gpt-5-mini "Explain quantum computing"
    uv run python starter.py --human-in-the-loop "AI safety research"
    uv run python starter.py --async "History of the internet"
        """,
    )

    parser.add_argument(
        "question",
        type=str,
        help="The research question to investigate",
    )

    parser.add_argument(
        "--model",
        type=str,
        default="gpt-5-mini",
        help="LLM model to use (default: gpt-5-mini)",
    )

    parser.add_argument(
        "--max-queries",
        type=int,
        default=6,
        help="Maximum number of search queries (default: 6)",
    )

    parser.add_argument(
        "--async",
        dest="run_async",
        action="store_true",
        help="Start workflow without waiting for result",
    )

    parser.add_argument(
        "--human-in-the-loop",
        "-H",
        action="store_true",
        help="Enable human review points after planning and search phases",
    )

    parser.add_argument(
        "--review-timeout",
        type=int,
        default=3600,
        help="Timeout for human reviews in seconds (default: 3600 = 1 hour)",
    )

    args = parser.parse_args()

    if not args.question.strip():
        parser.error("Research question cannot be empty")

    asyncio.run(
        start_workflow(
            question=args.question,
            model=args.model,
            max_queries=args.max_queries,
            wait_for_result=not args.run_async,
            human_in_the_loop=args.human_in_the_loop,
            review_timeout=args.review_timeout,
        )
    )


if __name__ == "__main__":
    main()
