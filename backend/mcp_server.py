import ast
import operator
import os
from dotenv import load_dotenv
from fastmcp import FastMCP

import json
from pydantic import ValidationError
import db
from services.embeddings import EmbeddingError, embed
from tool_models import CreateTaskInput, GetProjectTasksInput, SearchDocumentsInput

load_dotenv()

mcp = FastMCP("IntelliDesk Tools")

MAX_EXPRESSION_LENGTH = 100
MAX_EXPONENT = 100

_ALLOWED_BINARY = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.Pow: operator.pow,
}
_ALLOWED_UNARY = {ast.USub: operator.neg, ast.UAdd: operator.pos}


def _safe_eval(node):
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
        return node.value
    if isinstance(node, ast.BinOp) and type(node.op) in _ALLOWED_BINARY:
        left, right = _safe_eval(node.left), _safe_eval(node.right)
        if isinstance(node.op, ast.Pow) and abs(right) > MAX_EXPONENT:
            raise ValueError("Exponent too large")
        return _ALLOWED_BINARY[type(node.op)](left, right)
    if isinstance(node, ast.UnaryOp) and type(node.op) in _ALLOWED_UNARY:
        return _ALLOWED_UNARY[type(node.op)](_safe_eval(node.operand))
    raise ValueError("Unsupported expression")


@mcp.tool()
def calculator(expression: str) -> float:
    """Evaluate a basic arithmetic expression such as '840 * 15 / 100'.
    Supports + - * / ** and parentheses. Use this for any maths instead of guessing."""
    if len(expression) > MAX_EXPRESSION_LENGTH:
        raise ValueError("Expression too long")
    tree = ast.parse(expression, mode="eval")
    return float(_safe_eval(tree.body))

def _tavily():
    key = os.environ.get("TAVILY_API_KEY")
    if not key:
        raise RuntimeError("Web search is not set up on this server.")
    from tavily import TavilyClient

    return TavilyClient(api_key=key)

@mcp.tool()
def web_search(query: str) -> str:
    """Search the web for current information or facts about the outside world.
    Do NOT use this for questions about the user's own uploaded documents."""
    results = _tavily().search(query, max_results=3)
    lines = [f"{r['title']} ({r['url']}): {r['content'][:500]}" for r in results["results"]]
    return "\n\n".join(lines) or "No results found."

# ---- Story 2.3: task tools -------------------------------------------------
# project_id and access_token are filled in by the host (services/agent.py).
# The model never sees them, so it cannot choose a project or act as another user.

def _ok(**data) -> str:
    return json.dumps({"ok": True, **data})


def _fail(message: str) -> str:
    return json.dumps({"ok": False, "error": message})


@mcp.tool()
async def create_task(title: str, project_id: str, access_token: str) -> str:
    """Create a new to-do task in the user's current project.
    Use this when the user asks to add, create or remember a task."""
    try:
        args = CreateTaskInput(project_id=project_id, title=title)
    except ValidationError as exc:
        bad_fields = {str(err["loc"][0]) for err in exc.errors()}
        if "title" in bad_fields:
            return _fail("The task title must be 1 to 200 characters.")
        return _fail("There is no valid project selected.")

    try:
        task = await db.insert_task(access_token, str(args.project_id), args.title)
    except db.DatabaseError as exc:
        return _fail(str(exc))
    return _ok(task=task)


@mcp.tool()
async def get_project_tasks(project_id: str, access_token: str) -> str:
    """List the tasks in the user's current project.
    Use this when the user asks what tasks they have or what is on their list."""
    try:
        args = GetProjectTasksInput(project_id=project_id)
    except ValidationError:
        return _fail("There is no valid project selected.")

    try:
        tasks = await db.list_tasks(access_token, str(args.project_id))
    except db.DatabaseError as exc:
        return _fail(str(exc))
    return _ok(tasks=tasks)

# ---- Story 3.2: document search ---------------------------------------------
MIN_SIMILARITY = 0.55  # below this a passage is probably not about the question
MAX_TOP_K = 10
MAX_PASSAGE_CHARS = 1200


@mcp.tool()
async def search_workspace_documents(query: str, project_id: str, access_token: str, top_k: int = 5) -> str:
    """Search the user's OWN uploaded documents (the PDFs in their current project) for passages
    that answer a question.

    Use this when the question is about the user's own material: 'my document', 'the uploaded PDF',
    'our spec', 'my notes', 'the report', or anything only their files would contain.

    Do NOT use this for general knowledge, news, prices, weather or anything about the outside world
    (use web_search), for arithmetic (use calculator), or for the user's tasks (use get_project_tasks).

    Returns passages, each with its file_name. Cite the file name when you use a passage.
    If no passages come back, the documents do not cover the question."""
    try:
        args = SearchDocumentsInput(
            project_id=project_id,
            query=query,
            top_k=max(1, min(top_k, MAX_TOP_K)),
        )
    except ValidationError as exc:
        bad_fields = {str(err["loc"][0]) for err in exc.errors()}
        if "query" in bad_fields:
            return _fail("The search question must be 1 to 500 characters.")
        return _fail("There is no valid project selected.")

    try:
        [vector] = await embed([args.query], task_type="RETRIEVAL_QUERY")
        rows = await db.match_documents(access_token, vector, str(args.project_id), args.top_k)
    except EmbeddingError:
        return _fail("Searching the documents is temporarily unavailable.")
    except db.DatabaseError as exc:
        return _fail(str(exc))

    passages = [
        {
            "file_name": row["file_name"],
            "chunk_index": row["chunk_index"],
            "similarity": round(row["similarity"], 3),
            "content": row["content"][:MAX_PASSAGE_CHARS],
        }
        for row in rows
        if row["similarity"] >= MIN_SIMILARITY
    ]
    if not passages:
        return _ok(passages=[], note="No relevant passages were found in the user's documents.")
    return _ok(passages=passages)

if __name__ == "__main__":
    mcp.run()