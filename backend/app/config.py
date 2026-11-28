import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv


PROJECT_ROOT = Path(__file__).resolve().parents[2]
DOTENV_PATH = PROJECT_ROOT / ".env"
# Pin dotenv discovery to this checkout so launching Uvicorn from another
# working directory cannot silently select a different .env file.
load_dotenv(dotenv_path=DOTENV_PATH, override=False)


@dataclass(frozen=True)
class Settings:
    data_dir: Path
    mock_mode: bool
    provider: str
    model: str
    ollama_base_url: str
    openai_base_url: str | None
    openai_api_key: str | None
    google_api_key: str | None
    llm_input_cost_usd_per_million: float | None
    llm_output_cost_usd_per_million: float | None
    tavily_api_key: str | None
    github_token: str | None
    slack_bot_token: str | None
    max_parallel_tasks: int
    default_task_timeout: int
    max_task_retries: int

    @property
    def database_path(self) -> Path:
        return self.data_dir / "workforce.sqlite3"

    @property
    def memory_dir(self) -> Path:
        return self.data_dir / "memories"

    @property
    def upload_dir(self) -> Path:
        return self.data_dir / "uploads"


def load_settings() -> Settings:
    input_rate = os.getenv("LLM_INPUT_COST_USD_PER_MILLION")
    output_rate = os.getenv("LLM_OUTPUT_COST_USD_PER_MILLION")
    return Settings(
        data_dir=Path(os.getenv("WORKFORCE_DATA_DIR", "data/workforce")).resolve(),
        mock_mode=os.getenv("WORKFORCE_MOCK_MODE", "false").strip().lower() in {"1", "true", "yes"},
        provider=os.getenv("WORKFORCE_LLM_PROVIDER", "ollama"),
        model=os.getenv("WORKFORCE_LLM_MODEL", "qwen3:8b"),
        ollama_base_url=os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434"),
        openai_base_url=os.getenv("OPENAI_BASE_URL") or None,
        openai_api_key=os.getenv("OPENAI_API_KEY") or None,
        google_api_key=os.getenv("GOOGLE_API_KEY") or None,
        llm_input_cost_usd_per_million=float(input_rate) if input_rate else None,
        llm_output_cost_usd_per_million=float(output_rate) if output_rate else None,
        tavily_api_key=os.getenv("TAVILY_API_KEY") or None,
        github_token=os.getenv("GITHUB_TOKEN") or None,
        slack_bot_token=os.getenv("SLACK_BOT_TOKEN") or None,
        max_parallel_tasks=max(1, int(os.getenv("WORKFORCE_MAX_PARALLEL_TASKS", "4"))),
        default_task_timeout=max(10, int(os.getenv("WORKFORCE_TASK_TIMEOUT_SECONDS", "180"))),
        max_task_retries=max(0, int(os.getenv("WORKFORCE_MAX_TASK_RETRIES", "1"))),
    )


settings = load_settings()
