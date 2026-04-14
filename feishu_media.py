import json
import mimetypes
from pathlib import Path
from typing import Dict, Optional
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from config import Settings


class FeishuMediaClient:
    def __init__(self, settings: Settings):
        self.settings = settings
        self._tenant_access_token: Optional[str] = None

    def fetch_image(
        self,
        message_id: str,
        image_key: str,
        assets_dir: Path,
        date_label: str,
    ) -> Dict[str, str]:
        metadata = {
            "image_key": image_key,
            "status": "placeholder",
        }

        if not self.settings.feishu_app_id or not self.settings.feishu_app_secret:
            metadata["reason"] = "missing_app_credentials"
            return metadata

        token = self._get_tenant_access_token()
        if not token:
            metadata["reason"] = "token_fetch_failed"
            return metadata

        query = urlencode({"type": "image"})
        request = Request(
            url=(
                "https://open.feishu.cn/open-apis/im/v1/messages/"
                f"{message_id}/resources/{image_key}?{query}"
            ),
            headers={"Authorization": f"Bearer {token}"},
            method="GET",
        )

        try:
            with urlopen(request, timeout=20) as response:
                binary = response.read()
                content_type = response.headers.get("Content-Type", "image/png")
        except (HTTPError, URLError, TimeoutError) as exc:
            metadata["reason"] = f"download_failed:{exc.__class__.__name__}"
            return metadata

        extension = mimetypes.guess_extension(content_type.split(";")[0].strip()) or ".png"
        daily_assets_dir = assets_dir / date_label
        daily_assets_dir.mkdir(parents=True, exist_ok=True)
        file_path = daily_assets_dir / f"feishu-image-{message_id[-8:]}-{image_key[-8:]}{extension}"
        file_path.write_bytes(binary)

        metadata.update(
            {
                "status": "downloaded",
                "local_path": f"assets/{date_label}/{file_path.name}",
            }
        )
        return metadata

    def _get_tenant_access_token(self) -> Optional[str]:
        if self._tenant_access_token:
            return self._tenant_access_token

        payload = json.dumps(
            {
                "app_id": self.settings.feishu_app_id,
                "app_secret": self.settings.feishu_app_secret,
            }
        ).encode("utf-8")
        request = Request(
            url="https://open.feishu.cn/open-apis/auth/v3/tenant_access_token/internal",
            data=payload,
            headers={"Content-Type": "application/json; charset=utf-8"},
            method="POST",
        )

        try:
            with urlopen(request, timeout=15) as response:
                data = json.loads(response.read().decode("utf-8"))
        except (HTTPError, URLError, TimeoutError, json.JSONDecodeError):
            return None

        token = data.get("tenant_access_token", "")
        if token:
            self._tenant_access_token = token
        return token or None
