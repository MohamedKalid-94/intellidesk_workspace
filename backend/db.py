
import os

import httpx

TIMEOUT = 15.0
INSERT_BATCH = 50

class DatabaseError(Exception):
    """A database problem that is safe to show to the user."""


def _rest_url(path: str) -> str:
    """Build the Supabase REST API URL."""
    return f"{os.environ['SUPABASE_URL'].rstrip('/')}/rest/v1/{path}"


def _headers(access_token: str, prefer: str | None = None) -> dict:
    """Build request headers using the user's access token."""
    headers = {
        "apikey": os.environ["SUPABASE_ANON_KEY"],
        "Authorization": f"Bearer {access_token}",
        "Content-Type": "application/json",
    }

    if prefer:
        headers["Prefer"] = prefer

    return headers


async def _send(
    method: str,
    path: str,
    access_token: str,
    *,
    prefer: str | None = None,
    **kwargs,
) -> httpx.Response:
    """Send a request to Supabase and handle database errors."""

    async with httpx.AsyncClient(timeout=TIMEOUT) as client:
        try:
            response = await client.request(
                method,
                _rest_url(path),
                headers=_headers(access_token, prefer),
                **kwargs,
            )

        except httpx.HTTPError as exc:
            raise DatabaseError(
                "The database could not be reached."
            ) from exc

    if response.status_code in (401, 403):
        raise DatabaseError(
            "Permission denied: your session may have expired, "
            "or you may not have access to this project."
            )
        
    if response.status_code >= 400:
        raise DatabaseError("The database rejected the request.")

    # Important: return the successful response.
    return response


async def insert_task(
    access_token: str,
    project_id: str,
    title: str,
) -> dict:
    """Insert a task into the specified project."""

    response = await _send(
        "POST",
        "tasks",
        access_token,
        prefer="return=representation",
        json={
            "project_id": project_id,
            "title": title,
        },
    )

    data = response.json()

    if not data:
        raise DatabaseError(
            "Task creation returned no data."
        )

    return data[0]


async def list_tasks(
    access_token: str,
    project_id: str,
) -> list[dict]:
    """List tasks belonging to the specified project."""

    response = await _send(
        "GET",
        "tasks",
        access_token,
        params={
            "project_id": f"eq.{project_id}",
            "select": "id,title,status,created_at",
            "order": "created_at.desc",
            "limit": "50",
        },
    )


    return response.json()

# ---- documents (Story 3.1 and 3.2) ----
async def replace_document(access_token: str, project_id: str, file_name: str, rows: list[dict]) -> None:
    """Remove an earlier upload of the same file in this project, then store the new chunks."""
    await _send(
        "DELETE", "documents", access_token,
        params={"project_id": f"eq.{project_id}", "file_name": f"eq.{file_name}"},
    )
    for start in range(0, len(rows), INSERT_BATCH):
        await _send("POST", "documents", access_token, json=rows[start : start + INSERT_BATCH])

async def match_documents(access_token: str, embedding: list[float], project_id: str, top_k: int) -> list[dict]:
    """The closest chunks to a question, found by the match_documents database function."""
    response = await _send(
        "POST", "rpc/match_documents", access_token,
        json={"query_embedding": embedding, "match_count": top_k, "filter_project": project_id},
    )
    return response.json()