"""Write the agent graph as a Mermaid diagram, so the design is always visible next to the code.

Run from the backend folder:  python scripts/render_graph.py            (writes ../docs/agent-graph.md)
                              python scripts/render_graph.py --out some/file.md
Needs GEMINI_API_KEY in backend/.env, because importing the graph loads the model client.
"""
import argparse
import os
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND))

from graph.build import graph  # noqa: E402


def render() -> str:
    return "# Agent graph\n\n```mermaid\n" + graph.get_graph().draw_mermaid() + "\n```\n"


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", default=str(BACKEND.parent / "docs" / "agent-graph.md"))
    args = parser.parse_args()
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(render(), encoding="utf-8")
    print(f"Wrote {out}")