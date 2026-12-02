#!/usr/bin/env python3
"""Download and inspect pinned WCP candidates without installing them."""
from __future__ import annotations
import hashlib, io, json, subprocess, tarfile, tempfile, urllib.request
from pathlib import Path, PurePosixPath

ROOT = Path(__file__).resolve().parents[1]
INVENTORY = json.loads((ROOT / "porting/component-candidates.json").read_text())
MAX_ARCHIVE_BYTES = 32 * 1024 * 1024
MAX_EXPANDED_BYTES = 64 * 1024 * 1024

def fail(message: str) -> None:
    raise SystemExit("ERROR: " + message)

def validate_member_name(name: str) -> str:
    # WCP tarballs commonly store root entries as "./profile.json" and
    # "./system32/....". Normalize that harmless prefix, but reject traversal.
    if not isinstance(name, str) or not name or name.startswith("/"):
        fail(f"unsafe archive member path: {name!r}")
    raw_parts = name.split("/")
    if any(part == ".." for part in raw_parts):
        fail(f"unsafe archive member path: {name!r}")
    path = PurePosixPath(name)
    if path.is_absolute():
        fail(f"unsafe archive member path: {name!r}")
    normalized = path.as_posix()
    if normalized in ("", "./"):
        return "."
    return normalized

def inspect(candidate: dict) -> None:
    url = candidate.get("download_url", "")
    expected_digest = candidate.get("sha256", "")
    expected_size = int(candidate.get("size_bytes", 0))
    if not url.startswith("https://github.com/") or len(expected_digest) != 64:
        fail("candidate URL or SHA-256 is malformed")
    request = urllib.request.Request(url, headers={"User-Agent": "NativeLike-WCP-Validator/1.0"})
    with urllib.request.urlopen(request, timeout=60) as response:
        data = response.read(MAX_ARCHIVE_BYTES + 1)
    if len(data) > MAX_ARCHIVE_BYTES or len(data) != expected_size:
        fail(f"{candidate['name']}: archive size mismatch or exceeds cap")
    digest = hashlib.sha256(data).hexdigest()
    if digest.lower() != expected_digest.lower():
        fail(f"{candidate['name']}: SHA-256 mismatch")
    with tempfile.NamedTemporaryFile(suffix=".wcp") as archive_file:
        archive_file.write(data)
        archive_file.flush()
        proc = subprocess.run(["zstd", "-q", "-d", "-c", archive_file.name],
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False)
    if proc.returncode != 0:
        fail(f"{candidate['name']}: invalid Zstandard stream")
    if len(proc.stdout) > MAX_EXPANDED_BYTES:
        fail(f"{candidate['name']}: expanded archive exceeds cap")
    try:
        with tarfile.open(fileobj=io.BytesIO(proc.stdout), mode="r:") as archive:
            members = archive.getmembers()
            members_by_name = {}
            total = 0
            for member in members:
                normalized_name = validate_member_name(member.name)
                if member.issym() or member.islnk() or not (member.isfile() or member.isdir()):
                    fail(f"{candidate['name']}: unsupported link/special member {member.name!r}")
                if normalized_name in members_by_name:
                    fail(f"{candidate['name']}: duplicate normalized archive path {normalized_name!r}")
                total += max(0, member.size)
                members_by_name[normalized_name] = member
            if total > MAX_EXPANDED_BYTES:
                fail(f"{candidate['name']}: declared expanded size exceeds cap")
            profile_member = members_by_name.get("profile.json")
            if profile_member is None or not profile_member.isfile():
                fail(f"{candidate['name']}: root profile.json missing")
            profile_file = archive.extractfile(profile_member)
            if profile_file is None:
                fail(f"{candidate['name']}: unable to read profile.json")
            profile = json.loads(profile_file.read().decode("utf-8"))
    except (tarfile.TarError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        fail(f"{candidate['name']}: invalid WCP profile/archive: {exc}")
    if profile.get("type") != candidate["type"]:
        fail(f"{candidate['name']}: profile type mismatch")
    files = profile.get("files")
    if not isinstance(files, list) or not files:
        fail(f"{candidate['name']}: profile file mapping missing")
    mapped = set()
    for entry in files:
        if not isinstance(entry, dict):
            fail(f"{candidate['name']}: invalid file mapping")
        source, target = entry.get("source", ""), entry.get("target", "")
        normalized_source = validate_member_name(source)
        if not isinstance(target, str) or not (target.startswith("$" + "{system32}/") or target.startswith("$" + "{syswow64}/")):
            fail(f"{candidate['name']}: unexpected target mapping {target!r}")
        source_member = members_by_name.get(normalized_source)
        if source_member is None or not source_member.isfile():
            fail(f"{candidate['name']}: mapped source missing or not a file: {source}")
        mapped.add(normalized_source)
    if candidate["type"] == "FEXCore":
        required = {"system32/libarm64ecfex.dll", "system32/libwow64fex.dll"}
        if any(name not in members_by_name or not members_by_name[name].isfile() for name in required) or not required.issubset(mapped):
            fail(f"{candidate['name']}: required FEX DLLs missing or unmapped")
    print(f"PASS {candidate['name']}: sha256={digest}, type={profile['type']}, version={profile.get('versionName', '?')}, members={len(members)}")

for component in INVENTORY.get("components", []):
    if component.get("type") not in ("FEXCore", "WOWBox64"):
        fail("unsupported component type")
    inspect(component)
print("WCP validation passed; packages were not installed or enabled in the APK.")
