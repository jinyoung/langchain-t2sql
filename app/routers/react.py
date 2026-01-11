"""ReAct agent router."""
import json
from typing import List, Optional

from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from app.core.agent import Text2SQLAgent
from app.core.context import ToolContext
from app.deps import get_tool_context


router = APIRouter(prefix="/react", tags=["react"])


class ReactRequest(BaseModel):
    """Request model for ReAct endpoint."""
    question: str
    max_iterations: Optional[int] = None
    max_sql_seconds: Optional[int] = 60


class ReactResponse(BaseModel):
    """Response model for ReAct endpoint."""
    output: str
    steps: List[dict] = []


@router.post("/run")
async def run_react(
    request: ReactRequest,
    context: ToolContext = Depends(get_tool_context),
) -> ReactResponse:
    """Run ReAct agent and return final result."""
    agent = Text2SQLAgent()
    
    if request.max_sql_seconds:
        context.max_sql_seconds = request.max_sql_seconds
    
    result = await agent.run(
        question=request.question,
        context=context,
        max_iterations=request.max_iterations,
    )
    
    # Convert intermediate steps to serializable format
    steps = []
    for action, observation in result.get("intermediate_steps", []):
        steps.append({
            "tool": action.tool,
            "input": str(action.tool_input),
            "output": observation[:500] if len(observation) > 500 else observation,
        })
    
    return ReactResponse(
        output=result["output"],
        steps=steps,
    )


@router.post("/stream")
async def stream_react(
    request: ReactRequest,
    context: ToolContext = Depends(get_tool_context),
) -> StreamingResponse:
    """Stream ReAct agent execution."""
    agent = Text2SQLAgent()
    
    if request.max_sql_seconds:
        context.max_sql_seconds = request.max_sql_seconds
    
    async def event_generator():
        try:
            async for event in agent.stream(
                question=request.question,
                context=context,
                max_iterations=request.max_iterations,
            ):
                yield json.dumps(event, ensure_ascii=False) + "\n"
        except Exception as e:
            yield json.dumps({"type": "error", "message": str(e)}) + "\n"
    
    return StreamingResponse(
        event_generator(),
        media_type="application/x-ndjson",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )



