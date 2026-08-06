"""Write the OpenAPI schema to ``docs/openapi.json``.

Keeping the schema in the repository makes API drift visible in code review and
lets the frontend type declarations be diffed against it in CI.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.main import create_app

OUTPUT = Path(__file__).resolve().parents[2] / "docs" / "openapi.json"


def main() -> int:
    app = create_app()
    schema = app.openapi()
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(json.dumps(schema, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    paths = len(schema.get("paths", {}))
    components = len(schema.get("components", {}).get("schemas", {}))
    print(f"Wrote {OUTPUT} ({paths} paths, {components} schemas)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
