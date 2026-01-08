"""Dependency injection for FastAPI."""
from typing import AsyncGenerator

import asyncpg
from neo4j import AsyncGraphDatabase
from openai import AsyncOpenAI

from app.config import settings
from app.core.context import ToolContext


# Global connection pool (initialized on startup)
_neo4j_driver = None
_db_pool = None
_openai_client = None


async def init_connections():
    """Initialize database connections."""
    global _neo4j_driver, _db_pool, _openai_client
    
    # Neo4j
    _neo4j_driver = AsyncGraphDatabase.driver(
        settings.neo4j_uri,
        auth=(settings.neo4j_user, settings.neo4j_password),
    )
    
    # PostgreSQL (Target DB)
    _db_pool = await asyncpg.create_pool(
        host=settings.target_db_host,
        port=settings.target_db_port,
        database=settings.target_db_name,
        user=settings.target_db_user,
        password=settings.target_db_password,
        min_size=2,
        max_size=10,
    )
    
    # OpenAI
    _openai_client = AsyncOpenAI(api_key=settings.openai_api_key)


async def close_connections():
    """Close database connections."""
    global _neo4j_driver, _db_pool
    
    if _neo4j_driver:
        await _neo4j_driver.close()
    
    if _db_pool:
        await _db_pool.close()


async def get_tool_context() -> AsyncGenerator[ToolContext, None]:
    """Get tool context with database connections."""
    global _neo4j_driver, _db_pool, _openai_client
    
    if not _neo4j_driver or not _db_pool:
        raise RuntimeError("Database connections not initialized")
    
    # Pass pool/driver instead of single connections
    # Each tool will acquire its own connection when needed
    yield ToolContext(
        neo4j_driver=_neo4j_driver,
        db_pool=_db_pool,
        openai_client=_openai_client,
        max_sql_seconds=settings.max_sql_seconds,
    )

