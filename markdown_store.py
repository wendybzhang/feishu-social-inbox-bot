import re
from datetime import date
from pathlib import Path
from typing import Dict, List
from urllib.parse import urlparse

from zoneinfo import ZoneInfo


SOURCE_RULES = {
    "xiaohongshu.com": "Xiaohongshu",
    "www.xiaohongshu.com": "Xiaohongshu",
    "xhslink.com": "Xiaohongshu",
    "www.xhslink.com": "Xiaohongshu",
    "bilibili.com": "Bilibili",
    "www.bilibili.com": "Bilibili",
    "m.bilibili.com": "Bilibili",
    "b23.tv": "Bilibili",
}


class MarkdownStore:
    def __init__(self, raw_social_dir: Path, timezone_name: str):
        self.raw_social_dir = Path(raw_social_dir)
        self.raw_social_dir.mkdir(parents=True, exist_ok=True)
        self.assets_dir = self.raw_social_dir / "assets"
        self.assets_dir.mkdir(parents=True, exist_ok=True)
        self.timezone = ZoneInfo(timezone_name)

    def detect_source_label(self, url: str) -> str:
        hostname = urlparse(url).netloc.lower()
        return SOURCE_RULES.get(hostname, "Web")

    def get_daily_file_path(self, target_date: date) -> Path:
        return self.raw_social_dir / f"{target_date.isoformat()}.md"

    def ensure_daily_file(self, target_date: date) -> Path:
        file_path = self.get_daily_file_path(target_date)
        if not file_path.exists():
            header = f"# {target_date.isoformat()} Social Inbox\n\n"
            file_path.write_text(header, encoding="utf-8")
        return file_path

    def render_entry(self, entry: Dict[str, str]) -> str:
        lines = [
            f"<!-- social-entry:{entry['entry_id']} -->",
            f"## {entry['time_label']} {entry['source_label']}",
        ]

        url = entry.get("url", "").strip()
        if url:
            lines.append(f"- Link: {url}")

        note = entry.get("note", "").strip() or "(Pending note)"
        lines.append(f"- Note: {note}")

        for index, image in enumerate(self._get_images(entry), start=1):
            lines.append(self._render_image_line(index, image))

        lines.append("- Source: Feishu private chat bot")
        return "\n".join(lines) + "\n\n"

    def _get_images(self, entry: Dict[str, str]) -> List[Dict[str, str]]:
        images = entry.get("images", [])
        if isinstance(images, list):
            return images
        return []

    def _render_image_line(self, index: int, image: Dict[str, str]) -> str:
        local_path = image.get("local_path", "").strip()
        if local_path:
            return f"- Image{index}: ![]({local_path})"

        image_key = image.get("image_key", "").strip() or "unknown"
        reason = image.get("reason", "").strip()
        reason_text = f" ({reason})" if reason else ""
        return f"- Image{index}: pending Feishu image download, image_key={image_key}{reason_text}"

    def append_entry(self, entry: Dict[str, str]) -> None:
        file_path = self.ensure_daily_file(date.fromisoformat(entry["date_label"]))
        with file_path.open("a", encoding="utf-8") as file_obj:
            file_obj.write(self.render_entry(entry))

    def update_entry(self, entry: Dict[str, str]) -> None:
        file_path = self.get_daily_file_path(date.fromisoformat(entry["date_label"]))
        if not file_path.exists():
            raise FileNotFoundError(f"Target Markdown file not found: {file_path}")

        content = file_path.read_text(encoding="utf-8")
        entry_pattern = re.compile(
            rf"<!-- social-entry:{re.escape(entry['entry_id'])} -->\n.*?(?=(?:<!-- social-entry:)|\Z)",
            re.DOTALL,
        )
        new_block = self.render_entry(entry)

        if entry_pattern.search(content):
            updated = entry_pattern.sub(new_block, content, count=1)
        else:
            updated = content.rstrip() + "\n\n" + new_block

        file_path.write_text(updated, encoding="utf-8")
