"""Hermetic static and isolated-layout contract tests for Spec 102 (INFRA-01 observability stack)."""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]

DOCKERFILES = (
    ("Dockerfile.metrics", "tools/metrics_exporter.py"),
    ("Dockerfile.dashboard", "tools/operations_dashboard.py"),
    ("Dockerfile.diagnostics", "tools/miner_diagnostics.py"),
)


def _parse_copy_pairs(dockerfile_text: str) -> list[tuple[str, str]]:
    pairs: list[tuple[str, str]] = []
    for raw in dockerfile_text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.upper().startswith("COPY "):
            parts = line.split()
            assert len(parts) == 3, f"Expected simple COPY src dst, got: {line}"
            pairs.append((parts[1], parts[2]))
    return pairs


@pytest.mark.parametrize("dockerfile_name,entrypoint_rel", DOCKERFILES)
def test_dockerfile_copy_sources_exist_and_non_root_user_enforced(dockerfile_name: str, entrypoint_rel: str):
    df = REPO_ROOT / dockerfile_name
    text = df.read_text(encoding="utf-8")

    # Pinned base image and non-root USER
    assert "FROM python:3.12-slim-bookworm" in text
    user_lines = [ln.strip() for ln in text.splitlines() if ln.strip().upper().startswith("USER ")]
    assert user_lines, f"{dockerfile_name} must declare a non-root USER"
    assert not any(ln.split()[1].lower() in ("root", "0") for ln in user_lines)

    # Every COPY source exists in the repository and entrypoint is included
    pairs = _parse_copy_pairs(text)
    assert pairs, f"{dockerfile_name} must COPY runtime files"
    sources = [src for src, _ in pairs]
    assert entrypoint_rel in sources
    for src in sources:
        assert (REPO_ROOT / src).is_file(), f"Missing COPY source in {dockerfile_name}: {src}"


@pytest.mark.parametrize("dockerfile_name,entrypoint_rel", DOCKERFILES)
def test_isolated_container_layout_imports_and_runs_help(tmp_path: Path, dockerfile_name: str, entrypoint_rel: str):
    """Simulate the exact /app directory created by the Dockerfile and verify --help succeeds."""
    app_root = tmp_path / "app"
    app_root.mkdir()
    pairs = _parse_copy_pairs((REPO_ROOT / dockerfile_name).read_text(encoding="utf-8"))
    for src, dst in pairs:
        rel_dst = dst[len("/app/"):] if dst.startswith("/app/") else dst
        target = app_root / rel_dst
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(REPO_ROOT / src, target)

    env = os.environ.copy()
    env.pop("PYTHONPATH", None)
    proc = subprocess.run(
        [sys.executable, str(app_root / entrypoint_rel), "--help"],
        cwd=str(app_root),
        env=env,
        capture_output=True,
        text=True,
        timeout=15,
    )
    assert proc.returncode == 0, f"{entrypoint_rel} failed in isolated layout:\n{proc.stderr}"
    assert "usage:" in proc.stdout.lower()


def test_compose_enforces_loopback_fail_closed_creds_and_internal_exporter():
    compose = (REPO_ROOT / "docker-compose.observability.yml").read_text(encoding="utf-8")

    # Both Prometheus and Grafana must bind strictly to 127.0.0.1
    assert '"127.0.0.1:9090:9090"' in compose
    assert '"127.0.0.1:3000:3000"' in compose
    assert '"3000:3000"' not in compose
    assert '"9090:9090"' not in compose

    # No hardcoded default Grafana credentials
    assert "GF_SECURITY_ADMIN_PASSWORD=admin" not in compose
    assert "GF_SECURITY_ADMIN_USER=admin" not in compose
    assert "GRAFANA_ADMIN_USER:?" in compose
    assert "GRAFANA_ADMIN_PASSWORD:?" in compose

    # Internal network isolates exporter with zero external egress
    assert re.search(r"internal_observability:\s*\n\s*internal:\s*true", compose) is not None
    assert "read_only: true" in compose
    assert "./diagnostics/metrics:/diagnostics/metrics:ro" in compose
