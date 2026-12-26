#!/usr/bin/env python3
"""GitLab CI release helper for ShuhariSpec multi-environment distribution."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import sys
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path


def compute_staging_version(base_version: str, short_sha: str, date_str: str | None = None) -> str:
    """Builds a deterministic staging prerelease version string."""
    clean_base = base_version.strip().lstrip("v").split("-", 1)[0]
    day = date_str or datetime.now(timezone.utc).strftime("%Y%m%d")
    sha = (short_sha or "local").strip()[:8]
    return f"{clean_base}-staging.{day}.{sha}"


def validate_manifest_sync(repo_root: Path) -> str:
    """Validates that package.json, plugin.json, and kit/VERSION share the same base SemVer."""
    pkg_path = repo_root / "package.json"
    if not pkg_path.is_file():
        raise ValueError(f"Missing package.json at {pkg_path}")
    pkg_version = str(json.loads(pkg_path.read_text(encoding="utf-8")).get("version", "")).strip()
    if not pkg_version:
        raise ValueError("package.json has an empty version")

    found: list[tuple[str, str]] = [("package.json", pkg_version.lstrip("v").split("-", 1)[0])]

    plugin_path = repo_root / "plugin.json"
    if plugin_path.is_file():
        plugin_ver = str(json.loads(plugin_path.read_text(encoding="utf-8")).get("version", "")).strip()
        found.append(("plugin.json", plugin_ver.lstrip("v").split("-", 1)[0]))

    kit_version_path = repo_root / "kit" / "VERSION"
    if kit_version_path.is_file():
        kit_ver = kit_version_path.read_text(encoding="utf-8").strip()
        found.append(("kit/VERSION", kit_ver.lstrip("v").split("-", 1)[0]))

    unique_versions = {ver for _, ver in found}
    if len(unique_versions) != 1 or "" in unique_versions:
        details = ", ".join(f"{name}={ver or '<empty>'}" for name, ver in found)
        raise ValueError(f"Version manifests are out of sync: {details}")

    return found[0][1]


def validate_tag_version(tag: str, base_version: str, repo_root: Path | None = None) -> str:
    """Validates that a release tag matches package.json (and all manifests when repo_root is set)."""
    if repo_root is not None:
        synced_base = validate_manifest_sync(repo_root)
    else:
        synced_base = base_version.strip().lstrip("v").split("-", 1)[0]
    normalized_tag = tag.strip().lstrip("v")
    tag_base = normalized_tag.split("-", 1)[0]
    pkg_base = base_version.strip().lstrip("v").split("-", 1)[0]
    if tag_base != pkg_base or tag_base != synced_base:
        raise ValueError(
            f"Tag version '{tag}' (base '{tag_base}') does not match package.json '{pkg_base}' / manifests '{synced_base}'."
        )
    return normalized_tag


def compute_sha256(file_path: Path) -> str:
    """Computes lowercase hex SHA-256 digest for a file."""
    h = hashlib.sha256()
    with file_path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def merge_manifest(
    existing_manifest: dict | None,
    channel: str,
    entry: dict,
    updated_at: str | None = None,
) -> dict:
    """Merges a single channel entry into manifest.json while preserving other channels."""
    base = existing_manifest if isinstance(existing_manifest, dict) else {}
    channels = dict(base.get("channels") or {})
    channels[channel] = entry
    return {
        "schemaVersion": 1,
        "updatedAt": updated_at or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "channels": channels,
    }


def _http_request(url: str, method: str = "GET", data: bytes | None = None, headers: dict | None = None) -> bytes:
    req = urllib.request.Request(url, data=data, method=method, headers=headers or {})
    with urllib.request.urlopen(req, timeout=15) as resp:
        return resp.read()


def upload_generic_package(
    api_v4_url: str,
    project_id: str,
    job_token: str,
    version: str,
    tarball_path: Path,
) -> str:
    """Uploads tarball to GitLab Generic Package Registry and returns its download URL."""
    filename = tarball_path.name
    url = f"{api_v4_url.rstrip('/')}/projects/{project_id}/packages/generic/shuharispec/{version}/{filename}"
    _http_request(
        url,
        method="PUT",
        data=tarball_path.read_bytes(),
        headers={"JOB-TOKEN": job_token},
    )
    return url


def create_gitlab_release(
    api_v4_url: str,
    project_id: str,
    job_token: str,
    tag_name: str,
    tarball_url: str,
    filename: str,
) -> None:
    """Creates a GitLab Release linked to the uploaded package tarball (idempotent on 409)."""
    url = f"{api_v4_url.rstrip('/')}/projects/{project_id}/releases"
    payload = json.dumps({
        "name": f"ShuhariSpec {tag_name}",
        "tag_name": tag_name,
        "description": f"Automated release for `{tag_name}`.",
        "assets": {
            "links": [
                {"name": filename, "url": tarball_url, "link_type": "package"}
            ]
        },
    }).encode("utf-8")
    try:
        _http_request(
            url,
            method="POST",
            data=payload,
            headers={"JOB-TOKEN": job_token, "Content-Type": "application/json"},
        )
    except urllib.error.HTTPError as exc:
        if exc.code != 409:
            raise


def fetch_existing_manifest(manifest_url: str) -> dict | None:
    """Fetches currently published manifest.json if available, returning None on first deploy."""
    if not manifest_url:
        return None
    try:
        raw = _http_request(manifest_url, method="GET")
        return json.loads(raw.decode("utf-8"))
    except Exception:
        return None


def cmd_publish(args: argparse.Namespace) -> None:
    tarball = Path(args.tarball).resolve()
    if not tarball.is_file():
        raise FileNotFoundError(f"Tarball not found: {tarball}")

    sha256 = compute_sha256(tarball)
    api_v4_url = os.environ["CI_API_V4_URL"]
    project_id = os.environ["CI_PROJECT_ID"]
    job_token = os.environ["CI_JOB_TOKEN"]

    tarball_url = upload_generic_package(
        api_v4_url, project_id, job_token, args.version, tarball
    )

    if args.tag and args.channel in ("preprod", "prod"):
        create_gitlab_release(
            api_v4_url, project_id, job_token, args.tag, tarball_url, tarball.name
        )

    entry: dict = {
        "version": args.version,
        "tarballUrl": tarball_url,
        "sha256": sha256,
        "publishedAt": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }
    if args.commit_sha:
        entry["commitSha"] = args.commit_sha
    if args.tag:
        entry["tag"] = args.tag
    if args.npm_package:
        entry["npmPackage"] = args.npm_package

    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(
        json.dumps({"channel": args.channel, "entry": entry}, indent=2) + "\n",
        encoding="utf-8",
    )
    print(f"Published {args.channel} ({args.version}) -> {tarball_url}")


def cmd_build_pages(args: argparse.Namespace) -> None:
    fragment = json.loads(Path(args.fragment).read_text(encoding="utf-8"))
    existing = fetch_existing_manifest(args.existing_url)
    merged = merge_manifest(existing, fragment["channel"], fragment["entry"])

    public_dir = Path(args.public_dir)
    public_dir.mkdir(parents=True, exist_ok=True)
    (public_dir / "manifest.json").write_text(
        json.dumps(merged, indent=2) + "\n", encoding="utf-8"
    )
    cohorts_src = Path(args.cohorts)
    if cohorts_src.is_file():
        shutil.copy2(cohorts_src, public_dir / "cohorts.json")
    print(f"Built GitLab Pages bundle in {public_dir} (channels: {list(merged['channels'].keys())})")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="ShuhariSpec CI release helper")
    sub = parser.add_subparsers(dest="command", required=True)

    p_ver = sub.add_parser("staging-version")
    p_ver.add_argument("--base", required=True)
    p_ver.add_argument("--sha", required=True)

    p_val = sub.add_parser("validate-tag")
    p_val.add_argument("--tag", required=True)
    p_val.add_argument("--base", required=True)
    p_val.add_argument("--root", default=None)

    p_chk = sub.add_parser("check-manifests")
    p_chk.add_argument("--root", default=".")

    p_pub = sub.add_parser("publish")
    p_pub.add_argument("--channel", required=True, choices=["staging", "preprod", "prod"])
    p_pub.add_argument("--version", required=True)
    p_pub.add_argument("--tarball", required=True)
    p_pub.add_argument("--out", default="dist/channel-manifest.json")
    p_pub.add_argument("--tag", default=None)
    p_pub.add_argument("--commit-sha", default=None)
    p_pub.add_argument("--npm-package", default=None)

    p_pages = sub.add_parser("build-pages")
    p_pages.add_argument("--fragment", default="dist/channel-manifest.json")
    p_pages.add_argument("--cohorts", default="release/cohorts.json")
    p_pages.add_argument("--existing-url", default="")
    p_pages.add_argument("--public-dir", default="public")

    args = parser.parse_args(argv)
    if args.command == "staging-version":
        print(compute_staging_version(args.base, args.sha))
    elif args.command == "validate-tag":
        root = Path(args.root).resolve() if args.root else None
        print(validate_tag_version(args.tag, args.base, repo_root=root))
    elif args.command == "check-manifests":
        print(validate_manifest_sync(Path(args.root).resolve()))
    elif args.command == "publish":
        cmd_publish(args)
    elif args.command == "build-pages":
        cmd_build_pages(args)
    return 0


if __name__ == "__main__":
    sys.exit(main())
