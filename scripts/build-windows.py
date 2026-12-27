#!/usr/bin/env python3
"""构建 Windows 版 AstroBox（NSIS + MSI）并汇总验收产物。"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile


ROOT = Path(__file__).resolve().parent.parent
APP_DIR = ROOT / "src-tauri" / "modules" / "app"
TAURI_CLI = ROOT / "node_modules" / "@tauri-apps" / "cli" / "tauri.js"


def fail(message: str) -> "NoReturn":
    print(f"[build] 错误: {message}", file=sys.stderr)
    raise SystemExit(1)


def resolve_command(name: str) -> str | None:
    return shutil.which(name)


def run_checked(args: list[str], *, cwd: Path | None = None, env: dict[str, str] | None = None) -> str:
    result = subprocess.run(
        args,
        cwd=str(cwd) if cwd else None,
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if result.returncode != 0:
        if result.stdout:
            print(result.stdout)
        fail(f"命令失败: {' '.join(args)}")
    return result.stdout or ""


def run_logged(args: list[str], *, cwd: Path, env: dict[str, str], log_path: Path, shell: bool = False) -> None:
    command: list[str] | str = args
    if shell and os.name == "nt":
        command = subprocess.list2cmdline(args)
    log_path.parent.mkdir(parents=True, exist_ok=True)
    with log_path.open("w", encoding="utf-8", errors="replace") as log:
        process = subprocess.Popen(
            command,
            cwd=str(cwd),
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            shell=shell,
        )
        assert process.stdout is not None
        for line in process.stdout:
            print(line, end="")
            log.write(line)
        code = process.wait()
    if code != 0:
        fail(f"Tauri 构建失败（退出码 {code}），日志见 {log_path}")


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as file:
        for chunk in iter(lambda: file.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser(description="构建 Windows 版 AstroBox")
    parser.add_argument("--output-dir", default="", help="验产输出目录；默认 windows-build-时间戳")
    parser.add_argument("--online", action="store_true", help="允许 Cargo 联网解析依赖")
    parser.add_argument("--skip-install", action="store_true", help="缺少 node_modules 时不执行 pnpm install")
    parser.add_argument("--dry-run", action="store_true", help="只打印构建命令，不实际构建")
    args = parser.parse_args()

    node = resolve_command("node")
    if not node:
        fail("未找到 node，请先安装 Node.js")
    pnpm = resolve_command("pnpm")
    env = os.environ.copy()
    # 上游升级后锁文件包含较新的前端包，关闭 pnpm 的发布冷却校验与自动重装。
    env["pnpm_config_verify_deps_before_run"] = "false"
    env["pnpm_config_minimum_release_age"] = "0"

    if not TAURI_CLI.exists():
        if args.skip_install:
            fail("缺少 Tauri CLI；请先运行 pnpm install")
        if not pnpm:
            fail("缺少 pnpm，无法安装前端依赖")
        print("[build] 安装前端依赖...")
        run_logged(
            [pnpm, "install", "--frozen-lockfile"],
            cwd=ROOT,
            env=env,
            log_path=Path(tempfile.gettempdir()) / "astrobox-build" / "pnpm-install.log",
            shell=os.name == "nt",
        )

    try:
        toolchains = subprocess.run(
            ["rustup", "toolchain", "list"],
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
        )
    except FileNotFoundError:
        fail("未找到 rustup，请先安装 Rust")
    available = toolchains.stdout or ""
    toolchain = next((name for name in ("1.98.1", "1.98.0") if name in available), None)
    if not toolchain:
        fail("未找到 Rust 1.98.x（上游 wasmtime 52 要求 Rust >= 1.98.0），请先执行 rustup toolchain install 1.98.1")

    env["RUSTUP_TOOLCHAIN"] = toolchain
    env["CARGO_NET_OFFLINE"] = "false" if args.online else "true"

    tauri_nsis = Path(env.get("LOCALAPPDATA", "")) / "tauri" / "NSIS"
    if os.name == "nt" and (tauri_nsis / "makensis.exe").exists():
        env["PATH"] = f"{tauri_nsis}{os.pathsep}{env.get('PATH', '')}"
        print(f"[build] 使用 Tauri NSIS: {tauri_nsis}")

    stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    output_dir = Path(args.output_dir).resolve() if args.output_dir else ROOT / f"windows-build-{stamp}"
    log_path = Path(tempfile.gettempdir()) / "astrobox-build" / f"windows-{stamp}.log"
    tauri_args = [node, str(TAURI_CLI), "build", "--bundles", "nsis", "msi"]

    print(f"[build] Rust {toolchain} | 离线={not args.online}")
    print(f"[build] 输出目录: {output_dir}")
    print(f"[build] 日志: {log_path}")
    print(f"[build] 命令: {' '.join(tauri_args)}")
    if args.dry_run:
        return 0

    run_logged(tauri_args, cwd=APP_DIR, env=env, log_path=log_path)

    try:
        config = json.loads((APP_DIR / "tauri.conf.json").read_text(encoding="utf-8"))
        version = str(config["version"])
        product = str(config.get("productName", "AstroBox"))
    except (OSError, ValueError, KeyError) as error:
        fail(f"读取 tauri.conf.json 失败: {error}")

    release = ROOT / "src-tauri" / "target" / "release"
    artifacts = {
        f"{product}_{version}_x64-portable.exe": release / "AstroBox-ng.exe",
        f"{product}_{version}_x64-setup.exe": release / "bundle" / "nsis" / f"{product}_{version}_x64-setup.exe",
        f"{product}_{version}_x64_zh-CN.msi": release / "bundle" / "msi" / f"{product}_{version}_x64_zh-CN.msi",
    }
    missing = [str(path) for path in artifacts.values() if not path.exists()]
    if missing:
        fail("缺少构建产物: " + ", ".join(missing))

    output_dir.mkdir(parents=True, exist_ok=True)
    checksums: list[str] = []
    for name, source in artifacts.items():
        destination = output_dir / name
        shutil.copy2(source, destination)
        checksums.append(f"{sha256_file(destination)}  {destination.name}")
    (output_dir / "SHA256SUMS.txt").write_text("\n".join(checksums) + "\n", encoding="ascii")

    print("\n[build] 完成:")
    for line in checksums:
        print(f"  {line}")
    print(f"[build] 产物目录: {output_dir}")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except KeyboardInterrupt:
        raise SystemExit(130)
