import base64
import json
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "check_no_secrets.py"


def fake_key(role: str) -> str:
    def part(data: dict) -> str:
        return base64.urlsafe_b64encode(json.dumps(data).encode()).decode().rstrip("=")

    return f"{part({'alg': 'HS256', 'typ': 'JWT'})}.{part({'iss': 'supabase', 'role': role})}.signature-goes-here"


@pytest.fixture
def repo(tmp_path):
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)

    def add(name: str, text: str, track: bool = True):
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        if track:
            subprocess.run(["git", "add", name], cwd=tmp_path, check=True)

    add("README.md", "# IntelliDesk\n")
    add("frontend/app/page.tsx", "export default function Home() { return null }\n")
    return add, tmp_path


def run_check(root):
    result = subprocess.run([sys.executable, str(SCRIPT), "--root", str(root)], capture_output=True, text=True)
    return result.returncode, result.stdout


def test_a_clean_repo_passes(repo):
    _, root = repo
    code, out = run_check(root)
    assert code == 0 and "No secrets found." in out


def test_the_template_may_be_committed_but_a_real_env_file_may_not(repo):
    add, root = repo
    add(".env.example", "GEMINI_API_KEY=\n")
    assert run_check(root)[0] == 0
    add("backend/.env", "GEMINI_API_KEY=abc\n")
    code, out = run_check(root)
    assert code == 1 and "backend/.env: an environment file is committed" in out


def test_a_local_env_file_that_is_not_tracked_is_fine(repo):
    add, root = repo
    add("backend/.env", "GEMINI_API_KEY=abc\n", track=False)
    assert run_check(root)[0] == 0


def test_a_committed_service_role_key_is_found_anywhere_and_never_printed(repo):
    add, root = repo
    key = fake_key("service_role")
    add("backend/notes.txt", f"temporary: {key}\n")
    code, out = run_check(root)
    assert code == 1 and "backend/notes.txt:1: a Supabase service_role key is committed" in out
    assert key not in out


def test_the_public_anon_key_is_not_a_problem(repo):
    add, root = repo
    add("frontend/.env.example", f"NEXT_PUBLIC_SUPABASE_ANON_KEY={fake_key('anon')}\n")
    assert run_check(root)[0] == 0


@pytest.mark.parametrize(
    "line",
    ["const k = process.env.SUPABASE_SERVICE_ROLE_KEY // service_role", "const s = 'sb_secret_abc123'", "SUPABASE_JWT_SECRET=x"],
)
def test_server_only_secret_names_in_frontend_code_are_found(repo, line):
    add, root = repo
    add("frontend/utils/admin.ts", line + "\n")
    code, out = run_check(root)
    assert code == 1 and "frontend/utils/admin.ts:1" in out


def test_the_same_words_in_backend_code_are_not_a_problem(repo):
    add, root = repo
    add("backend/auth.py", "# never use the service_role key here\n")
    assert run_check(root)[0] == 0


def test_a_secret_sent_to_the_browser_through_a_public_variable_is_found(repo):
    add, root = repo
    add("frontend/app/config.ts", "const a = process.env.NEXT_PUBLIC_SUPABASE_URL\nconst b = process.env.NEXT_PUBLIC_SERVICE_KEY\n")
    code, out = run_check(root)
    assert code == 1 and "config.ts:2: NEXT_PUBLIC_SERVICE_KEY" in out and "config.ts:1" not in out