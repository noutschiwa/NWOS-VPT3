from __future__ import annotations

import asyncio
from dataclasses import dataclass
import logging
from typing import Awaitable, Callable

from .contracts import ModuleMessage, ModuleMessageOutcome, ModuleMessageResult, PermissionScope


EXTERNAL_CALLER_IDENTITY = "NWOS.ExternalCaller"
MessageHandler = Callable[[ModuleMessage], Awaitable[ModuleMessage | None]]


@dataclass(frozen=True, slots=True)
class PermissionDecision:
    allowed: bool
    reason: str
    requires_user_confirmation: bool = False


class ModuleRegistry:
    """Stores active handlers and grants assigned by the host configuration."""

    def __init__(self) -> None:
        self._handlers: dict[str, MessageHandler] = {}
        self._granted_scopes: dict[str, PermissionScope] = {}

    def register(
        self,
        module_id: str,
        handler: MessageHandler,
        granted_scopes: PermissionScope = PermissionScope.NONE,
    ) -> None:
        if not isinstance(module_id, str) or not module_id.strip():
            raise ValueError("module_id must not be empty")
        if module_id in self._handlers:
            raise ValueError(f"module {module_id!r} is already registered")
        if not callable(handler):
            raise TypeError("handler must be callable")
        if not isinstance(granted_scopes, PermissionScope):
            raise TypeError("granted_scopes must be a PermissionScope")
        self._handlers[module_id] = handler
        self._granted_scopes[module_id] = granted_scopes

    def grant_external_scope(self, identity_id: str, scope: PermissionScope) -> None:
        if not isinstance(identity_id, str) or not identity_id.strip():
            raise ValueError("identity_id must not be empty")
        if not isinstance(scope, PermissionScope):
            raise TypeError("scope must be a PermissionScope")
        self._granted_scopes[identity_id] = scope

    def get_handler(self, module_id: str) -> MessageHandler | None:
        return self._handlers.get(module_id)

    def get_granted_scopes(self, identity_id: str) -> PermissionScope:
        return self._granted_scopes.get(identity_id, PermissionScope.NONE)

    def unregister(self, module_id: str) -> None:
        self._handlers.pop(module_id, None)
        self._granted_scopes.pop(module_id, None)


class TaskRouter:
    """Checks message scopes before dispatching to a registered module."""

    _MODULES_DENIED_GENERAL_NETWORK = frozenset({"nwos.marc"})
    _MINIMUM_SCOPES = {
        "alya.chat": PermissionScope.NETWORK_GENERAL,
        "alice.chat": PermissionScope.NETWORK_GENERAL,
        "cardinal.chat": PermissionScope.NONE,
        "icon.toggleVisibility": PermissionScope.FILE_SYSTEM_WRITE,
        "box.create": PermissionScope.FILE_SYSTEM_WRITE,
        "box.addItem": PermissionScope.FILE_SYSTEM_WRITE,
        "search.rebuildIndex": PermissionScope.FILE_SYSTEM_WRITE,
        "icon.listStates": PermissionScope.FILE_SYSTEM_READ,
        "box.list": PermissionScope.FILE_SYSTEM_READ,
        "box.search": PermissionScope.FILE_SYSTEM_READ,
        "search.global": PermissionScope.FILE_SYSTEM_READ,
        "alice.systemCheck": PermissionScope.FILE_SYSTEM_READ,
        "alice.getRecentEvents": PermissionScope.FILE_SYSTEM_READ,
        "alice.listQuarantined": PermissionScope.FILE_SYSTEM_READ,
        "marc.chat": PermissionScope.NETWORK_GENERAL,
        "widget.create": PermissionScope.FILE_SYSTEM_WRITE,
        "widget.move": PermissionScope.FILE_SYSTEM_WRITE,
        "widget.resize": PermissionScope.FILE_SYSTEM_WRITE,
        "widget.setEnabled": PermissionScope.FILE_SYSTEM_WRITE,
        "widget.remove": PermissionScope.FILE_SYSTEM_WRITE,
        "widget.list": PermissionScope.FILE_SYSTEM_READ,
        "widget.listTypes": PermissionScope.FILE_SYSTEM_READ,
        "widget.render": PermissionScope.FILE_SYSTEM_READ,
        "alice.quarantine": PermissionScope.SYSTEM_CHANGE,
        "alice.restore": PermissionScope.SYSTEM_CHANGE,
        "marc.createFolder": PermissionScope.FILE_SYSTEM_WRITE,
        "marc.renameFile": PermissionScope.FILE_SYSTEM_WRITE,
        "marc.organizeFolder": PermissionScope.FILE_SYSTEM_WRITE,
        "marc.launchApp": PermissionScope.PROCESS_CONTROL,
        "marc.closeApp": PermissionScope.PROCESS_CONTROL,
        "systemcenter.closeProcess": PermissionScope.PROCESS_CONTROL,
        "systemcenter.setAutostartEnabled": PermissionScope.SYSTEM_CHANGE,
        "systemcenter.cleanTemp": PermissionScope.FILE_SYSTEM_WRITE,
        "systemcenter.optimize": PermissionScope.FILE_SYSTEM_WRITE,
    }

    def __init__(self, registry: ModuleRegistry, logger: logging.Logger | None = None) -> None:
        self._registry = registry
        self._logger = logger or logging.getLogger(__name__)
        self._module_locks: dict[str, asyncio.Lock] = {}

    async def route(self, message: ModuleMessage) -> ModuleMessageResult:
        required_scope = message.required_scope | self._MINIMUM_SCOPES.get(
            message.message_type, PermissionScope.NONE
        )
        decision = self._evaluate(message, required_scope)
        if not decision.allowed:
            self._log_decision(message, required_scope, decision)
            return ModuleMessageResult(ModuleMessageOutcome.DENIED, None, decision.reason)
        if decision.requires_user_confirmation:
            self._log_decision(message, required_scope, decision)
            return ModuleMessageResult(
                ModuleMessageOutcome.PENDING_USER_CONFIRMATION,
                None,
                "Wartet auf Nutzerbestätigung.",
            )

        handler = self._registry.get_handler(message.target_module_id)
        if handler is None:
            reason = f"Zielmodul '{message.target_module_id}' ist nicht aktiv."
            self._logger.warning(
                "Target module %s for message %s is not registered or active.",
                message.target_module_id,
                message.message_id,
            )
            return ModuleMessageResult(ModuleMessageOutcome.DENIED, None, reason)

        lock = self._module_locks.setdefault(message.target_module_id, asyncio.Lock())
        try:
            async with lock:
                response = await handler(message)
            return ModuleMessageResult(ModuleMessageOutcome.DELIVERED, response, None)
        except Exception as exc:
            self._logger.exception(
                "Module %s failed to handle message %s.",
                message.target_module_id,
                message.message_id,
            )
            return ModuleMessageResult(ModuleMessageOutcome.MODULE_FAILURE, None, str(exc))

    def _evaluate(
        self,
        message: ModuleMessage,
        required_scope: PermissionScope,
    ) -> PermissionDecision:
        granted = self._registry.get_granted_scopes(message.source_module_id)
        if (
            message.source_module_id in self._MODULES_DENIED_GENERAL_NETWORK
            and required_scope & PermissionScope.NETWORK_GENERAL
        ):
            return PermissionDecision(
                False,
                f"Modul '{message.source_module_id}' darf keinen allgemeinen Netzwerkzugriff durchführen.",
            )
        if granted & required_scope != required_scope:
            return PermissionDecision(
                False,
                f"Modul '{message.source_module_id}' besitzt den Scope "
                f"'{self._format_scope(required_scope)}' nicht.",
            )
        requires_confirmation = bool(
            required_scope & (PermissionScope.SYSTEM_CHANGE | PermissionScope.PROCESS_CONTROL)
        )
        return PermissionDecision(True, "Scope vorhanden.", requires_confirmation)

    @staticmethod
    def _format_scope(scope: PermissionScope) -> str:
        if scope == PermissionScope.NONE:
            return "NONE"
        return "|".join(
            member.name for member in PermissionScope if member and scope & member
        )

    def _log_decision(
        self,
        message: ModuleMessage,
        required_scope: PermissionScope,
        decision: PermissionDecision,
    ) -> None:
        self._logger.info(
            "Permission %s for %s -> %s (%s, scope=%s): %s",
            "GRANTED" if decision.allowed else "DENIED",
            message.source_module_id,
            message.target_module_id,
            message.message_type,
            required_scope,
            decision.reason,
        )
