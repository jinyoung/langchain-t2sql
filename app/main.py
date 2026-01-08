"""Main FastAPI application."""
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app.deps import init_connections, close_connections
from app.routers import react


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan handler."""
    # Startup
    print(f"🚀 Starting LangChain Text2SQL Server on port {settings.port}")
    print(f"📊 OpenAI Model: {settings.openai_llm_model}")
    print(f"🔗 Neo4j: {settings.neo4j_uri}")
    print(f"🗄️ PostgreSQL: {settings.target_db_host}:{settings.target_db_port}/{settings.target_db_name}")
    
    await init_connections()
    print("✅ Database connections initialized")
    
    yield
    
    # Shutdown
    await close_connections()
    print("👋 Connections closed")


app = FastAPI(
    title="LangChain Text2SQL API",
    description="LangChain ReAct-based Text2SQL Agent",
    version="0.1.0",
    lifespan=lifespan,
)

# CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Routers
app.include_router(react.router, prefix="/api")


@app.get("/health")
async def health_check():
    """Health check endpoint."""
    return {
        "status": "ok",
        "service": "langchain-text2sql",
        "model": settings.openai_llm_model,
    }


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "app.main:app",
        host=settings.host,
        port=settings.port,
        reload=True,
    )

