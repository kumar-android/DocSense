#!/usr/bin/env python3
"""
Download a curated set of sample documents for DocSense.

Documents share a common technical theme (developer tooling documentation)
so meaningful cross-document questions can be asked.

Usage:
    python scripts/download_samples.py

All files are placed under data/sample_documents/.
Already-downloaded valid files are skipped.
"""

from __future__ import annotations

import hashlib
import mimetypes
import sys
import urllib.request
import urllib.error
from pathlib import Path
from typing import Optional

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

# ── Sample corpus ─────────────────────────────────────────────────────────────
#
# Coherent dataset: public technical documentation + specifications.
# All documents are publicly available and freely redistributable.
#
# Format:
#   (url, filename, description)
#
SAMPLES = [
    # FastAPI - intro sections from the public docs (plain text export)
    (
        "https://raw.githubusercontent.com/tiangolo/fastapi/master/docs/en/docs/index.md",
        "fastapi_intro.md",
        "FastAPI framework introduction and overview",
    ),
    # Docker getting started guide
    (
        "https://raw.githubusercontent.com/docker/docs/main/content/get-started/overview.md",
        "docker_overview.md",
        "Docker platform overview and core concepts",
    ),
    # Git documentation - getting started
    (
        "https://raw.githubusercontent.com/git/git/master/Documentation/gittutorial.txt",
        "git_tutorial.txt",
        "Official Git tutorial and basic usage guide",
    ),
    # Python packaging user guide
    (
        "https://raw.githubusercontent.com/pypa/packaging.python.org/main/source/tutorials/installing-packages.rst",
        "python_packaging.txt",
        "Python packaging and pip installation guide",
    ),
    # SQLite documentation overview
    (
        "https://raw.githubusercontent.com/sqlite/sqlite/master/README.md",
        "sqlite_readme.md",
        "SQLite database overview and features",
    ),
    # Pydantic v2 docs
    (
        "https://raw.githubusercontent.com/pydantic/pydantic/main/docs/index.md",
        "pydantic_intro.md",
        "Pydantic data validation library introduction",
    ),
]

# Fallback corpus used when internet is unavailable
FALLBACK_CORPUS = [
    (
        "fastapi_intro.txt",
        """\
FastAPI Introduction
====================

FastAPI is a modern, fast (high-performance) web framework for building APIs with Python 3.8+ based on standard Python type hints.

Key Features
------------

FastAPI is designed to be:
- Fast: Very high performance, on par with NodeJS and Go.
- Fast to code: Increase the speed to develop features by about 200% to 300%.
- Fewer bugs: Reduce about 40% of human (developer) induced errors.
- Intuitive: Great editor support with completion everywhere.
- Easy: Designed to be easy to use and learn. Less time reading docs.
- Short: Minimize code duplication.
- Robust: Get production-ready code with automatic interactive documentation.
- Standards-based: Based on (and fully compatible with) the open standards for APIs: OpenAPI and JSON Schema.

Request Validation
-----------------

FastAPI uses Pydantic models for request body validation. When you declare a function parameter with a type annotation, FastAPI will:
1. Read the body of the request as JSON.
2. Convert the corresponding types.
3. Validate the data (returning a clear error if invalid).
4. Give you the received data in the parameter.

Route Definition
---------------

Routes in FastAPI are defined using Python decorators:

    @app.get("/items/{item_id}")
    async def read_item(item_id: int, q: Optional[str] = None):
        return {"item_id": item_id, "q": q}

Dependency Injection
-------------------

FastAPI has a simple but powerful dependency injection system. Dependencies are declared as function parameters using the Depends() marker.

Authentication
--------------

FastAPI supports OAuth2 with JWT tokens, HTTP Basic Auth, and API key authentication through its security utilities. The recommended approach for production APIs is OAuth2 with JWT bearer tokens.

Performance
-----------

FastAPI is one of the fastest Python frameworks available. It is built on Starlette for the web layer and Pydantic for data validation. The asynchronous support allows handling many concurrent connections efficiently.
""",
    ),
    (
        "docker_overview.txt",
        """\
Docker Overview
===============

Docker is an open platform for developing, shipping, and running applications. Docker enables you to separate your applications from your infrastructure so you can deliver software quickly.

What is a Container?
-------------------

A container is a runnable instance of an image. You can create, start, stop, move, or delete a container using the Docker API or CLI. A container is relatively well isolated from other containers and its host machine.

Dockerfile
----------

A Dockerfile is a text document that contains all the commands a user could call on the command line to assemble an image. Using docker build, users can create an automated build that executes several command-line instructions in succession.

Key Dockerfile instructions:
- FROM: Sets the base image
- RUN: Executes commands during image build
- COPY: Copies files from host to container
- EXPOSE: Documents which ports the container listens on
- CMD: Specifies the default command to run
- ENV: Sets environment variables

Docker Compose
--------------

Docker Compose is a tool for defining and running multi-container Docker applications. With Compose, you use a YAML file to configure your application's services. Then, with a single command, you create and start all the services from your configuration.

Container Networking
-------------------

Docker containers can communicate with each other and the outside world through networks. By default, Docker creates a bridge network that allows containers to communicate. You can create custom networks to isolate containers.

Volumes
-------

Docker volumes are used to persist data generated by and used by Docker containers. Volumes are completely managed by Docker and are the preferred mechanism for persisting data. Unlike bind mounts, volumes work on both Linux and Windows containers.

Security
--------

Docker uses namespaces and cgroups for container isolation. Namespaces provide isolated views of system resources while cgroups limit resource usage. For production, it is recommended to run containers as non-root users.
""",
    ),
    (
        "git_basics.txt",
        """\
Git Version Control System
==========================

Git is a distributed version control system designed to handle everything from small to very large projects with speed and efficiency.

Basic Concepts
--------------

Repository (repo): A directory containing your project files and the entire revision history.

Commit: A snapshot of changes. Each commit has a unique SHA-1 identifier.

Branch: A lightweight movable pointer to a commit. The default branch is usually called 'main' or 'master'.

Remote: A version of your repository hosted on the internet or network.

Branching
---------

Git branching is one of its most powerful features. Branches allow you to diverge from the main line of development and continue to work without affecting that main line.

Creating a branch:
    git branch feature/new-feature
    git checkout feature/new-feature
    # or combined:
    git checkout -b feature/new-feature

Merging
-------

After finishing work on a branch, you merge it back into the main branch:
    git checkout main
    git merge feature/new-feature

Configuration
-------------

Git configuration is stored at three levels:
1. System level: /etc/gitconfig - applies to all users
2. Global level: ~/.gitconfig - applies to current user
3. Local level: .git/config - applies to the repository

Configure user identity:
    git config --global user.name "Your Name"
    git config --global user.email "you@example.com"

Authentication
--------------

Git supports multiple authentication methods:
- SSH keys (recommended for remote repositories)
- Personal access tokens (for HTTPS)
- Credential helpers for storing credentials securely

Unlike Docker which uses token-based authentication for registry access, Git uses SSH keys or HTTPS tokens for repository authentication. Both systems support two-factor authentication.
""",
    ),
    (
        "pydantic_intro.txt",
        """\
Pydantic — Data Validation Using Python Type Hints
===================================================

Pydantic is the most widely used data validation library for Python. Fast and extensible, Pydantic plays nicely with your linters/IDE/brain. Define how data should be in pure, canonical Python 3.8+; validate it with Pydantic.

Core Features
-------------

Data Validation: Pydantic validates data at runtime using Python type annotations. If data is invalid, a ValidationError is raised with details of what went wrong.

Data Serialization: Pydantic models can be easily serialized to dictionaries and JSON.

Performance: Pydantic v2 is written in Rust and is significantly faster than v1.

Defining Models
---------------

A Pydantic model is defined by creating a class that inherits from BaseModel:

    from pydantic import BaseModel

    class User(BaseModel):
        id: int
        name: str
        email: str

Field Validation
----------------

Pydantic provides Field() for additional validation and metadata:

    from pydantic import BaseModel, Field

    class Product(BaseModel):
        name: str = Field(..., min_length=1, max_length=100)
        price: float = Field(..., gt=0)
        quantity: int = Field(default=0, ge=0)

Settings Management
-------------------

Pydantic Settings (pydantic-settings package) allows loading configuration from environment variables and .env files. This is particularly useful for FastAPI applications where configuration needs to come from the environment.

    from pydantic_settings import BaseSettings

    class Settings(BaseSettings):
        database_url: str
        api_key: str

        class Config:
            env_file = ".env"

Validators
----------

Custom validators can be defined using the @field_validator decorator:

    from pydantic import BaseModel, field_validator

    class UserModel(BaseModel):
        username: str

        @field_validator('username')
        def username_must_be_lowercase(cls, v):
            return v.lower()
""",
    ),
]

# ─────────────────────────────────────────────────────────────────────────────

OUTPUT_DIR = Path(__file__).parent.parent / "data" / "sample_documents"


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def download_file(url: str, dest: Path) -> bool:
    """Download *url* to *dest*. Returns True on success."""
    try:
        req = urllib.request.Request(
            url, headers={"User-Agent": "DocSense/1.0 sample-downloader"}
        )
        with urllib.request.urlopen(req, timeout=15) as resp:
            if resp.status != 200:
                print(f"  ✗ HTTP {resp.status}")
                return False
            content = resp.read()
        if not content:
            print(f"  ✗ Empty response")
            return False
        dest.write_bytes(content)
        return True
    except urllib.error.URLError as exc:
        print(f"  ✗ Network error: {exc}")
        return False
    except Exception as exc:
        print(f"  ✗ Error: {exc}")
        return False


def write_fallback_corpus() -> None:
    """Write bundled fallback text files when internet is unavailable."""
    print("\nWriting fallback corpus...")
    for filename, content in FALLBACK_CORPUS:
        path = OUTPUT_DIR / filename
        if path.exists():
            print(f"  ↷ {filename} (already exists)")
            continue
        path.write_text(content, encoding="utf-8")
        print(f"  ✓ {filename} (fallback)")


def write_sources_md(downloaded: list[tuple[str, str, str]]) -> None:
    """Write SOURCES.md documenting origin and license of each file."""
    sources_path = OUTPUT_DIR / "SOURCES.md"
    lines = [
        "# Sample Document Sources\n",
        "These documents were downloaded from public repositories for demonstration purposes.\n",
        "All documents are publicly available and freely usable for educational purposes.\n",
        "\n## Downloaded Documents\n",
    ]
    for url, filename, desc in downloaded:
        lines.append(f"### {filename}\n")
        lines.append(f"- **Description**: {desc}\n")
        lines.append(f"- **Source URL**: {url}\n")
        lines.append(f"- **License**: See source repository\n\n")

    lines += [
        "\n## Fallback Corpus\n",
        "If internet is unavailable, DocSense includes a small built-in corpus:\n\n",
    ]
    for filename, content in FALLBACK_CORPUS:
        lines.append(f"- **{filename}**: Created for DocSense demonstration.\n")

    sources_path.write_text("".join(lines), encoding="utf-8")
    print(f"\nWrote SOURCES.md")


def main() -> None:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    print(f"DocSense — Sample Document Downloader")
    print(f"Output: {OUTPUT_DIR}\n")

    successful: list[tuple[str, str, str]] = []
    failed: list[str] = []

    for url, filename, desc in SAMPLES:
        dest = OUTPUT_DIR / filename
        print(f"→ {filename}")
        print(f"  {desc}")

        if dest.exists() and dest.stat().st_size > 0:
            checksum = sha256_file(dest)
            print(f"  ↷ Already downloaded (sha256: {checksum[:12]}...)")
            successful.append((url, filename, desc))
            continue

        ok = download_file(url, dest)
        if ok:
            checksum = sha256_file(dest)
            size_kb = dest.stat().st_size // 1024
            print(f"  ✓ {size_kb} KB (sha256: {checksum[:12]}...)")
            successful.append((url, filename, desc))
        else:
            failed.append(filename)
        print()

    # Always write fallback corpus
    write_fallback_corpus()
    write_sources_md(successful)

    print(f"\n{'=' * 50}")
    print(f"Downloaded: {len(successful)}/{len(SAMPLES)}")
    if failed:
        print(f"Failed:     {len(failed)} — {', '.join(failed)}")
        print("\nFallback corpus is available for offline demonstration.")

    print(f"\nNext step:")
    print(f"  python scripts/index_documents.py")
    print()


if __name__ == "__main__":
    main()
