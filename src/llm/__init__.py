"""Local Ollama explanation support for SentinelLens.

Machine learning detects anomalies; Ollama only explains the supplied telemetry
evidence and stored model outputs. Generated explanations are unverified and
never alter predictions.
"""

from src.llm.client import (
    DEFAULT_OLLAMA_BASE_URL,
    DEFAULT_OLLAMA_MODEL,
    DEFAULT_OLLAMA_TIMEOUT_SECONDS,
    OllamaClient,
    OllamaError,
    OllamaResponseError,
    OllamaTimeoutError,
    OllamaUnavailableError,
)
from src.llm.explanations import (
    DEFAULT_EXPLANATION_ANOMALY_LIMIT,
    MAX_EXPLANATION_ANOMALY_LIMIT,
    build_explanation_evidence,
    explain_stored_run,
    parse_explanation_response,
)
from src.llm.models import (
    AnomalyEvidence,
    ExplanationEvidence,
    GroundedExplanation,
    TelemetrySummary,
)
from src.llm.prompts import (
    EXPLANATION_RESPONSE_SCHEMA,
    EXPLANATION_SYSTEM_PROMPT,
    build_explanation_prompt,
)

__all__ = [
    "DEFAULT_EXPLANATION_ANOMALY_LIMIT",
    "DEFAULT_OLLAMA_BASE_URL",
    "DEFAULT_OLLAMA_MODEL",
    "DEFAULT_OLLAMA_TIMEOUT_SECONDS",
    "EXPLANATION_RESPONSE_SCHEMA",
    "EXPLANATION_SYSTEM_PROMPT",
    "MAX_EXPLANATION_ANOMALY_LIMIT",
    "AnomalyEvidence",
    "ExplanationEvidence",
    "GroundedExplanation",
    "OllamaClient",
    "OllamaError",
    "OllamaResponseError",
    "OllamaTimeoutError",
    "OllamaUnavailableError",
    "TelemetrySummary",
    "build_explanation_evidence",
    "build_explanation_prompt",
    "explain_stored_run",
    "parse_explanation_response",
]
