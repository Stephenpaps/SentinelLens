"""Local-only Ollama HTTP client using the Python standard library.

Only localhost, 127.0.0.1, and ::1 Ollama endpoints are accepted. The client
sends a non-streaming generation request and returns the raw text response.
It has no authority to change model predictions or stored model outputs.
"""

from __future__ import annotations

import json
import math
import urllib.error
import urllib.request
from collections.abc import Callable, Mapping
from urllib.parse import urlsplit

DEFAULT_OLLAMA_BASE_URL = "http://127.0.0.1:11434"
DEFAULT_OLLAMA_MODEL = "qwen3:8b"
DEFAULT_OLLAMA_TIMEOUT_SECONDS = 600.0

Transport = Callable[[urllib.request.Request, float], bytes]
_LOCAL_HOSTNAMES = frozenset({"localhost", "127.0.0.1", "::1"})


class OllamaError(Exception):
    """Base error for local Ollama explanation failures."""


class OllamaUnavailableError(OllamaError):
    """Raised when the local Ollama service cannot be reached."""


class OllamaTimeoutError(OllamaError):
    """Raised when a local Ollama request times out."""


class OllamaResponseError(OllamaError):
    """Raised when Ollama returns an HTTP, JSON, or response-shape error."""


def _normalize_local_base_url(base_url: str) -> str:
    if not isinstance(base_url, str) or not base_url.strip():
        raise ValueError("base_url must be a non-empty string")
    text = base_url.strip()
    parsed = urlsplit(text)
    if parsed.scheme not in ("http", "https"):
        raise ValueError("base_url must use http or https")
    if parsed.username is not None or parsed.password is not None:
        raise ValueError("base_url must not include credentials")
    try:
        hostname = parsed.hostname
        parsed.port
    except ValueError as exc:
        raise ValueError(f"base_url is invalid: {exc}") from exc
    if hostname is None or hostname.lower() not in _LOCAL_HOSTNAMES:
        raise ValueError(
            "base_url must target local Ollama on localhost, 127.0.0.1, "
            "or ::1"
        )
    if parsed.path not in ("", "/") or parsed.query or parsed.fragment:
        raise ValueError(
            "base_url must not include a path, query string, or fragment"
        )
    return f"{parsed.scheme}://{parsed.netloc}"


def _normalize_timeout(timeout_seconds: float) -> float:
    if isinstance(timeout_seconds, bool) or not isinstance(
        timeout_seconds, (int, float)
    ):
        raise ValueError(
            "timeout_seconds must be a positive finite number"
        )
    try:
        timeout = float(timeout_seconds)
    except OverflowError:
        raise ValueError(
            "timeout_seconds must be a positive finite number"
        ) from None
    if not math.isfinite(timeout) or timeout <= 0.0:
        raise ValueError(
            "timeout_seconds must be a positive finite number"
        )
    return timeout


def _default_transport(
    request: urllib.request.Request, timeout: float
) -> bytes:
    """Read a bytes response body from a prepared local HTTP request."""
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return response.read()


def _http_error_detail(error: urllib.error.HTTPError) -> str:
    """Extract a short, readable detail message from an HTTP error."""
    try:
        raw = error.read()
    except (OSError, ValueError):
        raw = b""
    text = ""
    if isinstance(raw, (bytes, bytearray)):
        text = bytes(raw).decode("utf-8", errors="replace").strip()
    if text:
        try:
            decoded = json.loads(text)
        except json.JSONDecodeError:
            decoded = None
        if isinstance(decoded, dict):
            detail = decoded.get("error")
            if isinstance(detail, str) and detail.strip():
                return detail.strip()[:300]
        return text[:300]
    reason = getattr(error, "reason", None) or getattr(error, "msg", None)
    return str(reason or "request failed")[:300]


class OllamaClient:
    """Call a local Ollama `/api/generate` endpoint with bounded settings."""

    def __init__(
        self,
        *,
        model: str = DEFAULT_OLLAMA_MODEL,
        base_url: str = DEFAULT_OLLAMA_BASE_URL,
        timeout_seconds: float = DEFAULT_OLLAMA_TIMEOUT_SECONDS,
        think: bool = False,
        transport: Transport | None = None,
    ) -> None:
        if not isinstance(model, str) or not model.strip():
            raise ValueError("model must be a non-empty string")
        if not isinstance(think, bool):
            raise TypeError("think must be a bool")
        if transport is not None and not callable(transport):
            raise TypeError("transport must be callable or None")
        self.model = model.strip()
        self.base_url = _normalize_local_base_url(base_url)
        self.timeout_seconds = _normalize_timeout(timeout_seconds)
        self.think = think
        self._transport = (
            transport if transport is not None else _default_transport
        )

    @property
    def generate_url(self) -> str:
        """Return the local Ollama generation endpoint."""
        return f"{self.base_url}/api/generate"

    def generate(
        self,
        prompt: str,
        *,
        system_prompt: str | None = None,
        response_format: Mapping[str, object] | None = None,
    ) -> str:
        """Send a non-streaming local generation request and return text.

        Raises:
            OllamaTimeoutError: If the request exceeds ``timeout_seconds``.
            OllamaUnavailableError: If the local service cannot be reached.
            OllamaResponseError: For HTTP errors or malformed response data.
        """
        if not isinstance(prompt, str) or not prompt.strip():
            raise ValueError("prompt must be a non-empty string")
        payload: dict[str, object] = {
            "model": self.model,
            "prompt": prompt,
            "stream": False,
            "think": self.think,
            "options": {"temperature": 0},
        }
        if system_prompt is not None:
            if not isinstance(system_prompt, str) or not system_prompt.strip():
                raise ValueError(
                    "system_prompt must be a non-empty string or None"
                )
            payload["system"] = system_prompt
        if response_format is not None:
            if not isinstance(response_format, Mapping):
                raise TypeError(
                    "response_format must be a mapping or None"
                )
            payload["format"] = dict(response_format)

        data = json.dumps(payload, allow_nan=False).encode("utf-8")
        request = urllib.request.Request(
            self.generate_url,
            data=data,
            headers={
                "Content-Type": "application/json",
                "Accept": "application/json",
            },
            method="POST",
        )

        try:
            body = self._transport(request, self.timeout_seconds)
        except urllib.error.HTTPError as exc:
            detail = _http_error_detail(exc)
            raise OllamaResponseError(
                f"Local Ollama at {self.base_url} returned HTTP "
                f"{exc.code}: {detail}"
            ) from exc
        except urllib.error.URLError as exc:
            if isinstance(exc.reason, TimeoutError):
                raise OllamaTimeoutError(
                    f"Local Ollama request timed out after "
                    f"{self.timeout_seconds:g} seconds at {self.base_url}."
                ) from exc
            raise OllamaUnavailableError(
                f"Could not reach local Ollama at {self.base_url}: "
                f"{exc.reason}. Ensure Ollama is running and the model "
                "is available locally."
            ) from exc
        except TimeoutError as exc:
            raise OllamaTimeoutError(
                f"Local Ollama request timed out after "
                f"{self.timeout_seconds:g} seconds at {self.base_url}."
            ) from exc
        except OSError as exc:
            raise OllamaUnavailableError(
                f"Could not reach local Ollama at {self.base_url}: "
                f"{exc}. Ensure Ollama is running and the model is "
                "available locally."
            ) from exc

        if not isinstance(body, (bytes, bytearray, memoryview)):
            raise OllamaResponseError(
                "Ollama returned a response body that is not bytes"
            )
        try:
            text = bytes(body).decode("utf-8")
            decoded = json.loads(text)
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise OllamaResponseError(
                "Ollama returned an invalid JSON response"
            ) from exc
        if not isinstance(decoded, dict):
            raise OllamaResponseError(
                "Ollama response JSON must be an object"
            )
        content = decoded.get("response")
        if not isinstance(content, str) or not content.strip():
            error_value = decoded.get("error")
            if isinstance(error_value, str) and error_value.strip():
                raise OllamaResponseError(
                    f"Ollama returned an error: {error_value.strip()}"
                )
            raise OllamaResponseError(
                "Ollama response JSON is missing a non-empty 'response' field"
            )
        return content


__all__ = [
    "DEFAULT_OLLAMA_BASE_URL",
    "DEFAULT_OLLAMA_MODEL",
    "DEFAULT_OLLAMA_TIMEOUT_SECONDS",
    "OllamaClient",
    "OllamaError",
    "OllamaResponseError",
    "OllamaTimeoutError",
    "OllamaUnavailableError",
    "Transport",
]
