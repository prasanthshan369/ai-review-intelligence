from __future__ import annotations

import json
import sys
from pathlib import Path


def _ensure_repo_on_path() -> Path:
    repo_root = Path(__file__).resolve().parents[1]
    if str(repo_root) not in sys.path:
        sys.path.insert(0, str(repo_root))
    return repo_root


def main() -> int:
    """Export the FastAPI OpenAPI schema to web/openapi.json without starting the server."""
    repo_root = _ensure_repo_on_path()
    from api.main import create_app

    app = create_app()
    output_path = repo_root / "web" / "openapi.json"
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(app.openapi(), indent=2) + "\n", encoding="utf-8")
    print(f"Wrote OpenAPI schema to {output_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

