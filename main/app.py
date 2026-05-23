from fastapi import FastAPI

app = FastAPI(
    title="AI",
    description="AI API documentation",
    version="1.0.0",
    docs_url="/docs",
    openapi_url="/openapi.json",
)

@app.get("/")
def read_root():
    return {"message": "Hello, world!"}