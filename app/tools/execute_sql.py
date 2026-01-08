"""Execute SQL preview tool."""
import asyncio
from typing import Optional, Type
from pydantic import BaseModel, Field
from langchain_core.tools import BaseTool

from app.core.context import ToolContext


class ExecuteSQLInput(BaseModel):
    """Input for execute_sql tool."""
    sql: str = Field(description="SQL query to execute for preview")


class ExecuteSQLTool(BaseTool):
    """Execute SQL query and return preview results."""
    
    name: str = "execute_sql_preview"
    description: str = """Execute a SQL query and return a preview of results.
Use this tool to test and validate your SQL query before final submission.
The query will be executed with a row limit for safety.
Returns the column names and first few rows of results, or error if query fails."""
    
    args_schema: Type[BaseModel] = ExecuteSQLInput
    context: Optional[ToolContext] = None
    
    def _run(self, sql: str) -> str:
        """Sync version - not implemented."""
        raise NotImplementedError("Use async version")
    
    async def _arun(self, sql: str) -> str:
        """Execute SQL and return preview."""
        if not self.context:
            return "<error>Tool context not configured</error>"
        
        try:
            # Basic SQL validation
            sql_upper = sql.strip().upper()
            if not sql_upper.startswith("SELECT"):
                return "<error>Only SELECT queries are allowed</error>"
            
            # Add LIMIT if not present
            if "LIMIT" not in sql_upper:
                sql = f"{sql.rstrip().rstrip(';')} LIMIT {self.context.preview_row_limit}"
            
            # Use pool to acquire connection
            async with self.context.db_pool.acquire() as db_conn:
                # Execute with timeout
                try:
                    rows = await asyncio.wait_for(
                        db_conn.fetch(sql),
                        timeout=float(self.context.max_sql_seconds)
                    )
                except asyncio.TimeoutError:
                    return f"<error>Query timeout after {self.context.max_sql_seconds} seconds</error>"
            
            # Format results
            if not rows:
                return "Query executed successfully. No rows returned."
            
            # Get column names from first row
            columns = list(dict(rows[0]).keys())
            
            result_parts = [
                f"Query executed successfully.",
                f"Columns: {', '.join(columns)}",
                f"Row count: {len(rows)}",
                "",
                "Results:"
            ]
            
            for idx, row in enumerate(rows[:self.context.preview_row_limit], 1):
                row_dict = dict(row)
                row_str = " | ".join(f"{k}: {v}" for k, v in row_dict.items())
                result_parts.append(f"  {idx}. {row_str[:150]}")
            
            if len(rows) > self.context.preview_row_limit:
                result_parts.append(f"  ... ({len(rows) - self.context.preview_row_limit} more rows)")
            
            return "\n".join(result_parts)
            
        except Exception as e:
            return f"<error>SQL execution failed: {str(e)}</error>"

