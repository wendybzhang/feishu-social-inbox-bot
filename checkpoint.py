import json
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Any, Dict


class CheckpointStore:
    def __init__(self, path: Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        if not self.path.exists():
            self._save({"by_chat": {}})

    def _load(self) -> Dict[str, Any]:
        try:
            return json.loads(self.path.read_text(encoding="utf-8"))
        except (FileNotFoundError, json.JSONDecodeError):
            data = {"by_chat": {}}
            self._save(data)
            return data

    def _save(self, data: Dict[str, Any]) -> None:
        with NamedTemporaryFile(
            "w", delete=False, encoding="utf-8", dir=str(self.path.parent)
        ) as tmp_file:
            json.dump(data, tmp_file, ensure_ascii=False, indent=2)
            tmp_file.flush()
            Path(tmp_file.name).replace(self.path)

    def get_chat_checkpoint(self, chat_id: str) -> Dict[str, Any]:
        data = self._load()
        return data.get("by_chat", {}).get(chat_id, {})

    def update_chat_checkpoint(
        self,
        chat_id: str,
        last_success_create_time_ms: int,
        last_success_message_id: str,
        last_run_at_iso: str,
        recent_message_ids: list[str],
    ) -> None:
        data = self._load()
        by_chat = data.setdefault("by_chat", {})
        by_chat[chat_id] = {
            "last_success_create_time_ms": last_success_create_time_ms,
            "last_success_message_id": last_success_message_id,
            "last_run_at_iso": last_run_at_iso,
            "recent_message_ids": recent_message_ids[-200:],
        }
        self._save(data)
