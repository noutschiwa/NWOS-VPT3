from __future__ import annotations

import asyncio
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import urllib.error
import urllib.request
from typing import Any, Awaitable, Callable, Protocol
from uuid import uuid4

from .contracts import (
    ModuleMessage,
    ModuleMessageOutcome,
    ModuleMessageResult,
    PermissionScope,
)
from .json_storage import write_json_atomic


MODULE_ID = "nwos.alya"
_SYSTEM_PROMPT = (
    "Du bist Alya, die hilfreiche Benutzerkontakt-KI von NWOS. Antworte auf "
    "Deutsch, freundlich und klar. Du hast keinen Zugriff auf den Computer und "
    "kannst keine Aktionen ausführen. Behaupte niemals, Systemeinstellungen "
    "geändert oder Befehle ausgeführt zu haben."
)
_MAX_MESSAGE_LENGTH = 4_000
_MAX_CONVERSATION_LENGTH = 16_000
_MAX_RESPONSE_BYTES = 1_048_576
_VALID_TONES = {"sachlich": "Sachlich", "freundlich": "Freundlich"}


class ChatCompleter(Protocol):
    async def complete(self, system_prompt: str, messages: list[dict[str, str]]) -> str: ...


CardinalMessenger = Callable[[ModuleMessage], Awaitable[ModuleMessageResult]]


class OpenAiChatClient:
    """OpenAI-compatible NWOS chat client using only Python's standard library."""

    def __init__(
        self,
        api_key: str | None = None,
        model: str | None = None,
        timeout: float = 90.0,
    ) -> None:
        self._api_key = (
            os.environ.get("OPENAI_API_KEY", "").strip()
            if api_key is None
            else api_key.strip()
        )
        configured_model = (
            os.environ.get("OPENAI_MODEL", "").strip()
            if model is None
            else model.strip()
        )
        self._model = configured_model or "gpt-4o-mini"
        if timeout <= 0:
            raise ValueError("timeout must be positive")
        self._timeout = timeout

    async def complete(self, system_prompt: str, messages: list[dict[str, str]]) -> str:
        if not self._api_key:
            raise RuntimeError(
                "OpenAI ist nicht konfiguriert. Setze OPENAI_API_KEY als "
                "Benutzer- oder Systemumgebungsvariable und starte NWOS neu."
            )
        if not messages or len(messages) > 20:
            raise ValueError("Der Chat muss 1 bis 20 Nachrichten enthalten.")
        if any(message["role"] not in {"user", "assistant"} for message in messages):
            raise ValueError("Ungültige oder zu lange Chat-Nachricht.")
        if (
            any(len(message["content"]) > _MAX_MESSAGE_LENGTH for message in messages)
            or sum(len(message["content"]) for message in messages)
            > _MAX_CONVERSATION_LENGTH
        ):
            raise ValueError("Der Chat-Verlauf überschreitet das erlaubte Größenlimit.")

        payload = {
            "model": self._model,
            "messages": [
                {"role": "system", "content": system_prompt},
                *messages,
            ],
        }
        return await asyncio.to_thread(self._complete_sync, payload)

    def _complete_sync(self, payload: dict[str, Any]) -> str:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        request = urllib.request.Request(
            "https://api.openai.com/v1/chat/completions",
            data=body,
            headers={
                "Authorization": f"Bearer {self._api_key}",
                "Content-Type": "application/json",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=self._timeout) as response:
                response_body = response.read(_MAX_RESPONSE_BYTES + 1)
                status_code = response.status
        except urllib.error.HTTPError as error:
            response_body = error.read(_MAX_RESPONSE_BYTES + 1)
            detail = self._limit_error_text(response_body.decode("utf-8", errors="replace"))
            raise RuntimeError(
                f"OpenAI antwortete mit HTTP {error.code}: {detail}"
            ) from error

        if len(response_body) > _MAX_RESPONSE_BYTES:
            raise ValueError("OpenAI-Antwort überschreitet das erlaubte Größenlimit.")
        if not 200 <= status_code < 300:
            raise RuntimeError(f"OpenAI antwortete mit HTTP {status_code}.")
        try:
            document = json.loads(response_body)
            content = document["choices"][0]["message"]["content"]
        except (json.JSONDecodeError, KeyError, IndexError, TypeError) as error:
            raise ValueError("OpenAI-Antwort enthält keine Chat-Nachricht.") from error
        if not isinstance(content, str) or not content.strip():
            raise ValueError("OpenAI-Antwort enthält keine Chat-Nachricht.")
        return content

    @staticmethod
    def _limit_error_text(text: str) -> str:
        normalized = " ".join(text.split())
        return normalized if len(normalized) <= 500 else normalized[:500] + "..."


class AlyaModule:
    """Portable implementation of NWOS Alya's Cardinal message contract."""

    def __init__(
        self,
        state_directory: str | os.PathLike[str],
        *,
        messenger: CardinalMessenger | None = None,
        chat_client: ChatCompleter | None = None,
        started: bool = False,
    ) -> None:
        self._settings_path = Path(state_directory) / "settings.json"
        self._settings = self._load_settings()
        self._messenger = messenger
        self._chat_client = chat_client or OpenAiChatClient()
        self._started = started

    async def start(self) -> None:
        self._started = True

    async def stop(self) -> None:
        self._started = False

    async def handle_message(self, message: ModuleMessage) -> ModuleMessage:
        if message.message_type == "alya.greet":
            result: Any = {"text": self._build_greeting(self._current_tone())}
        elif message.message_type == "alya.statusReport":
            result = await self._build_status_report()
        elif message.message_type == "chat.status":
            result = {
                "status": "ready" if self._started else "not_started",
                "moduleId": MODULE_ID,
                "displayName": "Alya",
            }
        elif message.message_type == "alya.setTone":
            result = self._set_tone(message.payload_json)
        elif message.message_type == "alya.getTone":
            result = {"tone": self._current_tone()}
        elif message.message_type == "alya.chat":
            messages = self._read_chat_messages(message.payload_json)
            result = {
                "reply": await self._chat_client.complete(_SYSTEM_PROMPT, messages)
            }
        else:
            raise NotImplementedError(
                f"Unbekannter MessageType {message.message_type!r} für {MODULE_ID}."
            )

        return ModuleMessage(
            message_id=uuid4().hex,
            source_module_id=MODULE_ID,
            target_module_id=message.source_module_id,
            message_type=f"{message.message_type}.result",
            payload_json=json.dumps(result, separators=(",", ":"), ensure_ascii=False),
            required_scope=PermissionScope.NONE,
            created_at=datetime.now().astimezone(),
        )

    async def _build_status_report(self) -> dict[str, Any]:
        entries: list[dict[str, str]] = []
        if self._messenger is None:
            entries.append(
                {
                    "category": "Hinweis",
                    "text": "Keine Verbindung zu Cardinal - Lagebericht ist unvollständig.",
                }
            )
        else:
            request = ModuleMessage.create(
                MODULE_ID,
                "nwos.alice",
                "alice.getRecentEvents",
                json.dumps({"count": 5}),
                PermissionScope.NONE,
            )
            result: ModuleMessageResult = await self._messenger(request)
            if result.outcome != ModuleMessageOutcome.DELIVERED or result.response is None:
                outcome = {
                    ModuleMessageOutcome.DENIED: "Denied",
                    ModuleMessageOutcome.MODULE_FAILURE: "ModuleFailure",
                    ModuleMessageOutcome.PENDING_USER_CONFIRMATION: "PendingUserConfirmation",
                }.get(result.outcome, "Unknown")
                reason = result.reason or ""
                entries.append(
                    {
                        "category": "Sicherheit",
                        "text": f"Sicherheitsstatus konnte nicht abgerufen werden ({outcome}: {reason}).",
                    }
                )
            else:
                try:
                    events = json.loads(result.response.payload_json)
                    if not isinstance(events, list):
                        raise ValueError("Alice-Ereignisse müssen eine JSON-Liste sein.")
                    for event in events:
                        if not isinstance(event, dict):
                            raise ValueError("Alice-Ereignis muss ein JSON-Objekt sein.")
                        rule_id = event.get("ruleId")
                        explanation = event.get("explanation")
                        if not isinstance(rule_id, str) or not isinstance(explanation, str):
                            raise ValueError("Alice-Ereignis enthält ungültige Felder.")
                        entries.append(
                            {
                                "category": "Sicherheit",
                                "text": f"[{rule_id}] {explanation}",
                            }
                        )
                except (json.JSONDecodeError, ValueError, TypeError) as error:
                    entries.append(
                        {
                            "category": "Sicherheit",
                            "text": f"Sicherheitsstatus konnte nicht verarbeitet werden: {error}",
                        }
                    )

        if not entries:
            entries.append(
                {
                    "category": "Sicherheit",
                    "text": "Keine sicherheitsrelevanten Ereignisse seit dem letzten Bericht.",
                }
            )
        return {
            "generatedAt": datetime.now(timezone.utc).isoformat(),
            "entries": entries,
        }

    def _current_tone(self) -> str:
        stored = self._settings.get(MODULE_ID, {}).get("tone", "Sachlich")
        return stored if stored in {"Sachlich", "Freundlich"} else "Sachlich"

    def _set_tone(self, payload_json: str) -> dict[str, str]:
        payload = self._parse_object(payload_json, "alya.setTone")
        tone = payload.get("tone")
        if not isinstance(tone, str) or tone.casefold() not in _VALID_TONES:
            raise ValueError(
                f"Unbekannter Ton {tone!r}. Gültige Werte: Sachlich, Freundlich."
            )
        canonical_tone = _VALID_TONES[tone.casefold()]
        self._settings.setdefault(MODULE_ID, {})["tone"] = canonical_tone
        write_json_atomic(self._settings_path, self._settings)
        return {"tone": canonical_tone}

    @classmethod
    def _read_chat_messages(cls, payload_json: str) -> list[dict[str, str]]:
        payload = cls._parse_object(payload_json, "alya.chat")
        messages = payload.get("messages")
        if not isinstance(messages, list):
            raise ValueError("Chat-Payload muss ein messages-Array enthalten.")
        parsed: list[dict[str, str]] = []
        for item in messages:
            if not isinstance(item, dict):
                raise ValueError("Chat-Nachricht muss ein JSON-Objekt sein.")
            role = item.get("role")
            content = item.get("content")
            if role is None:
                role = ""
            if content is None:
                content = ""
            if not isinstance(role, str) or not isinstance(content, str):
                raise ValueError("Chat-Nachricht muss role und content als Text enthalten.")
            parsed.append({"role": role, "content": content})
        if not 1 <= len(parsed) <= 20:
            raise ValueError("Der Chat muss 1 bis 20 Nachrichten enthalten.")
        if any(message["role"] not in {"user", "assistant"} for message in parsed):
            raise ValueError("Ungültige oder zu lange Chat-Nachricht.")
        if (
            any(len(message["content"]) > _MAX_MESSAGE_LENGTH for message in parsed)
            or sum(len(message["content"]) for message in parsed) > _MAX_CONVERSATION_LENGTH
        ):
            raise ValueError("Der Chat-Verlauf überschreitet das erlaubte Größenlimit.")
        return parsed

    def _load_settings(self) -> dict[str, dict[str, str]]:
        if not self._settings_path.exists():
            return {}
        loaded = json.loads(self._settings_path.read_text(encoding="utf-8"))
        if not isinstance(loaded, dict):
            raise ValueError(f"Settings-Datei muss ein JSON-Objekt sein: {self._settings_path}")
        settings: dict[str, dict[str, str]] = {}
        for section_name, section in loaded.items():
            if not isinstance(section_name, str) or not isinstance(section, dict):
                raise ValueError(f"Ungültiger Settings-Abschnitt in {self._settings_path}")
            if any(
                not isinstance(key, str) or not isinstance(value, str)
                for key, value in section.items()
            ):
                raise ValueError(f"Ungültige Settings-Werte in {self._settings_path}")
            settings[section_name] = dict(section)
        return settings

    @staticmethod
    def _build_greeting(tone: str, now: datetime | None = None) -> str:
        hour = (now or datetime.now().astimezone()).hour
        if 5 <= hour < 11:
            greeting = "Guten Morgen"
        elif 11 <= hour < 18:
            greeting = "Guten Tag"
        elif 18 <= hour < 23:
            greeting = "Guten Abend"
        else:
            greeting = "Hallo"
        if tone == "Freundlich":
            return f"{greeting}! Schön, dass du wieder da bist."
        return f"{greeting}."

    @staticmethod
    def _parse_object(payload_json: str, message_type: str) -> dict[str, Any]:
        try:
            payload = json.loads(payload_json)
        except json.JSONDecodeError as error:
            raise ValueError(f"{message_type}-Payload enthält kein gültiges JSON.") from error
        if not isinstance(payload, dict):
            raise ValueError(f"{message_type}-Payload muss ein JSON-Objekt enthalten.")
        return payload
