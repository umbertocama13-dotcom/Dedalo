from functools import lru_cache
from pathlib import Path
from typing import Literal, Self

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import URL

# Resolve .env relative to this file, so settings load the same way whether the
# app is started from the project root, from backend/ or by pytest.
ENV_FILE = Path(__file__).resolve().parent.parent / ".env"


class Settings(BaseSettings):
    """Application settings loaded from environment variables and backend/.env.

    Real environment variables take precedence over values in the .env file.
    """

    model_config = SettingsConfigDict(env_file=ENV_FILE, env_file_encoding="utf-8", extra="ignore")

    # mysql = development and server installs; sqlite = single-PC desktop app (one local file).
    db_backend: Literal["mysql", "sqlite"] = "mysql"
    sqlite_path: str = "dedalo.db"
    db_host: str = "localhost"
    db_port: int = 3306
    db_user: str = ""
    db_password: str = ""
    db_name: str = "dedalo"
    db_test_name: str = "dedalo_test"

    jwt_secret_key: str
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 480

    # Defaults calibrated on tests/fixtures/operator_queries.json with scripts/evaluate_matching.py
    # (numbers and alternatives in workflow_sviluppo.md).
    # sentence-transformers = development (PyTorch); onnx = desktop app, same model exported to ONNX.
    embedding_backend: Literal["sentence-transformers", "onnx"] = "sentence-transformers"
    embedding_model: str = "nickprock/sentence-bert-base-italian-xxl-uncased"
    onnx_model_dir: str = str(ENV_FILE.parent / "models" / "sentence-bert-base-italian-xxl-uncased")
    embedding_query_prefix: str = ""
    embedding_document_prefix: str = ""
    semantic_use_fuzzy: bool = True
    semantic_recall_threshold: float = Field(default=0.50, ge=0.0, le=1.0)
    semantic_match_threshold: float = Field(default=0.65, ge=0.0, le=1.0)
    disambiguation_score_gap: float = Field(default=0.05, ge=0.0, le=1.0)
    probability_temperature: float = Field(default=0.03, gt=0.0)
    probability_unknown_score: float = Field(default=0.60, ge=0.0, le=1.0)
    max_candidates: int = Field(default=5, ge=1)
    max_llm_questions: int = Field(default=3, ge=0)

    ai_provider: Literal["none", "api", "local"] = "none"
    ai_timeout_seconds: float = Field(default=30.0, gt=0.0)
    ai_api_url: str = ""
    ai_api_key: str = ""
    ai_api_model: str = ""
    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = ""

    # CSV loaded by the first-start setup when the expert asks for sample data; empty = not available.
    sample_diagnostics_csv: str = ""
    # Sample registry and problems of the 3.0 knowledge base, loaded by the same setup option.
    sample_registry_csv: str = ""
    sample_problems_csv: str = ""

    # Developer-only correction of the plant and line set at installation (server only).
    # Empty = no change. When set and different from the database, the existing rows are
    # updated at startup, keeping their id (see installation_service.sync_from_settings).
    # Cosine similarity from which the CSV preview flags two symptoms as near duplicates.
    # A first value, to be calibrated on the customer's real texts.
    import_duplicate_threshold: float = Field(default=0.92, ge=0.0, le=1.0)

    # Failed logins of the same username from which a warning is shown (it never blocks).
    login_warn_threshold: int = Field(default=5, ge=1)

    # Privacy option of the consultation log: false = sessions are stored without the user.
    log_user_id: bool = True

    plant_code: str = ""
    plant_name: str = ""
    line_code: str = ""
    line_name: str = ""

    cors_origins: str = "http://localhost:5173"
    log_level: str = "INFO"

    app_host: str = "127.0.0.1"
    app_port: int = 8000
    app_reload: bool = False

    @model_validator(mode="after")
    def _mysql_needs_a_user(self) -> Self:
        """Requires the MySQL user only when MySQL is the selected backend."""
        if self.db_backend == "mysql" and not self.db_user:
            raise ValueError("DB_USER is required when DB_BACKEND=mysql")
        return self

    def database_url(self, database_name: str | None = None) -> URL:
        """Builds the SQLAlchemy connection URL.

        Args:
            database_name: MySQL database to connect to. Defaults to ``db_name``;
                the test suite passes ``db_test_name``. Ignored with SQLite, where
                the database is the file in ``sqlite_path``.

        Returns:
            A URL object, which escapes special characters in the password.
        """
        if self.db_backend == "sqlite":
            return URL.create(drivername="sqlite+pysqlite", database=self.sqlite_path)
        return URL.create(
            drivername="mysql+pymysql",
            username=self.db_user,
            password=self.db_password,
            host=self.db_host,
            port=self.db_port,
            database=database_name or self.db_name,
            query={"charset": "utf8mb4"},
        )

    @property
    def cors_origin_list(self) -> list[str]:
        """Returns the comma-separated CORS_ORIGINS value as a list."""
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    """Returns the settings instance, read from the environment only once.

    Returns:
        The cached application settings.
    """
    return Settings()
