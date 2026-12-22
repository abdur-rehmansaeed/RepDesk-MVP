import uvicorn
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from app.core.config import settings

app = FastAPI(title=settings.app_name, version=settings.app_version)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_methods=["*"],
    allow_headers=["*"],
)


class Health(BaseModel):
    status: str
    name: str
    version: str


@app.get("/health")
def health() -> Health:
    return Health(status="ok", name=settings.app_name, version=settings.app_version)


if __name__ == "__main__":
    uvicorn.run(
        "app.main:app",
        port=settings.api_port,
        reload=settings.app_env == "development",
    )
