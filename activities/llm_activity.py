"""LiteLLM activity for Temporal workflows.

Wraps LiteLLM calls in Temporal activities with proper error handling:
- Authentication/validation errors are non-retryable (fail fast)
- Network/rate limit errors are retryable (Temporal handles retries)
"""

import litellm
from temporalio import activity
from temporalio.exceptions import ApplicationError

from .models import LiteLLMRequest, LiteLLMResponse

# Automatically drop unsupported parameters for different models
# (e.g., gpt-5 models don't support temperature)
litellm.drop_params = True

# Non-retryable error types (authentication, validation, etc.)
NON_RETRYABLE_ERRORS = (
    litellm.AuthenticationError,
    litellm.BadRequestError,
    litellm.NotFoundError,
    litellm.UnprocessableEntityError,
)

# Retryable error types (network, rate limits, server errors)
RETRYABLE_ERRORS = (
    litellm.RateLimitError,
    litellm.ServiceUnavailableError,
    litellm.APIConnectionError,
    litellm.Timeout,
    litellm.InternalServerError,
)


@activity.defn
async def llm_completion(request: LiteLLMRequest) -> LiteLLMResponse:
    """Execute an LLM completion via LiteLLM.

    This activity wraps LiteLLM calls with Temporal-compatible error handling:
    - Disables LiteLLM's built-in retries (num_retries=0)
    - Maps errors to retryable vs non-retryable for Temporal

    Args:
        request: LiteLLM request parameters

    Returns:
        LiteLLM response with content and metadata

    Raises:
        ApplicationError: For non-retryable errors (auth, validation)
        Exception: For retryable errors (Temporal will retry)
    """
    activity.logger.info(
        f"Executing LLM completion with model: {request.model}"
    )

    try:
        # Disable LiteLLM retries - let Temporal handle them
        kwargs = request.to_dict()
        kwargs["num_retries"] = 0

        response = await litellm.acompletion(**kwargs)

        # Extract response content
        choice = response.choices[0]
        content = choice.message.content or ""

        activity.logger.info(
            f"LLM completion successful, tokens: {response.usage.total_tokens}"
        )

        return LiteLLMResponse(
            content=content,
            model=response.model,
            usage={
                "prompt_tokens": response.usage.prompt_tokens,
                "completion_tokens": response.usage.completion_tokens,
                "total_tokens": response.usage.total_tokens,
            },
            finish_reason=choice.finish_reason or "stop",
        )

    except NON_RETRYABLE_ERRORS as exc:
        # Authentication, validation errors - fail fast, don't retry
        activity.logger.error(f"Non-retryable LLM error: {type(exc).__name__}: {exc}")
        raise ApplicationError(
            f"LLM error (non-retryable): {type(exc).__name__}: {exc}",
            non_retryable=True,
        ) from exc

    except RETRYABLE_ERRORS as exc:
        # Network, rate limit errors - let Temporal retry
        activity.logger.warning(f"Retryable LLM error: {type(exc).__name__}: {exc}")
        raise  # Temporal will retry based on retry policy

    except Exception as exc:
        # Unknown errors - treat as retryable to be safe
        activity.logger.error(f"Unexpected LLM error: {type(exc).__name__}: {exc}")
        raise


class LLMActivities:
    """Container for LLM activities with configuration."""

    def __init__(self, default_model: str = "gpt-5-mini"):
        self.default_model = default_model

    @activity.defn
    async def completion(self, request: LiteLLMRequest) -> LiteLLMResponse:
        """Execute LLM completion with instance configuration."""
        return await llm_completion(request)
