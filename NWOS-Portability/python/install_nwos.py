from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from typing import Sequence


INSTALL_MARKER = "nwos-portable.install.json"
INSTALL_NAME = "NWOS Portable"
STARTUP_VALUE_NAME = "NWOSPortable"
MINIMUM_PYTHON = (3, 10)


def default_install_directory() -> Path:
    if os.name == "nt":
        local_app_data = os.environ.get("LOCALAPPDATA")
        if not local_app_data:
            raise RuntimeError("LOCALAPPDATA is not set; cannot choose the per-user install location")
        return Path(local_app_data) / "Programs" / "NWOS-Portable"
    return Path.home() / ".local" / "opt" / "nwos-portable"


def _validate_python() -> None:
    if sys.version_info < MINIMUM_PYTHON:
        raise RuntimeError(
            "NWOS Portable requires Python 3.10 or newer; "
            f"found {sys.version.split()[0]}."
        )


def _write_start_scripts(install_dir: Path) -> None:
    batch = install_dir / "Start-NWOS.bat"
    batch.write_text(
        "@echo off\r\n"
        "setlocal\r\n"
        'set "PYTHONPATH=%~dp0"\r\n'
        'set "NWOS_OPEN_WEB_UI=1"\r\n'
        "where py >nul 2>nul\r\n"
        "if not errorlevel 1 (\r\n"
        "  py -3 -m nwos_portable\r\n"
        "  exit /b %errorlevel%\r\n"
        ")\r\n"
        "python -m nwos_portable\r\n"
        "exit /b %errorlevel%\r\n",
        encoding="ascii",
    )

    if os.name == "nt":
        python_exe = Path(sys.executable).resolve()
        pythonw = python_exe.with_name("pythonw.exe")
        launch_exe = pythonw if pythonw.is_file() else python_exe
        command_line = f'"{launch_exe}" -m nwos_portable'
        escaped_command = command_line.replace('"', '""')
        vbs = install_dir / "Start-NWOS-Hidden.vbs"
        vbs.write_text(
            'Set shell = CreateObject("WScript.Shell")\r\n'
            f'shell.Environment("PROCESS")("PYTHONPATH") = "{str(install_dir).replace(chr(34), chr(34) * 2)}"\r\n'
            'shell.Environment("PROCESS")("NWOS_OPEN_WEB_UI") = "0"\r\n'
            f'shell.Run "{escaped_command}", 0, False\r\n',
            encoding="utf-16",
        )


def install(
    install_dir: Path,
    *,
    enable_autostart: bool = False,
    launch: bool = False,
) -> Path:
    _validate_python()
    if enable_autostart and os.name != "nt":
        raise OSError("Automatic Windows sign-in startup is only supported on Windows")
    source_package = Path(__file__).resolve().parent / "nwos_portable"
    if not (source_package / "__main__.py").is_file():
        raise FileNotFoundError(f"Portable NWOS Python package not found: {source_package}")

    install_dir = install_dir.expanduser().resolve()
    install_dir.mkdir(parents=True, exist_ok=True)
    shutil.copytree(
        source_package,
        install_dir / "nwos_portable",
        dirs_exist_ok=True,
        ignore=shutil.ignore_patterns("__pycache__", "*.pyc"),
    )
    _write_start_scripts(install_dir)
    marker = {
        "name": INSTALL_NAME,
        "version": 1,
        "pythonExecutable": str(Path(sys.executable).resolve()),
    }
    (install_dir / INSTALL_MARKER).write_text(
        json.dumps(marker, indent=2),
        encoding="utf-8",
    )

    if enable_autostart:
        enable_user_autostart(install_dir)
    if launch:
        subprocess.Popen(
            [sys.executable, "-m", "nwos_portable"],
            cwd=install_dir,
            env={
                **os.environ,
                "PYTHONPATH": str(install_dir),
                "NWOS_OPEN_WEB_UI": "1",
            },
            creationflags=subprocess.CREATE_NEW_CONSOLE if os.name == "nt" else 0,
            close_fds=os.name != "nt",
        )
    return install_dir


def enable_user_autostart(install_dir: Path) -> None:
    if os.name != "nt":
        raise OSError("Automatic Windows sign-in startup is only supported on Windows")
    import winreg

    script = install_dir / "Start-NWOS-Hidden.vbs"
    if not script.is_file():
        raise FileNotFoundError(f"NWOS startup script not found: {script}")
    value = f'"{Path(os.environ["WINDIR"]) / "System32" / "wscript.exe"}" "{script}"'
    key_path = r"Software\Microsoft\Windows\CurrentVersion\Run"
    with winreg.CreateKeyEx(
        winreg.HKEY_CURRENT_USER,
        key_path,
        0,
        winreg.KEY_SET_VALUE,
    ) as key:
        winreg.SetValueEx(key, STARTUP_VALUE_NAME, 0, winreg.REG_SZ, value)


def uninstall(install_dir: Path) -> None:
    install_dir = install_dir.expanduser().resolve()
    marker_path = install_dir / INSTALL_MARKER
    try:
        marker = json.loads(marker_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise RuntimeError(
            f"Refusing to remove directory without a valid NWOS Portable install marker: {install_dir}"
        ) from exc
    if marker.get("name") != INSTALL_NAME or marker.get("version") != 1:
        raise RuntimeError(f"Refusing to remove unrecognized NWOS installation: {install_dir}")
    if os.name == "nt":
        remove_user_autostart(install_dir)
    shutil.rmtree(install_dir)


def remove_user_autostart(install_dir: Path) -> None:
    if os.name != "nt":
        return
    import winreg

    key_path = r"Software\Microsoft\Windows\CurrentVersion\Run"
    try:
        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER,
            key_path,
            0,
            winreg.KEY_QUERY_VALUE | winreg.KEY_SET_VALUE,
        ) as key:
            current_value, _ = winreg.QueryValueEx(key, STARTUP_VALUE_NAME)
            expected_script = str((install_dir / "Start-NWOS-Hidden.vbs").resolve())
            if expected_script.casefold() not in current_value.casefold():
                raise RuntimeError(
                    "The NWOS startup registry entry was changed; refusing to remove it."
                )
            winreg.DeleteValue(key, STARTUP_VALUE_NAME)
    except FileNotFoundError:
        return


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Install or uninstall the .NET-free NWOS Portable Python core."
    )
    parser.add_argument(
        "--install-dir",
        type=Path,
        default=None,
        help="Per-user install directory (default: platform-specific NWOS Portable folder).",
    )
    parser.add_argument(
        "--autostart",
        action="store_true",
        help="Start the Python core hidden at the next Windows sign-in.",
    )
    parser.add_argument(
        "--launch",
        action="store_true",
        help="Start the Python core in a separate process after installation.",
    )
    parser.add_argument(
        "--uninstall",
        action="store_true",
        help="Remove this marked NWOS Portable install without deleting user data.",
    )
    args = parser.parse_args(argv)
    install_dir = args.install_dir or default_install_directory()

    try:
        if args.uninstall:
            uninstall(install_dir)
            print(f"NWOS Portable removed from {install_dir}")
        else:
            installed = install(
                install_dir,
                enable_autostart=args.autostart,
                launch=args.launch,
            )
            print(f"NWOS Portable Python core installed to {installed}")
            print(f"Start it with: {installed / 'Start-NWOS.bat'}")
            print("No .NET runtime or SDK is used by this installer or portable core.")
    except (OSError, RuntimeError, FileNotFoundError) as exc:
        print(f"NWOS Portable setup failed: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
