"""Settings. Every value can come from the environment or from a `.env` file, as `FAULTNOTE_<NAME>`."""

from functools import cached_property
from pathlib import Path
from typing import Any, Literal

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="FAULTNOTE_", env_file=(BACKEND_DIR.parent / ".env", ".env"), extra="ignore"
    )

    database_url: SecretStr = SecretStr("postgresql://faultnote:faultnote@localhost:5432/faultnote")
    backend_dir: Path = BACKEND_DIR
    web_dir: Path = BACKEND_DIR.parent / "web" / "dist"

    # Any server that speaks the OpenAI chat format: Gemini, OpenAI, Groq, Ollama, llama.cpp.
    # Without a model, FaultNote answers with its written rules and says so.
    llm_base_url: str = ""
    llm_api_key: SecretStr = SecretStr("")
    llm_model: str = ""
    llm_fallback_model: str = ""
    llm_timeout_seconds: float = 60
    # Thinking counts as output for many models. With a small limit, they stop before they answer.
    llm_max_output_tokens: int = 4000
    llm_extra_body: dict[str, Any] = Field(default_factory=dict)
    # US dollars for one million tokens. Unknown prices stay empty instead of being guessed.
    llm_input_price: float | None = None
    llm_output_price: float | None = None

    rules_first: bool = True
    triage_method: Literal["workflow", "agent"] = "workflow"
    prompt_version: str = "v2"
    agent_max_steps: int = 6
    evidence_budget_chars: int = 9_000

    workers: int = 1
    max_upload_bytes: int = 5_000_000
    # The public demo hands its key to every visitor. Its project has a daily limit.
    demo: bool = False
    demo_key: str = "demo-key-anyone-may-use"

    @property
    def has_model(self) -> bool:
        return bool(self.llm_base_url and self.llm_model)

    @cached_property
    def prompts_dir(self) -> Path:
        return self.backend_dir / "prompts"

    @cached_property
    def models_dir(self) -> Path:
        return self.backend_dir / "models"

    @cached_property
    def knowledge_dir(self) -> Path:
        return self.backend_dir / "knowledge"

    @cached_property
    def migrations_dir(self) -> Path:
        return self.backend_dir / "migrations"
