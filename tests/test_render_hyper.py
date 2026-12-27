"""تست‌های پل HyperFrames — به‌ویژه resolve اجرایی سازگار با ویندوز.

پیش‌زمینه: npm در ویندوز کنار اسکریپت شِ بدون پسوند، «hyperframes.cmd» هم
می‌سازد و اجرای مستقیم اسکریپت شِ با CreateProcess ممکن نیست (WinError 193).
برای همین hf_command باید روی ویندوز «node + فایل JS اصلی» را برگرداند.
"""
from __future__ import annotations

import json
import os

import pytest

from moshengarfi import render_hyper

QUIET = lambda *a, **k: None  # noqa: E731


@pytest.fixture()
def hf_home(tmp_path, monkeypatch):
    """پوشه‌ی کش جعلی با درخت نصب npm شبیه‌سازی‌شده."""
    home = tmp_path / "cache"
    root = home / "hf-node"
    bin_dir = root / "node_modules" / ".bin"
    bin_dir.mkdir(parents=True)
    pkg_dir = root / "node_modules" / "hyperframes"
    pkg_dir.mkdir(parents=True)
    (bin_dir / "hyperframes").write_text("#!/bin/sh\n", encoding="utf-8")
    (pkg_dir / "package.json").write_text(
        json.dumps({"name": "hyperframes", "bin": {"hyperframes": "dist/cli.js"}}),
        encoding="utf-8",
    )
    (pkg_dir / "dist").mkdir()
    (pkg_dir / "dist" / "cli.js").write_text("// cli\n", encoding="utf-8")
    monkeypatch.setattr(render_hyper, "home_dir", lambda: home)
    return home


def test_command_posix_uses_bin_script(hf_home):
    cmd = render_hyper.hf_command(QUIET)
    assert cmd == [str(hf_home / "hf-node" / "node_modules" / ".bin" / "hyperframes")]


def test_command_windows_runs_node_with_js_entry(hf_home, monkeypatch):
    monkeypatch.setattr(os, "name", "nt")
    monkeypatch.setattr(render_hyper, "which", lambda name: "/fake/node.exe" if name == "node" else None)
    cmd = render_hyper.hf_command(QUIET)
    assert cmd[0] == "/fake/node.exe"
    assert cmd[1].endswith("cli.js")
    assert "node_modules" in cmd[1] and "hyperframes" in cmd[1]


def test_command_windows_string_bin_field(hf_home, monkeypatch):
    """وقتی bin یک رشته است (نه دیکشنری) هم باید JS پیدا شود."""
    (hf_home / "hf-node" / "node_modules" / "hyperframes" / "package.json").write_text(
        json.dumps({"name": "hyperframes", "bin": "./cli.js"}), encoding="utf-8"
    )
    (hf_home / "hf-node" / "node_modules" / "hyperframes" / "cli.js").write_text("//\n", encoding="utf-8")
    monkeypatch.setattr(os, "name", "nt")
    monkeypatch.setattr(render_hyper, "which", lambda name: "/fake/node.exe" if name == "node" else None)
    cmd = render_hyper.hf_command(QUIET)
    assert cmd == ["/fake/node.exe", str(hf_home / "hf-node" / "node_modules" / "hyperframes" / "cli.js")]


def test_command_windows_falls_back_to_cmd_wrapper(hf_home, monkeypatch):
    """بدون package.json خواندنی/JS نامعتبر ← همان .cmd کنار اسکریپت."""
    (hf_home / "hf-node" / "node_modules" / ".bin" / "hyperframes.cmd").write_text(
        "@echo off\r\n", encoding="utf-8"
    )
    monkeypatch.setattr(os, "name", "nt")
    monkeypatch.setattr(render_hyper, "which", lambda name: None)
    cmd = render_hyper.hf_command(QUIET)
    assert cmd == [str(hf_home / "hf-node" / "node_modules" / ".bin" / "hyperframes.cmd")]


def test_command_windows_broken_pkg_json_still_resolves(hf_home, monkeypatch):
    """package.json خراب نباید کل مسیر را بشکند؛ به .cmd می‌رسیم."""
    (hf_home / "hf-node" / "node_modules" / ".bin" / "hyperframes.cmd").write_text(
        "@echo off\r\n", encoding="utf-8"
    )
    (hf_home / "hf-node" / "node_modules" / "hyperframes" / "package.json").write_text(
        "{not json", encoding="utf-8"
    )
    monkeypatch.setattr(os, "name", "nt")
    monkeypatch.setattr(render_hyper, "which", lambda name: None)
    cmd = render_hyper.hf_command(QUIET)
    assert cmd == [str(hf_home / "hf-node" / "node_modules" / ".bin" / "hyperframes.cmd")]


def test_ensure_hyperframes_returns_path(hf_home):
    p = render_hyper.ensure_hyperframes(QUIET)
    assert p.is_file()
    assert p.name == "hyperframes"


def test_override_env_is_respected(tmp_path, monkeypatch):
    fake_bin = tmp_path / "my-hf.cmd"
    fake_bin.write_text("@echo off\r\n", encoding="utf-8")
    monkeypatch.setenv("MOSHENGARFI_HF_BIN", str(fake_bin))
    assert render_hyper.hf_command(QUIET) == [str(fake_bin)]


def test_override_env_missing_file_raises(tmp_path, monkeypatch):
    monkeypatch.setenv("MOSHENGARFI_HF_BIN", str(tmp_path / "nope.cmd"))
    with pytest.raises(render_hyper.HyperframesError):
        render_hyper.hf_command(QUIET)
