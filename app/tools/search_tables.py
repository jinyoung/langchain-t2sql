"""Search tables tool using Neo4j graph and embeddings."""
from typing import Any, List, Optional, Type
from pydantic import BaseModel, Field
from langchain_core.tools import BaseTool

from app.core.context import ToolContext


class SearchTablesInput(BaseModel):
    """Input for search_tables tool."""
    keywords: List[str] = Field(
        description="List of keywords to search for related tables. Can include table names, column names, or business terms."
    )


class SearchTablesTool(BaseTool):
    """Search for database tables related to given keywords."""
    
    name: str = "search_tables"
    description: str = """Search for database tables related to given keywords.
Use this tool when you need to find tables that might contain data relevant to the user's query.
Input should be a list of keywords (table names, column names, or business terms).
Returns matching tables with their descriptions and relationships."""
    
    args_schema: Type[BaseModel] = SearchTablesInput
    context: Optional[ToolContext] = None
    
    def _run(self, keywords: List[str]) -> str:
        """Sync version - not implemented."""
        raise NotImplementedError("Use async version")
    
    async def _arun(self, keywords: List[str]) -> str:
        """Search for tables matching the keywords."""
        if not self.context:
            return "<error>Tool context not configured</error>"
        
        try:
            # Get embeddings for keywords
            embeddings_response = await self.context.openai_client.embeddings.create(
                model="text-embedding-3-small",
                input=keywords
            )
            
            results = []
            
            # Use neo4j driver to create session
            async with self.context.neo4j_driver.session() as neo4j_session:
                for idx, keyword in enumerate(keywords):
                    embedding = embeddings_response.data[idx].embedding
                    
                    # Search tables by vector similarity
                    query = """
                    CALL db.index.vector.queryNodes('table_vec_index', $k, $embedding)
                    YIELD node, score
                    WHERE score > 0.3
                    RETURN COALESCE(node.original_name, node.name) AS name, 
                           node.schema AS schema,
                           node.description AS description,
                           score
                    ORDER BY score DESC
                    """
                    
                    result = await neo4j_session.run(
                        query,
                        k=self.context.table_top_k,
                        embedding=embedding
                    )
                    records = await result.data()
                    
                    results.append(f"\n[Keyword: {keyword}]")
                    if records:
                        for record in records:
                            table_info = f"- {record.get('schema', '')}.{record['name']}"
                            if record.get('description'):
                                table_info += f": {record['description'][:100]}"
                            results.append(table_info)
                    else:
                        results.append("  No matching tables found.")
            
            return "\n".join(results)
            
        except Exception as e:
            return f"<error>Search failed: {str(e)}</error>"

