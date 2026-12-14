"""Write the API's OpenAPI document to packages/api-client/openapi.json (input for the typed client).

Run: apps/api/.venv/Scripts/python apps/api/scripts/export_openapi.py
Uses throwaway, non-secret settings: the document does not depend on configuration values.
"""

from __future__ import annotations

import base64
import json
import os
import secrets
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "apps" / "api" / "src"))


def _k() -> str:
    return base64.urlsafe_b64encode(secrets.token_bytes(32)).rstrip(b"=").decode()


def main() -> None:
    from examverse_api.identity.tokens import generate_private_key_pem

    os.environ.update(
        {
            "EXAMVERSE_ENVIRONMENT": "development",
            "EXAMVERSE_DATABASE_URL": "postgresql+asyncpg://unused:unused@127.0.0.1:1/unused",
            "EXAMVERSE_JWT_PRIVATE_KEY_PEM": generate_private_key_pem(),
            "EXAMVERSE_DATA_ENCRYPTION_KEY": _k(),
            "EXAMVERSE_HMAC_KEY": _k(),
        }
    )
    from examverse_api.main import create_app

    doc = create_app().openapi()
    out = ROOT / "packages" / "api-client" / "openapi.json"
    out.write_text(json.dumps(doc, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
    print(f"wrote {out.relative_to(ROOT)} ({len(doc.get('paths', {}))} paths)")


if __name__ == "__main__":
    main()
