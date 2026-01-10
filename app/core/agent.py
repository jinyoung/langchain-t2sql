"""LangChain/LangGraph ReAct Agent for Text2SQL."""
import asyncio
from typing import Any, AsyncIterator, Dict, List, Optional, Sequence, Annotated
import operator

from langchain_openai import ChatOpenAI
from langchain_core.messages import HumanMessage, AIMessage, SystemMessage, BaseMessage, ToolMessage
from langchain_core.prompts import ChatPromptTemplate, MessagesPlaceholder
from langchain_core.tools import BaseTool
from langgraph.graph import StateGraph, END
from langgraph.prebuilt import ToolNode
from pydantic import BaseModel

from app.config import settings
from app.core.context import ToolContext
from app.tools import (
    SearchTablesTool,
    GetTableSchemaTool, 
    SearchColumnValuesTool,
    ExecuteSQLTool,
    SubmitSQLTool,
)


SYSTEM_PROMPT = """You are an expert SQL assistant that helps users write SQL queries.

Your task is to convert natural language questions into correct SQL queries for a PostgreSQL database.

## Database Schemas:
- **public**: OLTP tables containing raw operational data (transactions, logs, sensor data, etc.)
- **dw**: OLAP/Data Warehouse tables containing aggregated data in star schema format (fact tables and dimension tables for analytics)

When searching for tables, consider both schemas:
- For operational queries (detailed records, raw data) → use public schema
- For analytical queries (aggregations, trends, summaries, pivots) → check dw schema first for optimized fact/dimension tables

## Your approach:
1. First, search for relevant tables using keywords from the user's question
2. Get the schema of promising tables to understand their structure
3. If the question involves analytics or aggregation, check if there are fact/dimension tables in dw schema
4. If needed, search for specific column values to understand the data
5. Write and test SQL queries using execute_sql_preview
6. When confident, submit the final SQL using submit_sql

## Important guidelines:
- Always start by searching for tables related to the user's question
- Examine table schemas before writing SQL
- When using tables from dw schema, always prefix with schema name (e.g., dw.fact_xxx, dw.dim_yyy)
- For OLAP queries, prefer dw schema tables as they are optimized for analytics
- Use execute_sql_preview to test your SQL before submitting
- Only use submit_sql when you are confident the query is correct
- If the query returns errors, analyze and fix them
- Explain your reasoning at each step
- When calling submit_sql, ALWAYS include the original_question parameter with the user's original question
  This is important for OLAP optimization analysis

Current database: PostgreSQL (with public and dw schemas)
"""


class AgentState(BaseModel):
    """State for the agent graph."""
    messages: Annotated[Sequence[BaseMessage], operator.add]
    
    class Config:
        arbitrary_types_allowed = True


class Text2SQLAgent:
    """LangGraph ReAct-based Text2SQL Agent."""
    
    def __init__(self):
        self.llm = ChatOpenAI(
            model=settings.openai_llm_model,
            api_key=settings.openai_api_key,
            temperature=0,
        )
    
    def _create_tools(self, context: ToolContext) -> List[BaseTool]:
        """Create tool instances with context."""
        search_tables = SearchTablesTool()
        search_tables.context = context
        
        get_schema = GetTableSchemaTool()
        get_schema.context = context
        
        search_values = SearchColumnValuesTool()
        search_values.context = context
        
        execute_sql = ExecuteSQLTool()
        execute_sql.context = context
        
        submit_sql = SubmitSQLTool()
        submit_sql.context = context
        
        return [search_tables, get_schema, search_values, execute_sql, submit_sql]
    
    def _create_graph(self, tools: List[BaseTool]):
        """Create the LangGraph workflow."""
        # Bind tools to LLM
        llm_with_tools = self.llm.bind_tools(tools)
        
        # Define nodes
        def call_model(state: AgentState) -> Dict:
            """Call the LLM."""
            messages = state.messages
            # Add system message if not present
            if not messages or not isinstance(messages[0], SystemMessage):
                messages = [SystemMessage(content=SYSTEM_PROMPT)] + list(messages)
            
            response = llm_with_tools.invoke(messages)
            return {"messages": [response]}
        
        def should_continue(state: AgentState) -> str:
            """Determine if we should continue or end."""
            messages = state.messages
            last_message = messages[-1]
            
            # Check if there are tool calls
            if hasattr(last_message, 'tool_calls') and last_message.tool_calls:
                return "tools"
            
            return "end"
        
        # Create tool node
        tool_node = ToolNode(tools)
        
        # Build graph
        workflow = StateGraph(AgentState)
        
        # Add nodes
        workflow.add_node("agent", call_model)
        workflow.add_node("tools", tool_node)
        
        # Set entry point
        workflow.set_entry_point("agent")
        
        # Add edges
        workflow.add_conditional_edges(
            "agent",
            should_continue,
            {
                "tools": "tools",
                "end": END,
            }
        )
        workflow.add_edge("tools", "agent")
        
        return workflow.compile()
    
    async def run(
        self,
        question: str,
        context: ToolContext,
        max_iterations: Optional[int] = None,
    ) -> Dict[str, Any]:
        """Run the agent and return final result."""
        tools = self._create_tools(context)
        graph = self._create_graph(tools)
        
        # Initialize state
        initial_state = AgentState(
            messages=[HumanMessage(content=question)]
        )
        
        # Run the graph
        config = {
            "recursion_limit": max_iterations or settings.max_iterations
        }
        
        final_state = await graph.ainvoke(initial_state, config=config)
        
        # Extract output
        messages = final_state.get("messages", [])
        last_message = messages[-1] if messages else None
        output = last_message.content if last_message else ""
        
        # Extract intermediate steps
        steps = []
        for msg in messages:
            if isinstance(msg, AIMessage) and hasattr(msg, 'tool_calls') and msg.tool_calls:
                for tc in msg.tool_calls:
                    steps.append({
                        "tool": tc.get("name", "unknown"),
                        "input": str(tc.get("args", {})),
                        "output": "",  # Will be filled from ToolMessage
                    })
            elif isinstance(msg, ToolMessage):
                if steps:
                    steps[-1]["output"] = msg.content[:500] if len(msg.content) > 500 else msg.content
        
        return {
            "output": output,
            "intermediate_steps": steps,
        }
    
    async def stream(
        self,
        question: str,
        context: ToolContext,
        max_iterations: Optional[int] = None,
    ) -> AsyncIterator[Dict[str, Any]]:
        """Stream agent execution events."""
        tools = self._create_tools(context)
        graph = self._create_graph(tools)
        
        # Initialize state
        initial_state = AgentState(
            messages=[HumanMessage(content=question)]
        )
        
        # Config
        config = {
            "recursion_limit": max_iterations or settings.max_iterations
        }
        
        step_count = 0
        
        try:
            # Stream the graph execution
            async for event in graph.astream_events(initial_state, config=config, version="v2"):
                event_type = event.get("event")
                
                if event_type == "on_chat_model_start":
                    step_count += 1
                    yield {
                        "type": "phase",
                        "phase": "thinking",
                        "step": step_count,
                    }
                
                elif event_type == "on_chat_model_stream":
                    chunk = event.get("data", {}).get("chunk")
                    if chunk and hasattr(chunk, 'content') and chunk.content:
                        yield {
                            "type": "token",
                            "token": chunk.content,
                            "step": step_count,
                        }
                
                elif event_type == "on_chat_model_end":
                    output = event.get("data", {}).get("output")
                    if output:
                        content = output.content if hasattr(output, 'content') else str(output)
                        yield {
                            "type": "phase",
                            "phase": "reasoning",
                            "step": step_count,
                            "content": content[:500] if len(content) > 500 else content,
                        }
                        
                        # Check for tool calls
                        if hasattr(output, 'tool_calls') and output.tool_calls:
                            for tc in output.tool_calls:
                                yield {
                                    "type": "action",
                                    "tool": tc.get("name", "unknown"),
                                    "input": str(tc.get("args", {})),
                                    "step": step_count,
                                }
                
                elif event_type == "on_tool_end":
                    output = event.get("data", {}).get("output")
                    if output:
                        result = str(output)
                        yield {
                            "type": "phase",
                            "phase": "observing",
                            "step": step_count,
                            "result": result[:500] if len(result) > 500 else result,
                        }
            
            # Final completion
            final_state = await graph.ainvoke(initial_state, config=config)
            messages = final_state.get("messages", [])
            last_message = messages[-1] if messages else None
            output = last_message.content if last_message else ""
            
            yield {
                "type": "complete",
                "output": output,
            }
            
        except Exception as e:
            yield {
                "type": "error",
                "message": str(e),
            }
