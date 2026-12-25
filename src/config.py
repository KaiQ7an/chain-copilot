from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=ROOT_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Single LLM provider architecture: openai | offline
    llm_provider: str = "openai"
    openai_api_key: str = ""
    openai_base_url: str = "https://api.openai.com/v1"
    openai_model: str = "gpt-4o-mini"
    openai_embedding_model: str = "text-embedding-3-small"
    llm_timeout_seconds: float = 20.0

    # Fixed a priori RAG abstention gates (NEVER tuned on the 50-query eval set)
    # RRF is strictly for ranking; abstention uses raw cosine similarity / raw BM25 score.
    rag_vector_min_sim_online: float = 0.34
    rag_vector_min_sim_offline: float = 0.28
    rag_bm25_min_score: float = 4.5

    # Paths
    data_dir: str = "data"
    raw_dataco_csv: str = "data/raw/DataCoSupplyChainDataset.csv"
    processed_dir: str = "data/processed"
    artifacts_dir: str = "artifacts"
    chroma_dir: str = "artifacts/chroma_db"
    sqlite_db_path: str = "data/db/chain_copilot.db"

    @property
    def data_path(self) -> Path:
        return ROOT_DIR / self.data_dir

    @property
    def raw_dataco_path(self) -> Path:
        return ROOT_DIR / self.raw_dataco_csv

    @property
    def processed_path(self) -> Path:
        return ROOT_DIR / self.processed_dir

    @property
    def artifacts_path(self) -> Path:
        return ROOT_DIR / self.artifacts_dir

    @property
    def chroma_path(self) -> Path:
        return ROOT_DIR / self.chroma_dir

    @property
    def db_path(self) -> Path:
        return ROOT_DIR / self.sqlite_db_path

    @property
    def sops_path(self) -> Path:
        return self.data_path / "sops"


settings = Settings()
