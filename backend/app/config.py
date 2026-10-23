import json
from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict

ENV_FILE = Path(__file__).resolve().parents[2] / ".env"

class Settings(BaseSettings):
    postgres_user: str
    postgres_password: str
    postgres_db: str
    postgres_host: str = "localhost"
    postgres_port: int = 5432

    redis_url: str
    qdrant_url: str

    anthropic_api_key: str = ""
    llm_model: str = "claude-sonnet-5-5"

    encryption_key: str
    hash_pepper: str

    jwt_secret: str
    jwt_expire_minutes: int = 30

    model_config = SettingsConfigDict(env_file=ENV_FILE, extra="ignore")

    emergency_number: str = "115"
    crisis_line_text: str = "a local crisis line or someone you trust"
    embed_model: str = "sentence-transformers/all-MiniLM-L6-v2"
    semantic_enabled: bool = True
    semantic_soft: float = 0.50


    @property
    def THRESHOLDS(self) -> dict[str, float]:
        try:
            return json.loads(self.semantic_thresholds)
        except Exception:
            return {}
        
    
    @property
    def database_url(self) -> str:
        return (
            f"postgresql+psycopg2://{self.postgres_user}:{self.postgres_password}"
            f"@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"
        )


settings = Settings()