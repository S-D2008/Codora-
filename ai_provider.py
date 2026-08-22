# ai_provider.py
# The network-backed half of Codora's AI stdlib (see ai_models.py for
# the offline half — a local Naive Bayes classifier + Markov
# generator that need no network at all).
#
# This module DOES need internet: it makes real HTTP calls to a
# hosted LLM API. Uses only Python's standard library (urllib) so it
# doesn't add a dependency beyond what Codora already requires.
#
# Security posture, matching sandbox.py's pattern for file I/O:
# network access is a capability, not ambient. A running Codora script
# gets NullAIProvider by default (ai_ask() raises a clear error) unless
# the host embedding Codora explicitly passes a real provider — an API
# key can never live inside .cd source code, only in the host's own
# environment/config.

import json
import urllib.request
import urllib.error


class AIProviderError(Exception):
    pass


class AIProvider:
    """Base interface: anything with a .generate(prompt, **kwargs) -> str method."""
    def generate(self, prompt, **kwargs):
        raise NotImplementedError


class NullAIProvider(AIProvider):
    """Default when no host-supplied provider is configured — matches
    Capabilities.none()'s pattern of failing clearly and safely rather
    than silently doing nothing or reaching for ambient network access."""
    def generate(self, prompt, **kwargs):
        raise AIProviderError(
            "ai_ask() was called but no network AI provider is configured. "
            "A host embedding Codora must pass ai_provider=... to Interpreter()/VM() "
            "(see src/ai_provider.py), or run this script via "
            "`run.py --ai-provider <openai|anthropic|ollama> --ai-model <name>` "
            "with the matching API key in your environment."
        )


def _http_post_json(url, payload, headers, timeout):
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        detail = e.read().decode("utf-8", errors="replace")
        raise AIProviderError(f"AI provider HTTP error {e.code} from {url}: {detail}") from e
    except urllib.error.URLError as e:
        raise AIProviderError(f"AI provider network error reaching {url}: {e.reason}") from e


class OpenAIChatCompatibleProvider(AIProvider):
    """
    Works with any server implementing the OpenAI chat-completions
    schema — OpenAI itself, Ollama's `/v1` endpoint, LM Studio, Groq,
    Together, OpenRouter, vLLM's OpenAI-compat server, etc. Only
    base_url (and whether api_key is required) changes between them.
    """
    def __init__(self, base_url, api_key, model, timeout=30):
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.model = model
        self.timeout = timeout

    def generate(self, prompt, **kwargs):
        url = f"{self.base_url}/chat/completions"
        payload = {
            "model": self.model,
            "messages": [{"role": "user", "content": prompt}],
            "max_tokens": kwargs.get("max_tokens", 1024),
        }
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        result = _http_post_json(url, payload, headers, self.timeout)
        try:
            return result["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as e:
            raise AIProviderError(f"Unexpected response shape from {url}: {result}") from e


class AnthropicMessagesProvider(AIProvider):
    """Anthropic's native Messages API (api.anthropic.com/v1/messages)."""
    def __init__(self, api_key, model="claude-sonnet-4-6", base_url="https://api.anthropic.com/v1", timeout=30):
        self.api_key = api_key
        self.model = model
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout

    def generate(self, prompt, **kwargs):
        url = f"{self.base_url}/messages"
        payload = {
            "model": self.model,
            "max_tokens": kwargs.get("max_tokens", 1024),
            "messages": [{"role": "user", "content": prompt}],
        }
        headers = {
            "Content-Type": "application/json",
            "x-api-key": self.api_key or "",
            "anthropic-version": "2023-06-01",
        }
        result = _http_post_json(url, payload, headers, self.timeout)
        try:
            return "".join(block.get("text", "") for block in result["content"] if block.get("type") == "text")
        except (KeyError, TypeError) as e:
            raise AIProviderError(f"Unexpected response shape from {url}: {result}") from e


PROVIDER_ENV_VARS = {
    "openai": "OPENAI_API_KEY",
    "anthropic": "ANTHROPIC_API_KEY",
    "ollama": "OLLAMA_API_KEY",   # usually unnecessary for a local Ollama server
}


def provider_from_cli(name, model, api_key):
    """Used by run.py's --ai-provider/--ai-model flags."""
    if name == "openai":
        return OpenAIChatCompatibleProvider(
            base_url="https://api.openai.com/v1", api_key=api_key, model=model or "gpt-4o-mini")
    if name == "anthropic":
        return AnthropicMessagesProvider(api_key=api_key, model=model or "claude-sonnet-4-6")
    if name == "ollama":
        return OpenAIChatCompatibleProvider(
            base_url="http://localhost:11434/v1", api_key=api_key or "ollama", model=model or "llama3")
    raise ValueError(f"Unknown --ai-provider '{name}' (expected one of: openai, anthropic, ollama)")
