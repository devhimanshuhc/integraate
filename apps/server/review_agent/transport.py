"""The only module that talks to the Anthropic API, and the only one importing its SDK.

The API key comes from the environment or a gitignored .env file. It is never printed,
logged or written anywhere; error messages name the variable, never its value.
"""

from collections.abc import Mapping
from pathlib import Path
from typing import Any, Protocol

from consolidation.pack import REPO_ROOT

KEY_NAME = "ANTHROPIC_API_KEY"
DOTENV = REPO_ROOT / ".env"


class MissingApiKeyError(Exception):
    pass


class Transport(Protocol):
    def send(self, params: dict[str, Any]) -> dict[str, Any]: ...


def dotenv_value(path: Path, name: str) -> str | None:
    if not path.is_file():
        return None
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip().removeprefix("export ").strip()
        key, sep, value = line.partition("=")
        if sep and key.strip() == name:
            return value.strip().strip("'\"") or None
    return None


def load_api_key(environ: Mapping[str, str], dotenv: Path = DOTENV) -> str:
    key = environ.get(KEY_NAME) or dotenv_value(dotenv, KEY_NAME)
    if not key:
        raise MissingApiKeyError(
            f"{KEY_NAME} is not set. Export it, or add a line {KEY_NAME}=... to "
            f"{dotenv} (gitignored). pnpm review never prints it."
        )
    return key


class AnthropicTransport:
    def __init__(self, api_key: str) -> None:
        import anthropic

        self.client = anthropic.Anthropic(api_key=api_key)

    def send(self, params: dict[str, Any]) -> dict[str, Any]:
        message = self.client.messages.create(**params)
        dumped: dict[str, Any] = message.model_dump(mode="json", exclude_none=True)
        return dumped
