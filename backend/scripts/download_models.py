"""Pre-download the embedding model into the local cache.

Run this once before going offline, or in a Docker build layer, so the first
API request does not pay the download cost:

    python scripts/download_models.py
"""

from __future__ import annotations

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.config import get_settings
from app.nlp.model_manager import ModelManager


def main() -> int:
    settings = get_settings()
    if not settings.enable_transformer_embeddings:
        print(
            "ENABLE_TRANSFORMER_EMBEDDINGS=false — nothing to download. "
            "The engine will use the deterministic lexical backend."
        )
        return 0

    print(f"Downloading / loading: {settings.model_name}")
    started = time.perf_counter()
    manager = ModelManager(settings)
    manager.warmup()
    elapsed = time.perf_counter() - started

    status = manager.status()
    print(f"backend        : {status['backend']}")
    print(f"dimension      : {status['dimension']}")
    print(f"degraded       : {status['degraded']}")
    if status["degradation_reason"]:
        print(f"reason         : {status['degradation_reason']}")
    print(f"elapsed        : {elapsed:.1f}s")

    return 1 if status["degraded"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
