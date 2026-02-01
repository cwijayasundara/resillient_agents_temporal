# Temporal + LangChain + LiteLLM Multi-Agent Research

A resilient multi-agent research application demonstrating production-ready AI agent patterns using:
- **Temporal** - Durable execution, fault tolerance, and workflow orchestration
- **LangChain** - Agent framework and chain orchestration
- **LiteLLM** - Multi-provider LLM abstraction

## Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                     Research Workflow                            │
│                                                                  │
│  ┌──────────┐   ┌───────────┐   ┌──────────┐   ┌────────────┐  │
│  │ Planning │ → │  Query    │ → │ Search   │ → │ Synthesis  │  │
│  │  Agent   │   │ Generator │   │  Agent   │   │   Agent    │  │
│  └────┬─────┘   └─────┬─────┘   └────┬─────┘   └─────┬──────┘  │
│       │               │              │               │          │
│       ▼               ▼              ▼               ▼          │
│  ┌─────────────────────────────────────────────────────────┐   │
│  │              Temporal Activities                         │   │
│  │  ┌──────────────────┐    ┌─────────────────────┐        │   │
│  │  │ LLM Completion   │    │   Web Search        │        │   │
│  │  │ (LiteLLM)        │    │   (DuckDuckGo)      │        │   │
│  │  └──────────────────┘    └─────────────────────┘        │   │
│  └─────────────────────────────────────────────────────────┘   │
│                                                                  │
│  ┌─────────────────────────────────────────────────────────┐   │
│  │           Human-in-the-Loop (Signals & Queries)          │   │
│  │  • Pause for review after planning and search phases    │   │
│  │  • Query status and partial results at any time         │   │
│  │  • Approve, edit, regenerate, or cancel workflow        │   │
│  └─────────────────────────────────────────────────────────┘   │
└─────────────────────────────────────────────────────────────────┘
```

## Why Temporal for AI Agents?

### The Problem with Traditional Agent Architectures

Traditional AI agents run as stateless processes. When failures occur:
- **Crashes lose all progress** - must restart from scratch
- **Wasted tokens and compute** - re-run expensive LLM calls
- **No durability** - long-running tasks are fragile
- **Complex retry logic** - manual error handling everywhere

### How Temporal Solves This

Temporal provides **durable execution** - your agent workflow survives any failure:

| Challenge | Temporal Solution |
|-----------|-------------------|
| Process crashes | Automatic recovery, resumes exactly where it left off |
| Rate-limited LLMs | Built-in retry with exponential backoff |
| Network failures | Transparent retry, no code changes needed |
| Long-running tasks | Workflows can run for days/weeks/months |
| Human approval needed | Signals pause workflow, queries check status |

### Key Benefits

1. **Reliability** - Workflows complete even through failures
2. **Exactly-once semantics** - No duplicate LLM calls on retry
3. **State persistence** - Survives crashes without losing context
4. **Resource efficiency** - Paused workflows consume no compute
5. **Observability** - Full audit trail of every step
6. **Scalability** - Horizontal scaling with task queues

## Key Resilience Patterns

### 1. Activity-Based LLM Calls
All LLM calls are wrapped in Temporal activities, letting Temporal handle retries:

```python
# Disable library retries, let Temporal handle them
litellm.drop_params = True  # Auto-drop unsupported params
kwargs["num_retries"] = 0
response = await litellm.acompletion(**kwargs)
```

### 2. Non-Retryable vs Retryable Errors
```python
# Authentication, validation = non-retryable (fail fast)
raise ApplicationError(str(exc), non_retryable=True)

# Network, rate limits = retryable (Temporal retries)
raise  # Let Temporal retry with backoff
```

### 3. Parallel Search Execution
Multiple searches run concurrently with fault isolation:

```python
results = await asyncio.gather(*search_tasks, return_exceptions=True)
```

### 4. Graceful Degradation
- Continue with partial results if some searches fail
- Only raise error if ALL searches fail

### 5. Human-in-the-Loop
```python
# Workflow pauses and waits for user decision
await workflow.wait_condition(
    lambda: self._user_decision.decision != UserDecision.WAITING,
    timeout=timedelta(seconds=3600),
)
```

## Setup

### Prerequisites

1. Install [Temporal CLI](https://docs.temporal.io/cli)
2. Python 3.10+
3. API key for your LLM provider

### Installation

```bash
cd temporal_langchain_research
uv sync  # or: pip install -e .
```

### Environment Variables

Create a `.env` file from the template:

```bash
cp .env.example .env
```

Edit `.env` with your API keys:

```bash
# OpenAI API Key (for gpt-5-mini, gpt-5, etc.)
OPENAI_API_KEY=your-openai-api-key-here

# Anthropic API Key (for claude-3-sonnet, claude-3-opus, etc.)
ANTHROPIC_API_KEY=your-anthropic-api-key-here

# Google API Key (for gemini-3-flash, gemini-3-pro, etc.)
GOOGLE_API_KEY=your-google-api-key-here
```

## Usage

### 1. Start Temporal Server

```bash
temporal server start-dev
```

### 2. Start the Worker

```bash
uv run python worker.py
```

### 3. Run a Research Query

```bash
# Basic usage
uv run python starter.py "What are the latest developments in AI agents?"

# Use a specific model
uv run python starter.py --model gpt-5-mini "Explain quantum computing"

# Run asynchronously (don't wait for result)
uv run python starter.py --async "History of the internet"

# Enable human-in-the-loop for review points
uv run python starter.py --human-in-the-loop "AI safety research"
```

## Human-in-the-Loop Mode

Enable interactive review points where the workflow pauses for your approval:

```bash
# Start with human-in-the-loop
uv run python starter.py --human-in-the-loop "Your research question"
```

The workflow will pause after:
1. **Planning phase** - Review the research plan before query generation
2. **Search phase** - Review search results before synthesis

### Interacting with a Running Workflow

Use `interact.py` to query status and send decisions:

```bash
# Check workflow status
uv run python interact.py status <workflow-id>

# View partial results (plan, queries, search results)
uv run python interact.py results <workflow-id>

# Approve and continue to next phase
uv run python interact.py approve <workflow-id>

# Approve with additional instructions
uv run python interact.py edit <workflow-id> "focus more on safety aspects"

# Regenerate current phase with different approach
uv run python interact.py regenerate <workflow-id> "try broader search terms"

# Cancel the workflow
uv run python interact.py cancel <workflow-id>
```

### Workflow Queries (Programmatic)

Query the workflow state at any time:

```python
from temporalio.client import Client
from workflows import ResearchWorkflow

client = await Client.connect("localhost:7233")
handle = client.get_workflow_handle("research-abc123")

# Get current status
status = await handle.query(ResearchWorkflow.get_status)
print(f"Phase: {status.phase}")
print(f"Waiting: {status.waiting_for_input}")

# Get partial results
results = await handle.query(ResearchWorkflow.get_partial_results)
print(f"Plan: {results.plan}")
print(f"Queries: {results.queries}")
```

### Signals for Human Decisions (Programmatic)

Send signals to control workflow execution:

```python
from workflows import UserDecision, UserDecisionSignal

# Approve current phase
await handle.signal(
    ResearchWorkflow.user_decision,
    UserDecisionSignal(decision=UserDecision.APPROVE)
)

# Request changes
await handle.signal(
    ResearchWorkflow.user_decision,
    UserDecisionSignal(
        decision=UserDecision.EDIT,
        additional_instructions="Include more recent sources"
    )
)
```

## Project Structure

```
temporal_langchain_research/
├── activities/
│   ├── __init__.py
│   ├── llm_activity.py      # LiteLLM wrapper with error handling
│   ├── search_activity.py   # DuckDuckGo search activity
│   └── models.py            # Request/response dataclasses
├── workflows/
│   ├── __init__.py
│   ├── research_workflow.py # Main 4-phase workflow with signals/queries
│   └── signals.py           # Signal and query models for human-in-the-loop
├── agents/
│   ├── __init__.py
│   ├── planner.py           # Research planning agent
│   ├── query_generator.py   # Query generation agent
│   ├── searcher.py          # Search coordination agent
│   └── synthesizer.py       # Report synthesis agent
├── worker.py                # Temporal worker
├── starter.py               # Workflow starter CLI
├── interact.py              # CLI for signals and queries
├── .env.example             # Environment variables template
├── .env                     # Your API keys (create from .env.example)
├── pyproject.toml
└── README.md
```

## Research Workflow Phases

### Phase 1: Planning
The planner agent decomposes the research question into:
- Sub-topics to explore
- Research areas/domains
- Key concepts to search for
- Suggested research depth

### Phase 2: Query Generation
The query generator creates targeted search queries based on the plan, optimizing for:
- Specificity and relevance
- Coverage of different perspectives
- Recent developments

### Phase 3: Parallel Search
The searcher agent coordinates parallel web searches:
- Executes all queries concurrently
- Handles failures gracefully
- Aggregates and deduplicates results

### Phase 4: Synthesis
The synthesizer agent generates a comprehensive report:
- Executive summary
- Structured sections
- Key findings
- Source citations
- Limitations and suggestions

## Error Handling

The application handles errors at multiple levels:

| Error Type | Handling |
|------------|----------|
| Auth errors | Non-retryable, fail immediately |
| Rate limits | Retryable, Temporal handles backoff |
| Network errors | Retryable with exponential backoff |
| Partial search failures | Continue with available results |
| Complete search failure | Abort with informative error |

## Configuration

### Retry Policies

```python
# LLM activities
llm_retry_policy = RetryPolicy(
    initial_interval=timedelta(seconds=1),
    backoff_coefficient=2.0,
    maximum_interval=timedelta(seconds=30),
    maximum_attempts=5,
)

# Search activities
search_retry_policy = RetryPolicy(
    initial_interval=timedelta(seconds=2),
    backoff_coefficient=2.0,
    maximum_interval=timedelta(seconds=60),
    maximum_attempts=3,
)
```

### Timeouts

- LLM activities: 120-300 seconds
- Search activities: 60 seconds
- Human review: 3600 seconds (configurable)

## Using Different LLM Providers

LiteLLM supports many providers. Update the model name:

```bash
# OpenAI
uv run python starter.py --model gpt-5-mini "Your question"

# Anthropic
uv run python starter.py --model claude-3-sonnet-20240229 "Your question"

# Google (Gemini)
uv run python starter.py --model gemini/gemini-3-flash "Your question"

# Azure OpenAI
uv run python starter.py --model azure/gpt-4 "Your question"
```

Make sure you have the corresponding API key set in your `.env` file.

## Temporal vs LangSmith/MLflow

These tools are **complementary**, not competing:

| Aspect | Temporal | LangSmith / MLflow |
|--------|----------|-------------------|
| **Primary Purpose** | Workflow orchestration & durability | Observability & tracing |
| **Core Problem** | "What if my agent crashes?" | "What did my agent do?" |
| **Focus** | Execution reliability | Debugging & evaluation |

### When to Use What

| Scenario | Tool |
|----------|------|
| Agent crashes and loses progress | **Temporal** |
| Debug why agent gave wrong answer | **LangSmith** |
| Track token costs across calls | **LangSmith/MLflow** |
| Retry failed LLM calls automatically | **Temporal** |
| Evaluate agent quality over time | **LangSmith/MLflow** |
| Long-running research (hours/days) | **Temporal** |

### Recommended Production Stack

```
┌─────────────────────────────────────────────────────────────┐
│                    Production AI Agent                       │
├─────────────────────────────────────────────────────────────┤
│  ┌─────────────────────────────────────────────────────┐    │
│  │            Temporal (Orchestration Layer)            │    │
│  │  • Durable execution    • Retries & timeouts        │    │
│  │  • State persistence    • Human-in-the-loop         │    │
│  └─────────────────────────────────────────────────────┘    │
│                           │                                  │
│  ┌─────────────────────────────────────────────────────┐    │
│  │         LangSmith/MLflow (Observability Layer)       │    │
│  │  • LLM call tracing     • Token usage               │    │
│  │  • Prompt debugging     • Evaluations               │    │
│  └─────────────────────────────────────────────────────┘    │
└─────────────────────────────────────────────────────────────┘
```

## Additional Features (Can Be Enabled)

The following Temporal features can be added to enhance the application:

### Available Now
- [x] **Human-in-the-Loop** - Signals for user approval/feedback
- [x] **Workflow Queries** - Query status and partial results
- [x] **Graceful Degradation** - Continue with partial search results

### Can Be Added
- [ ] **Child Workflows** - Split phases into independent workflows
- [ ] **Activity Heartbeats** - Progress reporting for long synthesis
- [ ] **Continue-As-New** - For iterative/continuous research
- [ ] **Schedules** - Automated recurring research
- [ ] **Search Attributes** - Custom searchable metadata
- [ ] **Saga Pattern** - Compensations on failure
- [ ] **Cancellation Handling** - Save partial work on cancel
- [ ] **Update Handlers** - Synchronous mid-workflow modifications

## Monitoring

View workflow status in the Temporal UI:

```
http://localhost:8233
```

Or via CLI:

```bash
temporal workflow list
temporal workflow show -w <workflow-id>
```

## References

- [Temporal AI Cookbook](https://docs.temporal.io/ai-cookbook)
- [OpenAI Agents SDK + Temporal Integration](https://temporal.io/blog/announcing-openai-agents-sdk-integration)
- [Human-in-the-Loop Tutorial](https://learn.temporal.io/tutorials/ai/building-durable-ai-applications/human-in-the-loop/)
- [Temporal for AI Solutions](https://temporal.io/solutions/ai)
- [LiteLLM Documentation](https://docs.litellm.ai/)
