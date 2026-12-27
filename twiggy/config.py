"""Application settings driven by environment variables."""

from __future__ import annotations

import os
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv

ROOT_DIR = Path(__file__).resolve().parent.parent
load_dotenv(ROOT_DIR / ".env")


@dataclass(frozen=True)
class Settings:
    database_path: str
    dataset_dir: Path
    gemini_api_key: str | None
    gemini_model: str
    gemini_api_mode: str
    order_sim_step_seconds: float
    order_sim_auto_advance: bool
    confirmation_ttl_seconds: int
    high_value_approval_threshold: float
    token_ttl_seconds: int
    cors_origins: list[str]
    app_env: str
    public_base_url: str


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    default_db = str(ROOT_DIR / "data" / "twiggy_genie.db")
    cors_raw = os.getenv(
        "CORS_ORIGINS",
        "http://localhost:5173,http://127.0.0.1:5173,http://localhost:3000,http://127.0.0.1:3000",
    )
    origins = [o.strip() for o in cors_raw.split(",") if o.strip()]
    return Settings(
        database_path=os.getenv("DATABASE_PATH", default_db),
        dataset_dir=Path(os.getenv("DATASET_DIR", str(ROOT_DIR / "data" / "twiggy_genie_v1"))),
        gemini_api_key=os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY") or None,
        gemini_model=os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite"),
        gemini_api_mode=os.getenv("GEMINI_API_MODE", "interactions").strip().lower(),
        order_sim_step_seconds=float(os.getenv("ORDER_SIM_STEP_SECONDS", "15")),
        order_sim_auto_advance=os.getenv("ORDER_SIM_AUTO_ADVANCE", "true").lower() in {"1", "true", "yes"},
        confirmation_ttl_seconds=int(os.getenv("CONFIRMATION_TTL_SECONDS", "300")),
        high_value_approval_threshold=float(os.getenv("HIGH_VALUE_APPROVAL_THRESHOLD", "2000")),
        token_ttl_seconds=int(os.getenv("TOKEN_TTL_SECONDS", str(60 * 60 * 24 * 30))),
        cors_origins=origins,
        app_env=os.getenv("APP_ENV", "development"),
        public_base_url=os.getenv("PUBLIC_BASE_URL", "http://localhost:8000"),
    )


def clear_settings_cache() -> None:
    get_settings.cache_clear()
