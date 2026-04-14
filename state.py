import json
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Any, Dict, Optional


class StateStore:
    def __init__(self, path: Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        if not self.path.exists():
            self._save(self._default_state())

    def _default_state(self) -> Dict[str, Any]:
        return {
            "pending_by_chat": {},
            "processed_message_ids": [],
        }

    def _load(self) -> Dict[str, Any]:
        try:
            return json.loads(self.path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, FileNotFoundError):
            state = self._default_state()
            self._save(state)
            return state

    def _save(self, data: Dict[str, Any]) -> None:
        with NamedTemporaryFile(
            "w", delete=False, encoding="utf-8", dir=str(self.path.parent)
        ) as tmp_file:
            json.dump(data, tmp_file, ensure_ascii=False, indent=2)
            tmp_file.flush()
            Path(tmp_file.name).replace(self.path)

    def is_processed(self, message_id: str) -> bool:
        state = self._load()
        return message_id in state["processed_message_ids"]

    def mark_processed(self, message_id: str) -> None:
        if not message_id:
            return

        state = self._load()
        processed = state["processed_message_ids"]
        if message_id in processed:
            return

        processed.append(message_id)
        state["processed_message_ids"] = processed[-500:]
        self._save(state)

    def get_processed_ids(self) -> list[str]:
        state = self._load()
        processed = state.get("processed_message_ids", [])
        if isinstance(processed, list):
            return [item for item in processed if isinstance(item, str)]
        return []

    def get_pending(self, chat_id: str) -> Optional[Dict[str, Any]]:
        state = self._load()
        return state["pending_by_chat"].get(chat_id)

    def set_pending(self, chat_id: str, entry: Dict[str, Any]) -> None:
        state = self._load()
        state["pending_by_chat"][chat_id] = entry
        self._save(state)

    def clear_pending(self, chat_id: str) -> None:
        state = self._load()
        if chat_id in state["pending_by_chat"]:
            del state["pending_by_chat"][chat_id]
            self._save(state)
