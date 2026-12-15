import os

import httpx

TIMEOUT = 15.0


class DatabaseError(Exception):
    """A database problem that is safe to show to the user."""


def _rest_url(path: str) -> str:
    return f"{os.environ['SUPABASE_URL'].rstrip('/')}/rest/v1/{path}"


def _headers(access_token: str, prefer: str | None = None) -> dict:
    headers = {
        "apikey": os.environ["SUPABASE_ANON_KEY"],
        "Authorization": f"Bearer {access_token}",
        "Content-Type": "application/json",
    }
    if prefer:
        headers["Prefer"] = prefer
    return headers


async def _send(method: str, path: str, access_token: str, *, prefer: str | None = None, **kwargs):
    async with httpx.AsyncClient(timeout=TIMEOUT) as client:
        try:
            response = await client.request(
                method, _rest_url(path), headers=_headers(access_token, prefer), **kwargs
            )
        except httpx.HTTPError as exc:
            raise DatabaseError("The database could not be reached.") from exc

    if response.status_code in (401, 403):
        raise DatabaseError("Permission denied: your session expired, or that project is not yours.")
    if response.status_code >= 400:
        raise DatabaseError("The database rejected the request.")
    return response


async def insert_task(access_token: str, project_id: str, title: str) -> dict:
    response = await _send(
        "POST", "tasks", access_token,
        prefer="return=representation",
        json={"project_id": project_id, "title": title},
    )
    return response.json()[0]


async def list_tasks(access_token: str, project_id: str) -> list[dict]:
    response = await _send(
        "GET", "tasks", access_token,
        params={
            "project_id": f"eq.{project_id}",
            "select": "id,title,status,created_at",
            "order": "created_at.desc",
            "limit": "50",
        },
    )
    return response.json()