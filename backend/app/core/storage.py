"""Private files in Supabase Storage. Paths always start with the gym's id."""

from functools import lru_cache
from uuid import UUID

import httpx2

from app.core.config import settings
from app.core.errors import AppError

BUCKET = "gym-files"


@lru_cache
def client() -> httpx2.Client:
    key = settings.supabase_secret_key.get_secret_value()
    return httpx2.Client(
        base_url=f"{settings.supabase_url.rstrip('/')}/storage/v1",
        headers={"apikey": key, "Authorization": f"Bearer {key}"},
        timeout=30,
    )


def call(method: str, path: str, **kwargs) -> httpx2.Response:
    try:
        response = client().request(method, path, **kwargs)
    except httpx2.HTTPError as error:
        raise AppError(503, "Files are not available right now. Try again.") from error
    if response.status_code >= 400:
        raise AppError(502, "The file could not be saved or opened. Try again.")
    return response


def save(gym_id: UUID, name: str, data: bytes, content_type: str) -> str:
    path = f"{gym_id}/{name}"
    headers = {"Content-Type": content_type, "x-upsert": "true"}
    call("POST", f"/object/{BUCKET}/{path}", content=data, headers=headers)
    return path


def read(path: str) -> bytes:
    return call("GET", f"/object/{BUCKET}/{path}").content


def delete(path: str) -> None:
    call("DELETE", f"/object/{BUCKET}", json={"prefixes": [path]})
