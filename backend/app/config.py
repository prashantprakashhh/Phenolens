from pathlib import Path
from pydantic import BaseModel
import os


class Settings(BaseModel):
    app_name: str = "PhenoLens"
    app_version: str = "1.0.0"
    data_dir: Path = Path(os.getenv("PHENOLENS_DATA_DIR", "./data/zarr_store")).resolve()
    db_path: Path = Path(os.getenv("PHENOLENS_DB_PATH", "./data/phenolens.db")).resolve()
    cors_origins: list[str] = os.getenv(
        "PHENOLENS_CORS_ORIGINS", "http://localhost:5173,http://localhost:3000,http://127.0.0.1:5173"
    ).split(",")
    default_image_size: int = 512
    llm_api_key: str | None = os.getenv("GEMINI_API_KEY") or os.getenv("OPENAI_API_KEY")
    enable_real_cellpose: bool = os.getenv("PHENOLENS_USE_CELLPOSE", "auto").lower() != "false"


settings = Settings()
