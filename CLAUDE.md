# Claude Code Project Context

This document provides context for Claude Code when working on this project.

## Project Overview

This is a **Temporal + LangChain + LiteLLM multi-agent research application** that demonstrates production-ready patterns for building resilient AI agents.

### Core Technologies
- **Temporal** (v1.9+) - Durable workflow execution
- **LiteLLM** (v1.0+) - Multi-provider LLM abstraction
- **LangChain** (v0.3+) - Agent framework (used for patterns, not runtime)
- **Python 3.10+** - Async/await patterns throughout

## Architecture

### Workflow Structure
```
ResearchWorkflow (4 phases)
├── Phase 1: Planning (LLM activity)
│   └── Optional: PLANNING_REVIEW (human-in-the-loop)
├── Phase 2: Query Generation (LLM activity)
├── Phase 3: Parallel Search (multiple search activities)
│   └── Optional: SEARCH_REVIEW (human-in-the-loop)
└── Phase 4: Synthesis (LLM activity)
```

### Key Components

| Component | Location | Purpose |
|-----------|----------|---------|
| `llm_completion` | `activities/llm_activity.py` | LiteLLM wrapper with retry classification |
| `web_search` | `activities/search_activity.py` | DuckDuckGo search activity |
| `ResearchWorkflow` | `workflows/research_workflow.py` | Main orchestration with signals/queries |
| `interact.py` | Root | CLI for workflow interaction |

## Important Patterns

### 1. LiteLLM Activity Pattern
```python
# Disable library retries - Temporal handles them
litellm.drop_params = True  # Auto-drop unsupported params per model
kwargs["num_retries"] = 0

# Classify errors
NON_RETRYABLE_ERRORS = (AuthenticationError, BadRequestError, ...)
RETRYABLE_ERRORS = (RateLimitError, ServiceUnavailableError, ...)
```

### 2. Human-in-the-Loop Pattern
```python
# Signal handler
@workflow.signal
async def user_decision(self, decision: UserDecisionSignal) -> None:
    self._user_decision = decision

# Wait for decision
await workflow.wait_condition(
    lambda: self._user_decision.decision != UserDecision.WAITING,
    timeout=timedelta(seconds=timeout),
)
```

### 3. Query Handlers
```python
@workflow.query
def get_status(self) -> WorkflowStatus:
    return WorkflowStatus(phase=self._phase, ...)

@workflow.query
def get_partial_results(self) -> PartialResults:
    return PartialResults(plan=self._plan, ...)
```

### 4. Parallel Execution with Graceful Degradation
```python
search_results = await asyncio.gather(*search_tasks, return_exceptions=True)
# Process results, continue even if some fail
```

## Code Conventions

### Dataclasses for All Data Transfer
- Use `@dataclass` for all request/response models
- Located in `activities/models.py` and `workflows/signals.py`

### Error Handling
- Non-retryable: `raise ApplicationError(..., non_retryable=True)`
- Retryable: `raise` (let Temporal handle)

### Logging
- Use `workflow.logger` in workflows
- Use `activity.logger` in activities
- Use `logging.getLogger(__name__)` elsewhere

### Async Throughout
- All activities are async (`async def`)
- All workflow methods are async
- Use `await asyncio.gather()` for parallelism

## Environment Setup

### Required Environment Variables
```bash
OPENAI_API_KEY=...      # For gpt-5-mini, etc.
ANTHROPIC_API_KEY=...   # For claude models
GOOGLE_API_KEY=...      # For gemini models
```

### Running the Application
```bash
# Terminal 1: Temporal server
temporal server start-dev

# Terminal 2: Worker
uv run python worker.py

# Terminal 3: Start workflow
uv run python starter.py --human-in-the-loop "Research question"

# Terminal 4: Interact with workflow
uv run python interact.py status <workflow-id>
uv run python interact.py approve <workflow-id>
```

## Testing Workflows

### Manual Testing
```bash
# Basic workflow
uv run python starter.py "Test question"

# Human-in-the-loop
uv run python starter.py --human-in-the-loop "Test question"
# Then use interact.py to approve/edit
```

### Failure Testing
- Kill worker mid-workflow, restart - should resume
- Simulate rate limits - Temporal retries automatically
- Network failures - transparent retry

## Temporal Concepts Used

| Concept | Usage |
|---------|-------|
| **Workflows** | `ResearchWorkflow` orchestrates the 4 phases |
| **Activities** | `llm_completion`, `web_search` |
| **Signals** | `user_decision` for human input |
| **Queries** | `get_status`, `get_partial_results` |
| **Retry Policies** | Configured per activity type |
| **Timeouts** | `start_to_close_timeout` on all activities |

## Features Not Yet Implemented

These can be added based on requirements:

1. **Child Workflows** - Split phases into separate workflows
2. **Activity Heartbeats** - Progress reporting for synthesis
3. **Continue-As-New** - For very long workflow histories
4. **Schedules** - Recurring research jobs
5. **Search Attributes** - Custom searchable metadata
6. **Saga/Compensations** - Cleanup on failure
7. **Update Handlers** - Synchronous mid-workflow updates

## Common Issues

### "gpt-5 models don't support temperature"
- Fixed by `litellm.drop_params = True` in `llm_activity.py`

### "command not found: python"
- Use `uv run python` instead of `python`

### Search returns 0 results
- Using `ddgs` package (not deprecated `duckduckgo-search`)
- Check for rate limiting

### Workflow not responding to signals
- Ensure worker is running
- Check workflow is in `*_REVIEW` phase
- Verify workflow ID is correct

## Comparison with Observability Tools

Temporal is **orchestration**, not observability:

| Need | Tool |
|------|------|
| Durable execution | **Temporal** |
| LLM tracing | LangSmith, Langfuse |
| Token tracking | LangSmith, MLflow |
| Prompt debugging | LangSmith |
| Crash recovery | **Temporal** |

**Recommended:** Use Temporal + LangSmith/Langfuse together for production.

## File Dependency Graph

```
starter.py / interact.py
    └── workflows/
        ├── __init__.py
        ├── research_workflow.py
        │   ├── signals.py (UserDecision, WorkflowStatus, etc.)
        │   └── imports activities & agents
        └── signals.py

worker.py
    └── activities/
        ├── __init__.py
        ├── llm_activity.py
        ├── search_activity.py
        └── models.py

agents/
    ├── planner.py
    ├── query_generator.py
    ├── searcher.py
    └── synthesizer.py
```

## Key Design Decisions

1. **LiteLLM over direct OpenAI SDK** - Multi-provider support
2. **Agents as prompt templates, not autonomous** - Activities call LLM
3. **Dataclasses over Pydantic in workflows** - Temporal serialization compatibility
4. **Human-in-the-loop as opt-in** - `--human-in-the-loop` flag
5. **Parallel search with graceful degradation** - Continue with partial results
6. **Separate interact.py CLI** - Clean separation of concerns
