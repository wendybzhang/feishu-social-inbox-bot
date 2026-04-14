import argparse
import json
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from config import Settings
from feishu_handler import FeishuEventHandler
from markdown_store import MarkdownStore
from state import StateStore


def get_tenant_access_token(settings: Settings) -> str:
    if not settings.feishu_app_id or not settings.feishu_app_secret:
        raise RuntimeError("Missing FEISHU_APP_ID or FEISHU_APP_SECRET")

    payload = json.dumps(
        {
            "app_id": settings.feishu_app_id,
            "app_secret": settings.feishu_app_secret,
        }
    ).encode("utf-8")
    request = Request(
        url="https://open.feishu.cn/open-apis/auth/v3/tenant_access_token/internal",
        data=payload,
        headers={"Content-Type": "application/json; charset=utf-8"},
        method="POST",
    )
    with urlopen(request, timeout=20) as response:
        data = json.loads(response.read().decode("utf-8"))
    token = data.get("tenant_access_token", "")
    if not token:
        raise RuntimeError(f"Failed to get tenant_access_token: {data}")
    return token


def list_chat_history(
    tenant_access_token: str,
    chat_id: str,
    start_time: Optional[int] = None,
    end_time: Optional[int] = None,
) -> List[Dict[str, Any]]:
    items: List[Dict[str, Any]] = []
    page_token: Optional[str] = None

    while True:
        query = {
            "container_id_type": "chat",
            "container_id": chat_id,
            "sort_type": "ByCreateTimeAsc",
            "page_size": "50",
        }
        if start_time is not None:
            query["start_time"] = str(start_time)
        if end_time is not None:
            query["end_time"] = str(end_time)
        if page_token:
            query["page_token"] = page_token

        request = Request(
            url=f"https://open.feishu.cn/open-apis/im/v1/messages?{urlencode(query)}",
            headers={"Authorization": f"Bearer {tenant_access_token}"},
            method="GET",
        )
        try:
            with urlopen(request, timeout=20) as response:
                data = json.loads(response.read().decode("utf-8"))
        except (HTTPError, URLError) as exc:
            raise RuntimeError(f"Failed to fetch chat history: {exc}") from exc

        response_items = data.get("data", {}).get("items", [])
        items.extend(response_items)
        has_more = data.get("data", {}).get("has_more", False)
        page_token = data.get("data", {}).get("page_token")
        if not has_more or not page_token:
            break

    return items


def convert_history_item_to_event(item: Dict[str, Any], chat_id: str) -> Optional[Dict[str, Any]]:
    message_id = item.get("message_id") or item.get("id")
    create_time = item.get("create_time")
    msg_type = item.get("msg_type") or item.get("message_type")
    body = item.get("body", {})
    content = body.get("content") if isinstance(body, dict) else item.get("content")

    if not message_id or not create_time or not msg_type or content is None:
        return None

    if item.get("sender", {}).get("sender_type") != "user":
        return None

    if msg_type not in {"text", "image"}:
        return None

    return {
        "header": {"event_type": "im.message.receive_v1"},
        "event": {
            "sender": {"sender_id": {"open_id": "history_backfill"}},
            "message": {
                "message_id": message_id,
                "chat_id": chat_id,
                "chat_type": "p2p",
                "message_type": msg_type,
                "content": content,
                "create_time": str(create_time),
            },
        },
    }


def filter_items_by_local_day(
    items: List[Dict[str, Any]],
    day_text: str,
    timezone_name: str,
) -> List[Dict[str, Any]]:
    from zoneinfo import ZoneInfo

    day = datetime.strptime(day_text, "%Y-%m-%d").date()
    zone = ZoneInfo(timezone_name)
    filtered: List[Dict[str, Any]] = []
    for item in items:
        create_time = item.get("create_time")
        try:
            timestamp_ms = int(create_time)
        except (TypeError, ValueError):
            continue
        local_date = datetime.fromtimestamp(timestamp_ms / 1000, tz=zone).date()
        if local_date == day:
            filtered.append(item)
    return filtered


def main() -> None:
    parser = argparse.ArgumentParser(description="Backfill Feishu private chat history into raw/social")
    parser.add_argument("--chat-id", required=True, help="Feishu private chat id, for example oc_xxx")
    parser.add_argument("--date", required=True, help="Date to backfill, for example 2026-04-14")
    parser.add_argument(
        "--reset-file",
        action="store_true",
        help="Delete the daily Markdown file before rebuilding it",
    )
    args = parser.parse_args()

    settings = Settings.from_env()
    token = get_tenant_access_token(settings)

    base_dir = Path(__file__).resolve().parent
    backfill_state_path = base_dir / "data" / f"backfill-{args.date}.json"
    if backfill_state_path.exists():
        backfill_state_path.unlink()

    store = MarkdownStore(settings.raw_social_dir, settings.timezone_name)
    daily_file_path = store.get_daily_file_path(datetime.strptime(args.date, "%Y-%m-%d").date())
    if args.reset_file and daily_file_path.exists():
        daily_file_path.unlink()

    handler = FeishuEventHandler(
        settings=settings,
        state_store=StateStore(backfill_state_path),
        markdown_store=store,
    )

    all_items = list_chat_history(token, args.chat_id)
    items = filter_items_by_local_day(all_items, args.date, settings.timezone_name)
    accepted = 0
    for item in items:
        payload = convert_history_item_to_event(item, args.chat_id)
        if not payload:
            continue
        handler.handle_payload(payload)
        accepted += 1

    print(
        json.dumps(
            {
                "chat_id": args.chat_id,
                "date": args.date,
                "fetched_items": len(all_items),
                "filtered_items": len(items),
                "accepted_items": accepted,
                "output_file": str(daily_file_path),
            },
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
