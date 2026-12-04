"""Install the Windows release and register its local STDIO server in Codex."""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import tempfile
import tomllib
from pathlib import Path


VERSION = "v1.2"
ROOT = Path(__file__).resolve().parents[1]
SERVER = "huawei-exercise"
BEGIN = "# BEGIN Huawei Exercise MCP installer"
END = "# END Huawei Exercise MCP installer"


def updated_config(text: str, install_dir: Path) -> str:
    entry = {
        "command": str(install_dir / ".venv" / "Scripts" / "python.exe"),
        "args": ["-m", "src.huawei_health_mcp.server"],
        "cwd": str(install_dir),
        "tool_timeout_sec": 300,
    }
    original = tomllib.loads(text)
    existing = original.get("mcp_servers", {}).get(SERVER)
    if existing == entry:
        return text

    base = text
    if BEGIN in text or END in text:
        before, begin, rest = text.partition(BEGIN + "\n")
        managed, end, after = rest.partition(END + "\n")
        if not begin or not end or tomllib.loads(managed) != {"mcp_servers": {SERVER: existing}}:
            raise ValueError("Review the existing Huawei Exercise MCP section in Codex config.toml.")
        base = before + after
    elif existing is not None:
        raise ValueError("A manually configured huawei-exercise already exists. Rename its entry in Codex config.toml before installing.")

    block = [BEGIN, f"[mcp_servers.{SERVER}]"]
    block.extend(f"{key} = {json.dumps(value, ensure_ascii=False)}" for key, value in entry.items())
    result = f"{base.rstrip()}\n\n" if base.strip() else ""
    result += "\n".join([*block, END, ""])
    expected = tomllib.loads(base)
    expected.setdefault("mcp_servers", {})[SERVER] = entry
    if tomllib.loads(result) != expected:
        raise ValueError("The new configuration would affect other Codex settings.")
    return result


def write_config(path: Path, original: str, updated: str) -> None:
    if updated == original:
        return
    current = path.read_text(encoding="utf-8") if path.exists() else ""
    if current != original:
        raise RuntimeError("Codex config.toml changed during installation. Run Install.cmd again.")
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", newline="\n", dir=path.parent, delete=False) as file:
        temporary = Path(file.name)
        file.write(updated)
    try:
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


def install_files(destination: Path) -> Path:
    uv = ROOT / "vendor" / "uv.exe"
    python = destination / ".venv" / "Scripts" / "python.exe"
    ready = destination / ".installed"
    if ready.is_file() and python.is_file():
        return python
    if not uv.is_file():
        raise FileNotFoundError("Extract the Windows Release ZIP before starting Install.cmd.")

    destination.mkdir(parents=True, exist_ok=True)
    shutil.copytree(ROOT / "src", destination / "src", dirs_exist_ok=True, ignore=shutil.ignore_patterns("__pycache__"))
    scripts = destination / "scripts"
    scripts.mkdir(exist_ok=True)
    for filename in ("auth_login.py", "auth_status.py", "mcp_smoke.py"):
        shutil.copy2(ROOT / "scripts" / filename, scripts / filename)
    shutil.copy2(ROOT / "SignIn.cmd", destination / "SignIn.cmd")
    if not python.is_file():
        subprocess.run([uv, "--no-config", "venv", "--managed-python", "--python", "3.12", destination / ".venv"], check=True)
    subprocess.run(
        [uv, "--no-config", "pip", "install", "--python", python, "--only-binary", ":all:", "-r", ROOT / "requirements-release.txt"],
        check=True,
    )
    subprocess.run([python, "-m", "scripts.mcp_smoke"], cwd=destination, check=True)
    ready.write_text(VERSION, encoding="utf-8")
    return python


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--no-pause", action="store_true", help="Run Install.cmd without its final pause.")
    parser.add_argument("--no-login", action="store_true", help="Register the MCP and defer Huawei sign-in.")
    parser.add_argument("--install-root", type=Path)
    parser.add_argument("--codex-home", type=Path)
    args = parser.parse_args()

    local_root = args.install_root or Path(os.environ["LOCALAPPDATA"]) / "HuaweiExerciseMCP"
    destination = local_root.resolve() / VERSION
    codex_home = args.codex_home or Path(os.environ.get("CODEX_HOME", Path.home() / ".codex"))
    config = codex_home / "config.toml"
    try:
        original = config.read_text(encoding="utf-8") if config.exists() else ""
        updated = updated_config(original, destination)
        python = install_files(destination)
        write_config(config, original, updated)
    except (OSError, ValueError, RuntimeError, subprocess.CalledProcessError) as error:
        print(f"Installation failed: {error}", flush=True)
        return 1

    print(f"MCP registered in {config}. Restart Codex to load it.", flush=True)
    if not args.no_login:
        status = subprocess.run([python, "-m", "scripts.auth_status"], cwd=destination, stdout=subprocess.DEVNULL)
        if status.returncode != 0:
            subprocess.run([python, "-m", "scripts.auth_login"], cwd=destination)
    print(f"For Huawei sign-in or renewal, run {destination / 'SignIn.cmd'}.", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
