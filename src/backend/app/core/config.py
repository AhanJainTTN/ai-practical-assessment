from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

_BACKEND_ROOT = Path(__file__).resolve().parents[2]
_PROJECT_ROOT = _BACKEND_ROOT.parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        # Backend CWD is usually src/backend; also allow repo-root .env (README copy path).
        env_file=(
            str(_BACKEND_ROOT / ".env"),
            str(_PROJECT_ROOT / ".env"),
        ),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    database_url: str = "sqlite:///./tickets.db"
    cors_origins: str = "http://localhost:5173"

    gemini_api_key: str = ""
    gemini_model: str = "gemini-2.0-flash"
    embedding_model: str = "all-MiniLM-L6-v2"
    chroma_path: str = str(_PROJECT_ROOT / "data" / ".chroma")
    knowledge_base_path: str = str(
        _PROJECT_ROOT / "data" / "support_assistant_rag_knowledge_base"
    )
    mcp_server_command: str = "uv run python -m app.assistant.mcp.server"
    rag_top_k: int = 4
    rag_score_threshold: float = 1.15
    assistant_max_recent_messages: int = 12

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def chroma_path_resolved(self) -> Path:
        path = Path(self.chroma_path)
        if not path.is_absolute():
            path = _BACKEND_ROOT / path
        return path.resolve()

    @property
    def knowledge_base_path_resolved(self) -> Path:
        path = Path(self.knowledge_base_path)
        if not path.is_absolute():
            path = _BACKEND_ROOT / path
        return path.resolve()


settings = Settings()