#!/usr/bin/env python3
"""Fail if a secret is committed, or could reach the browser. Uses only the Python standard library.

Run from the repo root:  python scripts/check_no_secrets.py
CI runs it on every pull request. It looks only at files that git tracks, so your local .env is fine.
"""
import argparse
import base64
import json
import re
import subprocess
import sys
from pathlib import Path

ENV_FILE = re.compile(r"(^|/)\.env(\..+)?$")
FRONTEND_FORBIDDEN = re.compile(r"service_role|SUPABASE_JWT_SECRET|sb_secret_", re.IGNORECASE)
PUBLIC_NAME = re.compile(r"NEXT_PUBLIC_[A-Z0-9_]+")
ALLOWED_PUBLIC = {"NEXT_PUBLIC_SUPABASE_URL", "NEXT_PUBLIC_SUPABASE_ANON_KEY", "NEXT_PUBLIC_API_URL"}
SECRET_SHAPED = re.compile(r"SECRET|SERVICE|PRIVATE|PASSWORD|TOKEN")
JWT = re.compile(r"eyJ[A-Za-z0-9_-]{8,}\.(eyJ[A-Za-z0-9_-]{8,})\.[A-Za-z0-9_-]{4,}")
FRONTEND_SUFFIXES = {".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs", ".json", ".css", ".md"}
SKIP_NAMES = {"package-lock.json"}
MAX_BYTES = 1_000_000


def tracked_files(root: Path) -> list[str]:
    out = subprocess.run(["git", "ls-files", "-z"], cwd=root, capture_output=True, check=True)
    return [name for name in out.stdout.decode().split("\0") if name]


def jwt_role(payload_b64: str):
    try:
        padded = payload_b64 + "=" * (-len(payload_b64) % 4)
        return json.loads(base64.urlsafe_b64decode(padded)).get("role")
    except Exception:
        return None


def check(root: Path) -> list[str]:
    problems: list[str] = []
    for name in tracked_files(root):
        path = root / name
        if ENV_FILE.search(name) and not name.endswith(".env.example"):
            problems.append(f"{name}: an environment file is committed. Remove it from git and rotate its keys.")
        if path.name in SKIP_NAMES or not path.is_file() or path.stat().st_size > MAX_BYTES:
            continue
        try:
            lines = path.read_text(encoding="utf-8").splitlines()
        except UnicodeDecodeError:
            continue

        in_frontend = name.startswith("frontend/") and path.suffix in FRONTEND_SUFFIXES
        for number, line in enumerate(lines, start=1):
            for match in JWT.finditer(line):
                if jwt_role(match.group(1)) == "service_role":
                    problems.append(f"{name}:{number}: a Supabase service_role key is committed. Rotate it now.")
            if in_frontend:
                if FRONTEND_FORBIDDEN.search(line):
                    problems.append(f"{name}:{number}: a server-only secret name appears in frontend code.")
                for var in PUBLIC_NAME.findall(line):
                    if var not in ALLOWED_PUBLIC and SECRET_SHAPED.search(var):
                        problems.append(f"{name}:{number}: {var} would be sent to every browser. Do not use NEXT_PUBLIC_ for secrets.")
    return problems


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", default=".")
    found = check(Path(parser.parse_args().root).resolve())
    for problem in found:
        print(problem)
    print("No secrets found." if not found else f"\n{len(found)} problem(s) found.")
    sys.exit(1 if found else 0)