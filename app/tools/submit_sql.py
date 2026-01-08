"""Submit final SQL tool with OLAP optimization detection."""
import time
from typing import Optional, Type
from pydantic import BaseModel, Field
from langchain_core.tools import BaseTool

from app.core.context import ToolContext
from app.core.query_analyzer import query_analyzer, QueryComplexityReport
from app.core.olap_client import olap_client


class SubmitSQLInput(BaseModel):
    """Input for submit_sql tool."""
    sql: str = Field(description="Final SQL query to submit")
    explanation: str = Field(description="Explanation of what the SQL does and how it answers the user's question")
    original_question: str = Field(default="", description="The original user question (optional, for OLAP optimization)")


class SubmitSQLTool(BaseTool):
    """Submit the final SQL query as the answer."""
    
    name: str = "submit_sql"
    description: str = """Submit the final SQL query as the answer to the user's question.
Use this tool ONLY when you are confident the SQL is correct and complete.
You must provide both the SQL and an explanation of how it answers the question.
After calling this tool, the agent will stop and return the result to the user."""
    
    args_schema: Type[BaseModel] = SubmitSQLInput
    context: Optional[ToolContext] = None
    return_direct: bool = True  # This tool's output is returned directly to user
    
    def _run(self, sql: str, explanation: str, original_question: str = "") -> str:
        """Sync version - not implemented."""
        raise NotImplementedError("Use async version")
    
    async def _arun(self, sql: str, explanation: str, original_question: str = "") -> str:
        """Submit the final SQL with complexity analysis and OLAP suggestions."""
        if not self.context:
            return "ERROR: Tool context not configured"
        
        # Basic validation
        sql_upper = sql.strip().upper()
        if not sql_upper.startswith("SELECT"):
            return f"ERROR: Only SELECT queries are allowed. Got: {sql[:50]}..."
        
        # Format the final answer
        result = [
            "=== FINAL SQL ===",
            sql.strip(),
            "",
            "=== EXPLANATION ===",
            explanation,
        ]
        
        # Execute and measure time
        execution_time_ms = None
        row_count = None
        
        try:
            if "LIMIT" not in sql_upper:
                preview_sql = f"{sql.rstrip().rstrip(';')} LIMIT 10"
            else:
                preview_sql = sql
            
            start_time = time.time()
            async with self.context.db_pool.acquire() as db_conn:
                rows = await db_conn.fetch(preview_sql)
            execution_time_ms = (time.time() - start_time) * 1000
            row_count = len(rows) if rows else 0
            
            if rows:
                columns = list(dict(rows[0]).keys())
                result.extend([
                    "",
                    "=== PREVIEW RESULTS ===",
                    f"Columns: {', '.join(columns)}",
                    f"Execution time: {execution_time_ms:.0f}ms",
                ])
                for idx, row in enumerate(rows[:5], 1):
                    row_dict = dict(row)
                    row_str = " | ".join(f"{k}: {v}" for k, v in row_dict.items())
                    result.append(f"  {idx}. {row_str[:150]}")
                if len(rows) > 5:
                    result.append(f"  ... and {len(rows) - 5} more rows")
            else:
                result.append("\n=== PREVIEW ===\nNo rows returned.")
                
        except Exception as e:
            result.extend([
                "",
                f"=== PREVIEW ERROR ===",
                f"Could not preview: {str(e)}"
            ])
        
        # Analyze query complexity
        complexity_report = query_analyzer.analyze(
            sql=sql,
            execution_time_ms=execution_time_ms,
            row_count=row_count,
        )
        
        # If complex query detected, suggest OLAP optimization
        if complexity_report.olap_optimization_suggested:
            result.extend([
                "",
                "=== QUERY COMPLEXITY ANALYSIS ===",
                f"Complexity Score: {complexity_report.complexity_score}",
            ])
            
            if complexity_report.complexity_reasons:
                result.append("Detected complexity factors:")
                for reason in complexity_report.complexity_reasons:
                    result.append(f"  • {reason}")
            
            # Get OLAP suggestion with link
            try:
                suggestion = await olap_client.suggest_optimization(
                    sql=sql,
                    question=original_question or explanation,
                    complexity_report=complexity_report.to_dict(),
                )
                
                olap_message = olap_client.get_olap_link_message(
                    suggestion=suggestion,
                    complexity_report=complexity_report.to_dict(),
                )
                result.append(olap_message)
                
            except Exception as e:
                # Even if OLAP service fails, provide the link
                from app.config import settings
                result.extend([
                    "",
                    "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━",
                    "📊 OLAP 최적화 제안",
                    "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━",
                    "",
                    "이 복잡한 쿼리는 Star Schema 기반 OLAP 큐브로",
                    "최적화하면 성능을 크게 향상시킬 수 있습니다.",
                    "",
                    f"🔗 OLAP 최적화 바로가기: {settings.olap_frontend_url}",
                    "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━",
                ])
        
        return "\n".join(result)

