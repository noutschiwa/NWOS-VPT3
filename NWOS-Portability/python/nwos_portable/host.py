from __future__ import annotations

import asyncio
from datetime import datetime, timezone
import json
import logging
import os
import platform
from pathlib import Path
import webbrowser

from .cardinal import EXTERNAL_CALLER_IDENTITY, ModuleRegistry, TaskRouter
from .contracts import ModuleMessage, PermissionScope
from .ipc import CardinalIpcServer, external_caller_scopes
from .alice import ALICE_MODULE_ID, AliceSystemCheck
from .web_ui import CardinalWebUi
from .widgets import MODULE_ID as WIDGETS_MODULE_ID, WidgetsModule


PORTABLE_MODULE_ID = "nwos.portable"
STATUS_MESSAGE_TYPE = "portable.status"


def create_host(
    *,
    auth_secret: bytes | None = None,
    logger: logging.Logger | None = None,
    watched_directory: str | os.PathLike[str] | None = None,
    state_directory: str | os.PathLike[str] | None = None,
) -> CardinalIpcServer:
    registry = ModuleRegistry()
    effective_watched_directory = (
        watched_directory
        if watched_directory is not None
        else os.environ.get("NWOS_ALICE_WATCHED_DIRECTORY")
    )
    effective_state_directory = (
        state_directory
        if state_directory is not None
        else Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "NWOS"
    )
    alice = AliceSystemCheck(
        watched_directory=effective_watched_directory,
        state_directory=effective_state_directory,
        logger=logger,
    )
    widgets = WidgetsModule(effective_state_directory)

    def capture_status() -> dict[str, object]:
        return {
            "ready": True,
            "runtime": "python",
            "pythonVersion": platform.python_version(),
            "operatingSystem": platform.platform(),
            "architecture": platform.machine(),
            "processorCount": os.cpu_count(),
            "capturedAt": datetime.now(timezone.utc).isoformat(),
        }

    async def handle_status(message: ModuleMessage) -> ModuleMessage:
        return ModuleMessage.create(
            PORTABLE_MODULE_ID,
            message.source_module_id,
            f"{message.message_type}.result",
            json.dumps(capture_status(), separators=(",", ":")),
            PermissionScope.NONE,
        )

    registry.register(PORTABLE_MODULE_ID, handle_status, PermissionScope.NONE)
    registry.register(ALICE_MODULE_ID, alice.handle_message, PermissionScope.FILE_SYSTEM_READ)
    registry.register(WIDGETS_MODULE_ID, widgets.handle_message, PermissionScope.NONE)
    registry.grant_external_scope(
        EXTERNAL_CALLER_IDENTITY,
        external_caller_scopes(api_key_configured=False) | PermissionScope.FILE_SYSTEM_READ,
    )
    server = CardinalIpcServer(TaskRouter(registry, logger), auth_secret, logger)
    server.shutdown_event = asyncio.Event()
    server.web_ui = CardinalWebUi(
        alice,
        capture_status(),
        logger,
        on_shutdown=server.shutdown_event.set,
    )
    return server


async def run_host() -> None:
    log_directory = Path(
        os.environ.get(
            "LOCALAPPDATA",
            str(Path.home() / ".local" / "share"),
        )
    ) / "NWOS"
    log_directory.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        handlers=[logging.FileHandler(log_directory / "nwos-portable.log", encoding="utf-8")],
    )
    logger = logging.getLogger("nwos.portable.host")
    server = create_host(
        logger=logger,
    )
    install_directory = os.environ.get("NWOS_PORTABLE_INSTALL_DIR")
    pid_file = Path(install_directory) / ".nwos-portable.pid" if install_directory else None
    process_id = os.getpid()
    try:
        if pid_file is not None:
            pid_file.write_text(str(process_id), encoding="ascii")
        await server.start()
        await server.web_ui.start()
        if os.environ.get("NWOS_ENABLE_WINDOWS_NAMED_PIPE") == "1":
            await server.start_named_pipe()
        host, port = server.address
        logger.info(
            "NWOS portable Python core is ready at %s:%d (Ctrl+C to stop).",
            host,
            port,
        )
        ui_host, ui_port = server.web_ui.address
        ui_url = f"http://{ui_host}:{ui_port}/"
        logger.info("NWOS responsive local web UI available at %s.", ui_url)
        if os.environ.get("NWOS_OPEN_WEB_UI", "1") == "1":
            try:
                webbrowser.open(ui_url, new=1)
            except Exception:
                logger.warning(
                    "Could not open a browser automatically; open %s manually.",
                    ui_url,
                    exc_info=True,
                )
        await server.shutdown_event.wait()
    finally:
        await server.web_ui.close()
        await server.close()
        if pid_file is not None:
            try:
                if pid_file.read_text(encoding="ascii").strip() == str(process_id):
                    pid_file.unlink()
            except FileNotFoundError:
                pass


def main() -> None:
    try:
        asyncio.run(run_host())
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
