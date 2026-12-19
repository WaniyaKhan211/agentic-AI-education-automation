"""Centralized configuration and version metadata for MLOps reproducibility."""

import os
from dataclasses import dataclass
from dotenv import load_dotenv

load_dotenv(override=True)


@dataclass(frozen=True)
class AppConfig:
    """Application, LLM, agent, and database configuration."""

    # Version tracking (Assignment 2 - Task 5 & Task 6)
    app_version: str = "0.1.0"
    agent_config_version: str = "v1.0"
    python_version_required: str = ">=3.11"

    # LLM settings
    gemini_api_key: str = os.getenv("GEMINI_API_KEY", "")
    gemini_model: str = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")
    embedding_model: str = os.getenv("EMBEDDING_MODEL", "gemini-embedding-001")

    # Tool settings
    tavily_api_key: str = os.getenv("TAVILY_API_KEY", "")

    # Supabase settings
    supabase_url: str = os.getenv("SUPABASE_URL", "")
    supabase_key: str = os.getenv("SUPABASE_KEY", "")

    # Orchestration & error handling limits
    max_agent_steps: int = int(os.getenv("MAX_AGENT_STEPS", "12"))
    max_tool_retries: int = int(os.getenv("MAX_TOOL_RETRIES", "2"))

    # Runtime & logging
    app_env: str = os.getenv("APP_ENV", "development")
    log_level: str = os.getenv("LOG_LEVEL", "INFO")

    def validate_required_keys(self) -> list[str]:
        """Return a list of missing required environment variables."""
        missing = []
        if not self.gemini_api_key:
            missing.append("GEMINI_API_KEY")
        if not self.tavily_api_key:
            missing.append("TAVILY_API_KEY")
        if not self.supabase_url:
            missing.append("SUPABASE_URL")
        if not self.supabase_key:
            missing.append("SUPABASE_KEY")
        return missing


config = AppConfig()
