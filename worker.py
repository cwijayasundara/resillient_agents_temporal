"""Temporal worker for the research workflow.

This worker registers activities and workflows with the Temporal server
and processes workflow and activity tasks.

Usage:
    uv run python worker.py

Requirements:
    - Temporal server running (temporal server start-dev)
    - .env file with API keys (copy from .env.example)
"""

import asyncio
import logging
import sys
from pathlib import Path

from dotenv import load_dotenv
from temporalio.client import Client

# Load environment variables from .env file
env_path = Path(__file__).parent / ".env"
load_dotenv(env_path)
from temporalio.worker import Worker

from activities import llm_completion, web_search
from workflows import ResearchWorkflow

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)

# Task queue name
TASK_QUEUE = "research-task-queue"


async def main() -> None:
    """Start the Temporal worker."""
    logger.info("Connecting to Temporal server...")

    # Connect to Temporal server
    client = await Client.connect("localhost:7233")

    logger.info(f"Starting worker on task queue: {TASK_QUEUE}")

    # Create and run the worker
    worker = Worker(
        client,
        task_queue=TASK_QUEUE,
        workflows=[ResearchWorkflow],
        activities=[llm_completion, web_search],
    )

    logger.info("Worker started. Press Ctrl+C to stop.")

    try:
        await worker.run()
    except asyncio.CancelledError:
        logger.info("Worker stopped.")


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.info("Shutting down worker...")
        sys.exit(0)
