"""Search column values tool."""
from typing import List, Optional, Type
from pydantic import BaseModel, Field
from langchain_core.tools import BaseTool

from app.core.context import ToolContext


class SearchColumnValuesInput(BaseModel):
    """Input for search_column_values tool."""
    table: str = Field(description="Table name to search in")
    column: str = Field(description="Column name to search values in")
    keywords: List[str] = Field(description="Keywords to search for in the column values")
    schema_name: Optional[str] = Field(default=None, description="Schema name (optional)")


class SearchColumnValuesTool(BaseTool):
    """Search for specific values in a table column."""
    
    name: str = "search_column_values"
    description: str = """Search for specific values in a table column.
Use this tool when you need to find actual values stored in a column, 
especially when mapping user terms to database values.
For example, finding that '삼성전자' maps to 'SAMSUNG' in a company_name column."""
    
    args_schema: Type[BaseModel] = SearchColumnValuesInput
    context: Optional[ToolContext] = None
    
    def _run(self, table: str, column: str, keywords: List[str], schema_name: Optional[str] = None) -> str:
        """Sync version - not implemented."""
        raise NotImplementedError("Use async version")
    
    async def _arun(
        self, 
        table: str, 
        column: str, 
        keywords: List[str],
        schema_name: Optional[str] = None
    ) -> str:
        """Search for values in a column."""
        if not self.context:
            return "<error>Tool context not configured</error>"
        
        try:
            # Build qualified table name
            if schema_name:
                table_ref = f'"{schema_name}"."{table}"'
            else:
                table_ref = f'"{table}"'
            
            results = [f"Searching column '{column}' in table {table_ref}:\n"]
            
            # Use pool to acquire connection
            async with self.context.db_pool.acquire() as db_conn:
                # Get sample values first
                sample_query = f'SELECT DISTINCT "{column}" FROM {table_ref} WHERE "{column}" IS NOT NULL LIMIT 10'
                try:
                    sample_rows = await db_conn.fetch(sample_query)
                    if sample_rows:
                        results.append("Sample values:")
                        for row in sample_rows:
                            results.append(f"  - {row[column]}")
                        results.append("")
                except Exception as e:
                    results.append(f"Could not get sample values: {e}\n")
                
                # Search for each keyword
                for keyword in keywords:
                    search_query = f'''
                    SELECT * FROM {table_ref} 
                    WHERE "{column}"::text ILIKE $1 
                    LIMIT {self.context.value_limit}
                    '''
                    try:
                        rows = await db_conn.fetch(search_query, f"%{keyword}%")
                        results.append(f"[Keyword: {keyword}]")
                        if rows:
                            for row in rows:
                                row_str = ", ".join(f"{k}={v}" for k, v in dict(row).items())
                                results.append(f"  {row_str[:100]}")
                        else:
                            results.append("  No matching values found.")
                    except Exception as e:
                        results.append(f"  Error: {e}")
                    results.append("")
            
            return "\n".join(results)
            
        except Exception as e:
            return f"<error>Search failed: {str(e)}</error>"

