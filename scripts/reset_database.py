#!/usr/bin/env python3
"""
Reset the ChromaDB vector store and document registry.

WARNING: This permanently deletes all indexed data.

Usage:
    python scripts/reset_database.py
    python scripts/reset_database.py --force
"""

from __future__ import annotations

import argparse
import shutil
import sys
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

sys.path.insert(0, str(Path(__file__).parent.parent))

from app.core.config import get_settings


def main(force: bool) -> None:
    settings = get_settings()

    chroma_path = settings.chroma_path_resolved
    registry_path = Path("data") / "document_registry.json"

    print("DocIntel — Database Reset")
    print(f"ChromaDB path: {chroma_path}")
    print(f"Registry file: {registry_path}")
    print()

    if not force:
        answer = input("This will DELETE all indexed data. Continue? [y/N] ").strip().lower()
        if answer not in ("y", "yes"):
            print("Aborted.")
            return

    # Remove ChromaDB
    if chroma_path.exists():
        shutil.rmtree(chroma_path)
        print(f"✓ Removed ChromaDB: {chroma_path}")
    else:
        print(f"  ChromaDB directory not found: {chroma_path}")

    # Remove registry
    if registry_path.exists():
        registry_path.unlink()
        print(f"✓ Removed registry: {registry_path}")
    else:
        print(f"  Registry not found: {registry_path}")

    print("\nDatabase reset complete.")
    print("Run 'python scripts/index_documents.py' to re-index.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Reset DocIntel database")
    parser.add_argument("--force", action="store_true", help="Skip confirmation prompt")
    args = parser.parse_args()
    main(args.force)
