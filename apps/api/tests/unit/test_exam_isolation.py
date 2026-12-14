"""The exam pool must keep working when AI, OCR and other slow services are down (project rules). Statically enforced by
import-linter; this test checks the runtime import graph in a clean interpreter as a second line of defence."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

FORBIDDEN = [
    "openai",
    "google.genai",
    "ollama",
    "httpx",
    "examverse_api.main",
    "examverse_api.identity.passwords",
    "examverse_api.identity.router_auth",
    "examverse_api.ai_gateway",
    "examverse_api.documents",
    "examverse_api.similarity",
    "examverse_api.classification",
    "examverse_api.generation",
]


def test_exam_app_import_graph_is_clean() -> None:
    code = (
        "import json, sys; import examverse_api.app_exam as m; m.create_exam_app(); "
        f"print(json.dumps(sorted(n for n in {FORBIDDEN!r} if n in sys.modules)))"
    )
    env = {**os.environ, "EXAMVERSE_API_ROLE": "exam", "PYTHONPATH": str(Path(__file__).resolve().parents[2] / "src")}
    out = subprocess.run([sys.executable, "-c", code], env=env, capture_output=True, text=True, check=True, timeout=60)  # noqa: S603
    loaded = json.loads(out.stdout.strip().splitlines()[-1])
    assert loaded == [], f"exam app loaded forbidden modules: {loaded}"
