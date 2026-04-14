import json
import re
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, Optional
from urllib.parse import urlparse

from zoneinfo import ZoneInfo

from config import Settings
from feishu_media import FeishuMediaClient
from markdown_store import MarkdownStore
from state import StateStore
from text_cleaner import clean_link_message_text, normalize_line, select_primary_url


URL_PATTERN = re.compile(r"https?://[^\s]+", re.IGNORECASE)


class FeishuEventHandler:
    def __init__(
        self,
        settings: Settings,
        state_store: StateStore,
        markdown_store: MarkdownStore,
    ):
        self.settings = settings
        self.state_store = state_store
        self.markdown_store = markdown_store
        self.media_client = FeishuMediaClient(settings)
        self.timezone = ZoneInfo(settings.timezone_name)

    def handle_payload(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        if not self._is_token_valid(payload):
            return {
                "status_code": 403,
                "body": {"code": 403, "msg": "invalid verification token"},
            }

        if payload.get("type") == "url_verification":
            return {
                "status_code": 200,
                "body": {"challenge": payload.get("challenge", "")},
            }

        header = payload.get("header", {})
        event_type = header.get("event_type") or payload.get("type")
        if event_type != "im.message.receive_v1":
            return {
                "status_code": 200,
                "body": {"code": 0, "msg": "ignored non-message event"},
            }

        event = payload.get("event", {})
        message = event.get("message", {})
        if message.get("chat_type") != "p2p":
            return {
                "status_code": 200,
                "body": {"code": 0, "msg": "ignored non-p2p chat"},
            }

        message_id = message.get("message_id", "")
        if self.state_store.is_processed(message_id):
            return {
                "status_code": 200,
                "body": {"code": 0, "msg": "duplicate ignored"},
            }

        message_type = message.get("message_type", "")
        message_time = self._parse_message_time(message.get("create_time"))
        chat_id = message.get("chat_id") or self._fallback_chat_id(event)
        content = message.get("content", "")

        if message_type == "text":
            text = self._extract_text(content)
            result_msg = self._process_text_message(chat_id, text, message_time)
        elif message_type == "image":
            result_msg = self._process_image_message(
                chat_id=chat_id,
                message_id=message_id,
                raw_content=content,
                message_time=message_time,
            )
        else:
            result_msg = f"ignored message_type={message_type or 'unknown'}"
        self.state_store.mark_processed(message_id)

        return {
            "status_code": 200,
            "body": {"code": 0, "msg": result_msg},
        }

    def _process_text_message(
        self, chat_id: str, text: str, message_time: datetime
    ) -> str:
        clean_text = text.strip()
        if not clean_text:
            return "empty text ignored"

        primary_url = select_primary_url(clean_text)
        if primary_url:
            url = self._normalize_url(primary_url)
            note_source = clean_text.replace(primary_url, " ", 1)
            note = clean_link_message_text(URL_PATTERN.sub(" ", note_source).strip())
            source_label = self.markdown_store.detect_source_label(url)

            entry = {
                "entry_id": uuid.uuid4().hex[:10],
                "chat_id": chat_id,
                "url": url,
                "source_label": source_label,
                "time_label": message_time.strftime("%H:%M"),
                "date_label": message_time.date().isoformat(),
                "note": note,
                "images": [],
                "awaiting_user_note": True,
                "created_at": message_time.isoformat(),
                "updated_at": message_time.isoformat(),
            }
            self.markdown_store.append_entry(entry)
            self.state_store.set_pending(chat_id, entry)
            return f"capture created for {source_label}"

        pending = self.state_store.get_pending(chat_id)
        if not pending:
            return "orphan note ignored"

        if not self._is_within_merge_window(pending, message_time):
            if self._is_message_after_pending(pending, message_time):
                self.state_store.clear_pending(chat_id)
            return "orphan note ignored"

        if not pending.get("awaiting_user_note", False):
            return "extra note ignored"

        pending["note"] = self._merge_note(pending.get("note", ""), normalize_line(clean_text))
        pending["awaiting_user_note"] = False
        pending["updated_at"] = message_time.isoformat()
        self.markdown_store.update_entry(pending)
        self.state_store.set_pending(chat_id, pending)
        return "note appended"

    def _process_image_message(
        self,
        chat_id: str,
        message_id: str,
        raw_content: str,
        message_time: datetime,
    ) -> str:
        image_key = self._extract_image_key(raw_content)
        if not image_key:
            return "image ignored: missing image_key"

        image = self.media_client.fetch_image(
            message_id=message_id,
            image_key=image_key,
            assets_dir=self.markdown_store.assets_dir,
            date_label=message_time.date().isoformat(),
        )

        entry = {
            "entry_id": uuid.uuid4().hex[:10],
            "chat_id": chat_id,
            "url": "",
            "source_label": "Image",
            "time_label": message_time.strftime("%H:%M"),
            "date_label": message_time.date().isoformat(),
            "note": "Image input",
            "images": [image],
            "awaiting_user_note": True,
            "created_at": message_time.isoformat(),
            "updated_at": message_time.isoformat(),
        }
        self.markdown_store.append_entry(entry)
        self.state_store.set_pending(chat_id, entry)
        return "image capture created"

    def _is_token_valid(self, payload: Dict[str, Any]) -> bool:
        expected = self.settings.feishu_verification_token
        if not expected:
            return True

        actual = payload.get("token", "")
        return actual == expected

    def _extract_text(self, content: str) -> str:
        try:
            parsed = json.loads(content)
            return parsed.get("text", "")
        except json.JSONDecodeError:
            return content

    def _extract_image_key(self, content: str) -> str:
        try:
            parsed = json.loads(content)
            return parsed.get("image_key", "")
        except json.JSONDecodeError:
            return ""

    def _parse_message_time(self, create_time: Optional[str]) -> datetime:
        if not create_time:
            return datetime.now(self.timezone)

        try:
            timestamp_ms = int(create_time)
            return datetime.fromtimestamp(
                timestamp_ms / 1000, tz=timezone.utc
            ).astimezone(self.timezone)
        except (TypeError, ValueError):
            return datetime.now(self.timezone)

    def _fallback_chat_id(self, event: Dict[str, Any]) -> str:
        sender = event.get("sender", {})
        sender_id = sender.get("sender_id", {})
        return (
            sender_id.get("open_id")
            or sender_id.get("user_id")
            or sender_id.get("union_id")
            or "default-chat"
        )

    def _is_within_merge_window(
        self, pending: Dict[str, Any], message_time: datetime
    ) -> bool:
        reference = pending.get("updated_at") or pending.get("created_at")
        if not reference:
            return False

        pending_time = datetime.fromisoformat(reference)
        delta_seconds = (message_time - pending_time).total_seconds()
        return 0 <= delta_seconds <= self.settings.merge_window_seconds

    def _is_message_after_pending(
        self, pending: Dict[str, Any], message_time: datetime
    ) -> bool:
        reference = pending.get("updated_at") or pending.get("created_at")
        if not reference:
            return False
        pending_time = datetime.fromisoformat(reference)
        return message_time >= pending_time

    def _merge_note(self, existing_note: str, new_note: str) -> str:
        clean_existing = existing_note.strip()
        clean_new = new_note.strip()
        if not clean_existing:
            return clean_new
        if clean_new in clean_existing:
            return clean_existing
        return f"{clean_existing} / {clean_new}"

    def _normalize_url(self, url: str) -> str:
        parsed = urlparse(url.strip())
        normalized_path = parsed.path or "/"
        return parsed._replace(path=normalized_path).geturl()
