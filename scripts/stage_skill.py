#!/usr/bin/env python3
"""Build and verify an isolated Baton skill directory and byte manifest."""
import argparse
import hashlib
import json
import re
import sys
from pathlib import Path


SKILL = "ai-collaboration"
MANIFEST = "baton-skill-manifest.json"
ROOT_FILES = ("SKILL.md", "VERSION", "README.md", "CHANGELOG.md", "AGENTS.md", "CONTRIBUTING.md")
RESOURCE_DIRS = ("docs", "references", "scripts")
RESOURCE_SUFFIXES = {".md", ".json", ".py"}
COMMIT = re.compile(r"(?:[0-9a-f]{40}|[0-9a-f]{64})")


def fingerprint(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def stage(source, output, base_commit):
    if not COMMIT.fullmatch(base_commit):
        raise ValueError("base commit must be a full Git object ID")
    version = (source / "VERSION").read_text(encoding="utf-8").strip()
    if not re.fullmatch(r"\d+\.\d+(?:\.\d+)?", version):
        raise ValueError("invalid source version")
    files = [source / name for name in ROOT_FILES]
    for directory in RESOURCE_DIRS:
        folder = source / directory
        if not folder.is_dir():
            raise ValueError("missing resource directory: " + directory)
        files.extend(path for path in folder.rglob("*")
                     if path.is_file() and path.suffix in RESOURCE_SUFFIXES and "__pycache__" not in path.parts)
    payload = {}
    for path in sorted(files):
        path.resolve().relative_to(source)
        if path.is_symlink() or not path.is_file():
            raise ValueError("resource must be an ordinary source file: " + str(path))
        payload[path.relative_to(source).as_posix()] = path.read_bytes()
    expected_version = f'version: "{version}"'
    frontmatter = payload["SKILL.md"].decode("utf-8").split("---", maxsplit=2)[1]
    if f"name: {SKILL}" not in frontmatter.splitlines() or expected_version not in frontmatter:
        raise ValueError("skill metadata does not match source version")

    output.mkdir(parents=True, exist_ok=False)
    target = output / SKILL
    for relative, raw in payload.items():
        dest = target / relative
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(raw)
    manifest = {"schema": 1, "skill": SKILL, "version": version, "source_base_commit": base_commit,
                "source_kind": "working-tree", "files": {
                    name: hashlib.sha256(raw).hexdigest() for name, raw in payload.items()}}
    (output / MANIFEST).write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return verify(output)


def verify(output):
    manifest = json.loads((output / MANIFEST).read_text(encoding="utf-8"))
    if not isinstance(manifest, dict) or manifest.get("schema") != 1 or manifest.get("skill") != SKILL:
        raise ValueError("invalid skill manifest")
    if manifest.get("source_kind") != "working-tree" or not COMMIT.fullmatch(manifest.get("source_base_commit", "")):
        raise ValueError("invalid source revision")
    expected = manifest.get("files")
    if not isinstance(expected, dict) or not set(ROOT_FILES).issubset(expected):
        raise ValueError("missing mandatory manifest files")
    target = output / SKILL
    actual = {}
    for path in sorted(target.rglob("*")):
        if path.is_symlink():
            raise ValueError("unexpected symbolic link: " + str(path))
        if path.is_file():
            path.resolve().relative_to(target)
            actual[path.relative_to(target).as_posix()] = fingerprint(path)
    missing = sorted(expected.keys() - actual.keys())
    added = sorted(actual.keys() - expected.keys())
    changed = sorted(name for name in actual.keys() & expected.keys() if actual[name] != expected[name])
    if missing or added or changed:
        raise ValueError(f"skill contents differ: missing={missing} added={added} changed={changed}")
    if (target / "VERSION").read_text(encoding="utf-8").strip() != manifest.get("version"):
        raise ValueError("version does not match staged source")
    return {"event": "SKILL_STAGE_VERIFIED", "skill": SKILL, "files": len(actual),
            "version": manifest["version"], "source_base_commit": manifest["source_base_commit"]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    builder = commands.add_parser("stage")
    builder.add_argument("--source", type=Path, default=Path(__file__).resolve().parents[1])
    builder.add_argument("--base-commit", required=True)
    builder.add_argument("--output", type=Path, required=True)
    reader = commands.add_parser("verify")
    reader.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        output = args.output.resolve()
        result = stage(args.source.resolve(), output, args.base_commit) if args.command == "stage" else verify(output)
    except (OSError, ValueError, TypeError, IndexError, RecursionError) as exc:
        print(json.dumps({"event": "SKILL_STAGE_BLOCKED", "reason": str(exc)}))
        return 1
    print(json.dumps(result))
    return 0


if __name__ == "__main__":
    sys.exit(main())
