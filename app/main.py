from fastapi import FastAPI
from app.agents.routers import api_router

app = FastAPI(
    title="AI",
    description="AI API documentation",
    version="1.0.0",
    docs_url="/docs",
    openapi_url="/openapi.json",
)

app.include_router(api_router, prefix="/")

@app.get("/")
def read_root():
    return {"message": "Hello, world!"}