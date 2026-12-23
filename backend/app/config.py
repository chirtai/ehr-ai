from pathlib import Path
from typing import Literal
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

    llm_model: str = "qwen2.5:7b-instruct"
    safety_model: str = "qwen2.5:7b-instruct"
    llm_base_url: str = "http://localhost:11434"
    llm_num_ctx: int = 8192
    llm_timeout: float = 120.0 
    llm_yes_level: str = "hard"     # what an LLM "yes" does: "hard" (lock) or "soft" (warn only)
    llm_uncertain_level: Literal["hard", "soft"] = "hard"   # same, for an "uncertain" with evidence
    llm_rule_downgrade: bool = True     # an LLM "no" turns a rule lock into a warning
    llm_semantic_dismiss: bool = True   # an LLM "no" removes an embedding warning
    llm_rule_timeout: float = 8.0       # seconds to wait for that answer before locking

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
    semantic_thresholds: dict[str, float] = {}    # per category, JSON in .env; rest use semantic_soft

    soap_llm_polish: bool = True   # let the local LLM rewrite section S (validated, background)

    queue_aging_per_10min: int = 0     # extra priority points per 10 minutes waited (0 = off)
    queue_aging_cap: int = 20          # maximum extra points from waiting

    search_embed_model: str = ""      # empty = reuse EMBED_MODEL
    search_query_prefix: str = ""     # some models (e5, bge) want different prefixes
    search_doc_prefix: str = ""
    qdrant_collection: str = "clinical_notes"
    vector_index_on_sign: bool = True
    search_min_score: float = 0.0     # 0 = off; calibrate before using
    search_llm_parse: bool = False    # let the local LLM fill gaps in query parsing

    backup_dir: str = "../backups"
    backup_key: str = ""
    backup_keep: int = 14
    backup_mode: str = "docker"          # docker | local
    research_salt: str = ""
    research_k: int = 5
    abandon_after_hours: int = 6

    
    @property
    def database_url(self) -> str:
        return (
            f"postgresql+psycopg2://{self.postgres_user}:{self.postgres_password}"
            f"@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"
        )


settings = Settings()