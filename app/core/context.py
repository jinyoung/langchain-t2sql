"""Tool execution context."""
from dataclasses import dataclass
from typing import Optional

import asyncpg
from neo4j import AsyncSession
from openai import AsyncOpenAI


@dataclass
class ToolContext:
    """Shared context for tool execution."""
    
    neo4j_driver: any  # Neo4j driver for creating sessions
    db_pool: asyncpg.Pool  # Connection pool for acquiring connections
    openai_client: AsyncOpenAI
    
    # Limits
    table_top_k: int = 10
    value_limit: int = 10
    preview_row_limit: int = 20
    max_sql_seconds: int = 60

