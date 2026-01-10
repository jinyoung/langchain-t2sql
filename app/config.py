"""Application configuration."""
import os
from functools import lru_cache
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    """Application settings."""
    
    # OpenAI
    openai_api_key: str = ""
    openai_llm_model: str = "gpt-4.1-2025-04-14"
    openai_embedding_model: str = "text-embedding-3-small"
    
    # Neo4j
    neo4j_uri: str = "bolt://localhost:7687"
    neo4j_user: str = "neo4j"
    neo4j_password: str = "password123"
    
    # Target Database (same as neo4j-text2sql)
    target_db_host: str = "localhost"
    target_db_port: int = 5432
    target_db_name: str = ""
    target_db_user: str = ""
    target_db_password: str = ""
    target_db_schemas: str = "public,dw"  # Comma-separated list of schemas to access
    
    # Server
    host: str = "0.0.0.0"
    port: int = 8001  # Different port from neo4j-text2sql
    
    # Agent settings
    max_iterations: int = 30
    max_sql_seconds: int = 60
    
    # OLAP Service (data-platform-olap)
    olap_service_url: str = "http://localhost:8000"  # Backend API
    olap_frontend_url: str = "http://localhost:5173"  # Frontend URL
    
    # Query complexity thresholds
    complexity_score_threshold: int = 30
    slow_query_ms: int = 2000
    
    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"
        extra = "ignore"
        case_sensitive = False


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()

