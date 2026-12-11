#!/usr/bin/env python3
"""Version guard (CLAUDE.md "Bump versions with the change", docs/RELEASE.md).

For the backend, the console and the Android app: if the component's shipped files changed since
the latest release tag (`v*`, highest version), its version must be higher than at that tag.
The tags sit on `master` merge commits, so this compares file trees, not history.

Usage: .github/scripts/check_versions.py [--tag vX.Y.Z]   (exit 1 when a bump is missing)
Standard library only; run from anywhere inside the repository.
"""

from __future__ import annotations

import argparse
import fnmatch
import re
import subprocess
import sys
from collections.abc import Callable
from dataclasses import dataclass


def git(*args: str) -> str:
    return subprocess.run(
        ["git", *args], check=True, capture_output=True, text=True
    ).stdout


def file_at(ref: str | None, path: str) -> str | None:
    """A file's text at a tag, or in the working tree when `ref` is None."""
    if ref is None:
        try:
            with open(path, encoding="utf-8") as f:
                return f.read()
        except FileNotFoundError:
            return None
    try:
        return git("show", f"{ref}:{path}")
    except subprocess.CalledProcessError:
        return None


def semver(text: str) -> tuple[int, ...]:
    return tuple(int(part) for part in re.findall(r"\d+", text)[:3])


def backend_version(ref: str | None) -> tuple | None:
    text = file_at(ref, "backend/pyproject.toml") or ""
    m = re.search(r'^version\s*=\s*"([^"]+)"', text, re.MULTILINE)
    return (semver(m.group(1)), m.group(1), m.group(1)) if m else None


def console_version(ref: str | None) -> tuple | None:
    text = file_at(ref, "frontend/admin-web/package.json") or ""
    m = re.search(r'^\s*"version":\s*"([^"]+)"', text, re.MULTILINE)
    return (semver(m.group(1)), m.group(1), m.group(1)) if m else None


def android_version(ref: str | None) -> tuple | None:
    text = file_at(ref, "frontend/client-android/gradle.properties") or ""
    code = re.search(r"^oc\.versionCode=(\d+)", text, re.MULTILINE)
    name = re.search(r"^oc\.versionName=(\S+)", text, re.MULTILINE)
    if not (code and name):
        return None
    # versionCode decides (it must never be reused); the name has to change too (main).
    return ((int(code.group(1)),), f"{name.group(1)} ({code.group(1)})", name.group(1))


@dataclass(frozen=True)
class Component:
    name: str
    version: Callable[[str | None], tuple | None]
    version_file: str
    include: tuple[str, ...]
    exclude: tuple[str, ...] = ()

    def shipped(self, path: str) -> bool:
        return any(fnmatch.fnmatch(path, p) for p in self.include) and not any(
            fnmatch.fnmatch(path, p) for p in self.exclude
        )


COMPONENTS = (
    Component(
        "backend",
        backend_version,
        "backend/pyproject.toml",
        include=(
            "backend/src/*",
            "backend/alembic/*",
            "backend/scripts/*",
            "backend/Dockerfile",
            "backend/pyproject.toml",
            "backend/uv.lock",
            "backend/compose*.yaml",
        ),
        exclude=("*/__pycache__/*",),
    ),
    Component(
        "console",
        console_version,
        "frontend/admin-web/package.json",
        include=("frontend/admin-web/*",),
        exclude=(
            "*.test.ts",
            "frontend/admin-web/src/test-setup.ts",
            "frontend/admin-web/*.md",
            "frontend/admin-web/eslint.config.*",
        ),
    ),
    Component(
        "android",
        android_version,
        "frontend/client-android/gradle.properties",
        include=(
            "frontend/client-android/app/src/main/*",
            "frontend/client-android/app/build.gradle.kts",
            "frontend/client-android/gradle/libs.versions.toml",
            "frontend/client-android/gradle.properties",
        ),
    ),
)


def latest_tag() -> str | None:
    tags = git("tag", "--list", "v[0-9]*", "--sort=-v:refname").split()
    return tags[0] if tags else None


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--tag", help="compare with this tag instead of the latest v* tag"
    )
    tag = parser.parse_args().tag or latest_tag()
    if not tag:
        print("no v* tag: nothing to compare with")
        return 0
    # Committed changes and the working tree (a local run before committing sees them too).
    changed = set(git("diff", "--name-only", tag).split())
    changed |= set(git("ls-files", "--others", "--exclude-standard").split())

    failed = False
    print(f"compared with {tag}")
    for c in COMPONENTS:
        files = sorted(p for p in changed if c.shipped(p))
        before, now = c.version(tag), c.version(None)
        if now is None:
            print(f"  {c.name}: can't read the version in {c.version_file}")
            failed = True
            continue
        if not files:
            print(f"  {c.name}: unchanged ({now[1]})")
            continue
        # (order key, label, name): the key must rise and the name must change.
        if before is not None and (now[0] <= before[0] or now[2] == before[2]):
            print(
                f"  {c.name}: {len(files)} shipped file(s) changed since {tag} "
                f"(e.g. {files[0]}), but its version {now[1]} is not a bump from {before[1]}. "
                f"Bump it in {c.version_file} (CLAUDE.md; Android: versionCode + 1 and a new "
                f"versionName)."
            )
            failed = True
        else:
            print(
                f"  {c.name}: {before[1] if before else 'new'} -> {now[1]} ({len(files)} file(s))"
            )
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
