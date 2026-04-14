import argparse
import json
from datetime import datetime, timedelta

from zoneinfo import ZoneInfo

from backfill_history import (
    convert_history_item_to_event,
    get_tenant_access_token,
    list_chat_history,
)
from checkpoint import CheckpointStore
from config import Settings
from feishu_handler import FeishuEventHandler
from markdown_store import MarkdownStore
from state import StateStore


def compute_start_time_seconds(settings: Settings, checkpoint_data: dict) -> int:
    checkpoint_ms = checkpoint_data.get("last_success_create_time_ms")
    if isinstance(checkpoint_ms, int) and checkpoint_ms > 0:
        return max(0, checkpoint_ms // 1000 - settings.checkpoint_overlap_seconds)

    zone = ZoneInfo(settings.timezone_name)
    now = datetime.now(zone)
    start = now - timedelta(days=settings.initial_lookback_days)
    return int(start.timestamp())


def main() -> None:
    parser = argparse.ArgumentParser(description="Incrementally sync Feishu private chat history with checkpoint")
    parser.add_argument("--chat-id", help="Feishu private chat id; defaults to FEISHU_CHAT_ID from .env")
    args = parser.parse_args()

    settings = Settings.from_env()
    chat_id = (args.chat_id or settings.feishu_chat_id).strip()
    if not chat_id:
        raise RuntimeError("Missing chat_id. Pass --chat-id or set FEISHU_CHAT_ID in .env")

    token = get_tenant_access_token(settings)
    checkpoint_store = CheckpointStore(settings.checkpoint_path)
    checkpoint_data = checkpoint_store.get_chat_checkpoint(chat_id)
    start_time = compute_start_time_seconds(settings, checkpoint_data)
    end_time = int(datetime.now(ZoneInfo(settings.timezone_name)).timestamp())

    items = list_chat_history(
        tenant_access_token=token,
        chat_id=chat_id,
        start_time=start_time,
        end_time=end_time,
    )
    recent_message_ids = checkpoint_data.get("recent_message_ids", [])
    if not isinstance(recent_message_ids, list):
        recent_message_ids = []
    recent_message_ids = [item for item in recent_message_ids if isinstance(item, str)]
    recent_message_id_set = set(recent_message_ids)

    state_store = StateStore(settings.state_path)
    handler = FeishuEventHandler(
        settings=settings,
        state_store=state_store,
        markdown_store=MarkdownStore(settings.raw_social_dir, settings.timezone_name),
    )

    seen_processed_ids = set(state_store.get_processed_ids())
    fetched_supported = 0
    new_messages_processed = 0
    new_records_created = 0
    notes_appended = 0
    last_time_ms = checkpoint_data.get("last_success_create_time_ms", 0)
    last_message_id = checkpoint_data.get("last_success_message_id", "")
    for item in items:
        payload = convert_history_item_to_event(item, chat_id)
        if not payload:
            continue
        fetched_supported += 1
        current_message_id = item.get("message_id", "")
        if current_message_id in recent_message_id_set:
            continue
        result = handler.handle_payload(payload)
        msg = result.get("body", {}).get("msg", "")
        if current_message_id not in seen_processed_ids:
            new_messages_processed += 1
            seen_processed_ids.add(current_message_id)
            recent_message_ids.append(current_message_id)
            recent_message_id_set.add(current_message_id)
        if msg in {"image capture created"} or msg.startswith("capture created for "):
            new_records_created += 1
        if msg == "note appended":
            notes_appended += 1
        try:
            current_ms = int(item.get("create_time", 0))
        except (TypeError, ValueError):
            current_ms = 0
        if current_ms >= last_time_ms:
            last_time_ms = current_ms
            last_message_id = current_message_id

    checkpoint_store.update_chat_checkpoint(
        chat_id=chat_id,
        last_success_create_time_ms=last_time_ms,
        last_success_message_id=last_message_id,
        last_run_at_iso=datetime.now(ZoneInfo(settings.timezone_name)).isoformat(),
        recent_message_ids=recent_message_ids,
    )

    print(
        json.dumps(
            {
                "chat_id": chat_id,
                "start_time_seconds": start_time,
                "end_time_seconds": end_time,
                "fetched_items": len(items),
                "supported_items": fetched_supported,
                "new_messages_processed": new_messages_processed,
                "new_records_created": new_records_created,
                "notes_appended": notes_appended,
                "checkpoint_path": str(settings.checkpoint_path),
                "last_success_create_time_ms": last_time_ms,
                "last_success_message_id": last_message_id,
            },
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
