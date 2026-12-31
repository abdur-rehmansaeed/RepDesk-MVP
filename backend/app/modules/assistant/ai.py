"""The AI provider. The rest of the code only uses the two interfaces below."""

import time
from dataclasses import dataclass, field
from functools import lru_cache
from typing import Protocol

import httpx2

from app.core.config import settings
from app.core.errors import AppError

MAX_WAIT = 40  # seconds for one answer
SIZE = 768  # must match chunks.embedding


def time_left(until: float) -> float:
    """Seconds left for a question. Raises when the person has waited long enough."""
    left = until - time.monotonic()
    if left <= 0:
        raise AppError(504, "The assistant took too long to answer. Please ask again.")
    return left


class AIUnavailable(AppError):
    def __init__(self):
        super().__init__(503, "The assistant is busy right now. Please try again in a minute.")


@dataclass
class Tool:
    name: str
    description: str
    schema: dict  # JSON schema of its arguments


@dataclass
class Call:
    id: str | None
    name: str
    args: dict


@dataclass
class Reply:
    text: str
    input_tokens: int
    output_tokens: int
    calls: list[Call] = field(default_factory=list)
    raw: dict = field(default_factory=dict)  # the provider's own form, needed to continue


class ChatModel(Protocol):
    def user(self, text: str) -> dict: ...
    def assistant(self, text: str) -> dict: ...
    def results(self, answers: list[tuple[Call, dict]]) -> dict: ...
    def reply(self, rules: str, turns: list[dict], tools: list[Tool], until: float) -> Reply: ...


class EmbeddingModel(Protocol):
    name: str

    def documents(self, title: str, texts: list[str]) -> list[list[float]]: ...
    def question(self, text: str, until: float) -> list[float]: ...


class Gemini:
    def __init__(self):
        self.name = settings.ai_embedding_model
        self.client = httpx2.Client(
            base_url="https://generativelanguage.googleapis.com/v1beta/models",
            headers={"x-goog-api-key": settings.ai_api_key.get_secret_value()},
            timeout=MAX_WAIT,
        )

    def post(self, path: str, body: dict, until: float | None = None) -> dict:
        """Busy and overloaded answers are common and short, so they are tried again. "until" is
        when the person asking has waited long enough, on the clock of time.monotonic()."""
        for wait in (1, 3, None):
            try:
                wait_for = min(MAX_WAIT, time_left(until)) if until else MAX_WAIT
                response = self.client.post(path, json=body, timeout=wait_for)
                if response.status_code == 200:
                    return response.json()
                if response.status_code != 429 and response.status_code < 500:
                    break
            except httpx2.HTTPError:
                pass
            if wait:
                time.sleep(wait)
        raise AIUnavailable

    # ---------- Chat ----------

    def user(self, text: str) -> dict:
        return {"role": "user", "parts": [{"text": text}]}

    def assistant(self, text: str) -> dict:
        return {"role": "model", "parts": [{"text": text}]}

    def results(self, answers: list[tuple[Call, dict]]) -> dict:
        parts = [
            {"functionResponse": {"id": call.id, "name": call.name, "response": answer}}
            for call, answer in answers
        ]
        return {"role": "user", "parts": parts}

    def reply(self, rules: str, turns: list[dict], tools: list[Tool], until: float) -> Reply:
        declared = [
            {"name": t.name, "description": t.description, "parametersJsonSchema": t.schema}
            for t in tools
        ]
        body = {
            "systemInstruction": {"parts": [{"text": rules}]},
            "contents": turns,
            "generationConfig": {
                "maxOutputTokens": 1500,
                "temperature": 0.2,
                "thinkingConfig": {"thinkingLevel": "low"},
            },
        }
        if declared:
            body["tools"] = [{"functionDeclarations": declared}]
        data = self.post(f"/{settings.ai_chat_model}:generateContent", body, until)
        content = (data.get("candidates") or [{}])[0].get("content") or {}
        parts = content.get("parts") or []
        usage = data.get("usageMetadata", {})
        spent = usage.get("promptTokenCount", 0)
        return Reply(
            text="".join(p.get("text", "") for p in parts if not p.get("thought")).strip(),
            calls=[
                Call(c.get("id"), c["name"], c.get("args") or {})
                for p in parts
                if (c := p.get("functionCall"))
            ],
            input_tokens=spent,
            output_tokens=usage.get("totalTokenCount", spent) - spent,
            raw=content,
        )

    # ---------- Embeddings ----------

    def embed(self, texts: list[str], until: float | None = None) -> list[list[float]]:
        model = f"models/{self.name}"
        found: list[list[float]] = []
        for start in range(0, len(texts), 50):
            requests = [
                {
                    "model": model,
                    "content": {"parts": [{"text": text}]},
                    "outputDimensionality": SIZE,
                }
                for text in texts[start : start + 50]
            ]
            data = self.post(f"/{self.name}:batchEmbedContents", {"requests": requests}, until)
            found += [item["values"] for item in data["embeddings"]]
        return found

    def documents(self, title: str, texts: list[str]) -> list[list[float]]:
        return self.embed([f"title: {title} | text: {text}" for text in texts])

    def question(self, text: str, until: float) -> list[float]:
        return self.embed([f"task: question answering | query: {text}"], until)[0]


@lru_cache
def provider() -> Gemini:
    ready = settings.ai_api_key.get_secret_value() and settings.ai_chat_model
    if settings.ai_provider != "gemini" or not ready or not settings.ai_embedding_model:
        raise AppError(503, "The assistant is not set up yet.")
    return Gemini()


def chat_model() -> ChatModel:
    return provider()


def embedding_model() -> EmbeddingModel:
    return provider()
