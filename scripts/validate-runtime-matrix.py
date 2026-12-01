#!/usr/bin/env python3
"""Validate the Winlator per-container runtime/graphics compatibility contract."""
from __future__ import annotations

import argparse
import copy
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MATRIX_PATH = ROOT / "config/runtime-matrix.json"
PROFILES_PATH = ROOT / "config/component-profiles.json"
SHA256_RE = re.compile(r"^[0-9a-f]{64}$")


def load_json(path: Path) -> dict:
    try:
        with path.open("r", encoding="utf-8") as handle:
            value = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"cannot read {path}: {exc}") from exc
    if not isinstance(value, dict):
        raise ValueError(f"{path} must contain a JSON object")
    return value


def validate(matrix: dict, profiles: dict) -> list[str]:
    errors: list[str] = []
    modes = matrix.get("execution_modes", {})
    arm = modes.get("arm64ec-fexcore", {})
    x64 = modes.get("x86_64-box64", {})
    gate = matrix.get("deployment_gate", {})
    graphics = matrix.get("graphics", {})
    gpu_policy = graphics.get("gpu_policy", {})

    if matrix.get("schema_version") != 1:
        errors.append("unsupported runtime matrix schema_version")
    if matrix.get("target_android_abi") != "arm64-v8a":
        errors.append("target_android_abi must be arm64-v8a")
    if matrix.get("desired_default_execution_mode") != "arm64ec-fexcore":
        errors.append("desired_default_execution_mode must remain arm64ec-fexcore")

    if arm.get("container_variant") != "bionic":
        errors.append("ARM64EC mode must use a Bionic container")
    if arm.get("host_runtime_abi") != "android-bionic-arm64":
        errors.append("ARM64EC mode must use the Android Bionic host ABI")
    if arm.get("windows_guest_abi") != "arm64ec-x64":
        errors.append("ARM64EC guest ABI metadata is missing")
    if arm.get("box64_allowed") is not False:
        errors.append("Box64 must be disabled for ARM64EC/FEXCore containers")
    translator = arm.get("translator", {})
    if translator.get("name") != "FEXCore":
        errors.append("ARM64EC mode must use FEXCore")
    if translator.get("version") != "2611":
        errors.append("FEXCore version must be pinned to the validated catalog candidate 2611")
    fex_presets = translator.get("presets", [])
    if not all(value in fex_presets for value in ("STABILITY", "COMPATIBILITY", "INTERMEDIATE", "PERFORMANCE", "EXTREME")):
        errors.append("FEXCore preset list must match the real upstream preset IDs")
    if "fexcore-runtime-and-config" not in arm.get("required_runtime_features", []):
        errors.append("ARM64EC mode must require the FEXCore runtime and per-container configuration")

    runtime = arm.get("runtime", {})
    if runtime.get("architecture") != "arm64ec":
        errors.append("Proton runtime must be ARM64EC")
    if runtime.get("family") != "proton":
        errors.append("ARM64EC primary runtime must be a Proton-family build")
    if runtime.get("is_official_valve_proton") is not False:
        errors.append("community Proton derivative must not be labeled as official Valve Proton")
    if not SHA256_RE.fullmatch(str(runtime.get("sha256", ""))):
        errors.append("ARM64EC Proton candidate must carry a valid 64-character SHA-256")
    if runtime.get("release_tag") != "bionic-layers-20261129-v19":
        errors.append("ARM64EC Proton release tag does not match the recorded candidate")

    if x64.get("container_variant") != "glibc":
        errors.append("Box64 compatibility mode must use the glibc container variant")
    if x64.get("host_runtime_abi") != "linux-glibc-x86_64":
        errors.append("Box64 compatibility mode must use the Linux x86_64 glibc ABI")
    if x64.get("translator", {}).get("name") != "Box64":
        errors.append("x86_64 compatibility mode must use Box64")
    box64_presets = x64.get("translator", {}).get("presets", [])
    if not all(value in box64_presets for value in ("STABILITY", "CONSERVATIVE", "INTERMEDIATE", "PERFORMANCE", "EXTREME")):
        errors.append("Box64 preset list must include the actual upstream IDs and integrated EXTREME")
    if x64.get("translator", {}).get("default_preset") != "INTERMEDIATE":
        errors.append("Box64 default preset must remain the project's balanced INTERMEDIATE profile")
    if x64.get("fexcore_allowed") is not False:
        errors.append("FEXCore ARM64EC assets must not be selected for glibc/Box64 containers")

    if gate.get("app_integration_complete") is not False:
        errors.append("Do not mark app integration complete until Bionic launch/prefix integration exists")
    if gate.get("advertise_arm64ec_in_app") is not False:
        errors.append("ARM64EC must remain hidden until the real launcher is integrated")

    mali = gpu_policy.get("mali", {})
    if mali.get("turnip") != "blocked":
        errors.append("Turnip must be blocked for the Mali target")
    if mali.get("default_driver") != "android-vendor-system":
        errors.append("Mali must default to the Android vendor driver, not an Adreno driver")

    for section_name in ("direct3d_9_10_11", "direct3d_12"):
        section = graphics.get(section_name, {})
        candidates = [section.get("preferred", {}), section.get("fallback", {}), section]
        for candidate in candidates:
            if not candidate or not candidate.get("component"):
                continue
            if candidate.get("architecture") != "arm64ec":
                errors.append(f"{section_name}: graphics component must be ARM64EC")
            if candidate.get("translator") != "FEXCore":
                errors.append(f"{section_name}: ARM64EC graphics component must target FEXCore")
            if not candidate.get("enable_only_after"):
                errors.append(f"{section_name}: component must have a runtime capability gate")

    if profiles.get("schema_version") != 1:
        errors.append("unsupported component profile schema_version")
    preset_map = profiles.get("presets", {})
    fex_balanced = preset_map.get("fexcore-balanced", {})
    fex_extreme = preset_map.get("fexcore-extreme", {})
    box_extreme = preset_map.get("box64-extreme", {})
    if fex_balanced.get("translator") != "FEXCore" or fex_balanced.get("container_variant") != "bionic":
        errors.append("FEXCore Balanced must be bound to Bionic containers")
    balanced_settings = fex_balanced.get("settings", {})
    for key in ("FEX_TSOENABLED", "FEX_VECTORTSOENABLED", "FEX_MEMCPYSETTSOENABLED",
                "FEX_HALFBARRIERTSOENABLED", "FEX_X87REDUCEDPRECISION", "FEX_MULTIBLOCK"):
        if key not in balanced_settings:
            errors.append(f"FEXCore Balanced is missing the supported setting {key}")
    if balanced_settings.get("FEX_TSOENABLED") != "1":
        errors.append("FEXCore Balanced must keep TSO enabled")
    if fex_extreme.get("translator") != "FEXCore" or fex_extreme.get("container_variant") != "bionic":
        errors.append("FEXCore Extreme must be bound to Bionic containers")
    if fex_extreme.get("default") is not False or fex_extreme.get("experimental") is not True:
        errors.append("FEXCore Extreme must be opt-in and experimental")
    if fex_extreme.get("requires_explicit_user_selection") is not True:
        errors.append("FEXCore Extreme must require explicit user selection")
    extreme_fex_settings = fex_extreme.get("settings", {})
    for key in ("FEX_TSOENABLED", "FEX_VECTORTSOENABLED", "FEX_MEMCPYSETTSOENABLED",
                "FEX_HALFBARRIERTSOENABLED", "FEX_X87REDUCEDPRECISION", "FEX_MULTIBLOCK",
                "FEX_SMALLTSCSCALE", "FEX_VOLATILEMETADATA"):
        if key not in extreme_fex_settings:
            errors.append(f"FEXCore Extreme is missing the supported setting {key}")
    if extreme_fex_settings.get("FEX_TSOENABLED") != "0":
        errors.append("FEXCore Extreme must be the explicit TSO-disabled profile")
    if box_extreme.get("translator") != "Box64" or box_extreme.get("container_variant") != "glibc":
        errors.append("Box64 Extreme must be bound to glibc containers")
    if box_extreme.get("default") is not False or box_extreme.get("experimental") is not True:
        errors.append("Box64 Extreme must be opt-in and experimental")
    if box_extreme.get("preset_id") != "EXTREME":
        errors.append("Box64 Extreme must use the integrated EXTREME preset identifier")
    if box_extreme.get("settings_source") != "scripts/integrate-extreme-presets.py":
        errors.append("Box64 Extreme must be backed by the real upstream source integration")
    box_extreme_settings = box_extreme.get("settings", {})
    expected_box64 = {
        "BOX64_DYNAREC_SAFEFLAGS": "1",
        "BOX64_DYNAREC_FASTNAN": "1",
        "BOX64_DYNAREC_FASTROUND": "1",
        "BOX64_DYNAREC_X87DOUBLE": "0",
        "BOX64_DYNAREC_BIGBLOCK": "3",
        "BOX64_DYNAREC_STRONGMEM": "0",
        "BOX64_DYNAREC_FORWARD": "1024",
        "BOX64_DYNAREC_CALLRET": "1",
        "BOX64_DYNAREC_WAIT": "1",
        "BOX64_DYNAREC_NATIVEFLAGS": "1",
        "BOX64_DYNAREC_WEAKBARRIER": "2",
        "BOX64_DYNAREC_PAUSE": "1"
    }
    for key, value in expected_box64.items():
        if box_extreme_settings.get(key) != value:
            errors.append(f"Box64 Extreme must define {key}={value}")

    return errors


def self_test(matrix: dict, profiles: dict) -> list[str]:
    errors: list[str] = []
    cases = [
        ("valid contract", matrix, profiles, False),
        ("reject Box64 in ARM64EC", _mutate(matrix, ("execution_modes", "arm64ec-fexcore", "box64_allowed"), True), profiles, True),
        ("reject Turnip on Mali", _mutate(matrix, ("graphics", "gpu_policy", "mali", "turnip"), "enabled"), profiles, True),
        ("reject TSO-disabled Balanced", matrix, _mutate(profiles, ("presets", "fexcore-balanced", "settings", "FEX_TSOENABLED"), "0"), True),
        ("reject nonexperimental Extreme", matrix, _mutate(profiles, ("presets", "fexcore-extreme", "default"), True), True),
    ]
    for label, candidate_matrix, candidate_profiles, should_fail in cases:
        failed = bool(validate(candidate_matrix, candidate_profiles))
        if failed != should_fail:
            errors.append(f"self-test failed: {label}")
    return errors


def _mutate(source: dict, path: tuple[str, ...], value: object) -> dict:
    clone = copy.deepcopy(source)
    cursor = clone
    for key in path[:-1]:
        cursor = cursor[key]
    cursor[path[-1]] = value
    return clone


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--self-test", action="store_true", help="also run negative compatibility tests")
    args = parser.parse_args()
    try:
        matrix = load_json(MATRIX_PATH)
        profiles = load_json(PROFILES_PATH)
    except ValueError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    errors = validate(matrix, profiles)
    if args.self_test:
        errors.extend(self_test(matrix, profiles))
    if errors:
        for error in errors:
            print(f"ERROR: {error}", file=sys.stderr)
        return 1
    print("Runtime matrix and compatibility rules validated.")
    if matrix.get("deployment_gate", {}).get("app_integration_complete") is False:
        print("NOTE: ARM64EC remains gated; this validator does not claim app-level runtime support.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
