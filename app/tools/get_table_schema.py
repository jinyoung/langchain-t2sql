"""Get table schema tool."""
from typing import List, Optional, Type
from pydantic import BaseModel, Field
from langchain_core.tools import BaseTool

from app.core.context import ToolContext


class GetTableSchemaInput(BaseModel):
    """Input for get_table_schema tool."""
    table_names: List[str] = Field(
        description="List of table names to get schema for. Can include schema prefix like 'schema.table'."
    )


class GetTableSchemaTool(BaseTool):
    """Get detailed schema information for specified tables."""
    
    name: str = "get_table_schema"
    description: str = """Get detailed schema information for specified tables.
Use this tool when you need to know the columns, data types, and relationships of specific tables.
Input should be a list of table names (optionally with schema prefix like 'public.users').
Returns column names, data types, primary keys, and foreign key relationships."""
    
    args_schema: Type[BaseModel] = GetTableSchemaInput
    context: Optional[ToolContext] = None
    
    def _run(self, table_names: List[str]) -> str:
        """Sync version - not implemented."""
        raise NotImplementedError("Use async version")
    
    async def _arun(self, table_names: List[str]) -> str:
        """Get schema for specified tables."""
        if not self.context:
            return "<error>Tool context not configured</error>"
        
        try:
            normalized_names = [name.lower() for name in table_names]
            
            # Query Neo4j for table schema
            query = """
            MATCH (t:Table)
            WHERE toLower(t.name) IN $table_names
            OPTIONAL MATCH (t)-[:HAS_COLUMN]->(c:Column)
            WITH t, c
            ORDER BY c.name
            RETURN t.name AS table_name,
                   t.schema AS table_schema,
                   t.description AS table_description,
                   collect({
                       name: c.name,
                       dtype: c.dtype,
                       nullable: c.nullable,
                       description: c.description,
                       is_primary_key: c.is_primary_key
                   }) AS columns
            """
            
            output_parts = []
            
            # Use neo4j driver to create session
            async with self.context.neo4j_driver.session() as neo4j_session:
                result = await neo4j_session.run(
                    query,
                    table_names=normalized_names
                )
                records = await result.data()
            
            for record in records:
                table_name = record["table_name"]
                table_schema = record.get("table_schema", "")
                table_desc = record.get("table_description", "")
                columns = record["columns"]
                
                full_name = f"{table_schema}.{table_name}" if table_schema else table_name
                output_parts.append(f"\n=== Table: {full_name} ===")
                if table_desc:
                    output_parts.append(f"Description: {table_desc[:200]}")
                
                output_parts.append("\nColumns:")
                for col in columns:
                    if not col.get("name"):
                        continue
                    col_info = f"  - {col['name']}"
                    if col.get("dtype"):
                        col_info += f" ({col['dtype']})"
                    if col.get("is_primary_key"):
                        col_info += " [PK]"
                    if col.get("nullable") == False:
                        col_info += " NOT NULL"
                    if col.get("description"):
                        col_info += f" -- {col['description'][:50]}"
                    output_parts.append(col_info)
                
                # Get sample values from actual DB (use pool to acquire connection)
                try:
                    async with self.context.db_pool.acquire() as db_conn:
                        sample_query = f'SELECT * FROM "{table_schema}"."{table_name}" LIMIT 3' if table_schema else f'SELECT * FROM "{table_name}" LIMIT 3'
                        rows = await db_conn.fetch(sample_query)
                        if rows:
                            output_parts.append("\nSample data:")
                            for row in rows:
                                row_str = ", ".join(f"{k}={v}" for k, v in dict(row).items())
                                output_parts.append(f"  {row_str[:100]}")
                except Exception:
                    pass  # Sample data is optional
            
            if not output_parts:
                return f"No schema found for tables: {', '.join(table_names)}"
            
            return "\n".join(output_parts)
            
        except Exception as e:
            return f"<error>Failed to get schema: {str(e)}</error>"

