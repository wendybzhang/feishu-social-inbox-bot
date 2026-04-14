import os
from dataclasses import dataclass
from pathlib import Path


def load_local_env(env_path: Path) -> None:
    if not env_path.exists():
        return

    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue

        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip("'").strip('"')
        if key and key not in os.environ:
            os.environ[key] = value


@dataclass
class Settings:
    listen_host: str
    listen_port: int
    timezone_name: str
    merge_window_seconds: int
    raw_social_dir: Path
    state_path: Path
    feishu_verification_token: str
    feishu_app_id: str
    feishu_app_secret: str
    feishu_chat_id: str
    checkpoint_path: Path
    checkpoint_overlap_seconds: int
    initial_lookback_days: int

    @classmethod
    def from_env(cls) -> "Settings":
        base_dir = Path(__file__).resolve().parent
        load_local_env(base_dir / ".env")
        data_dir = base_dir / "data"
        data_dir.mkdir(parents=True, exist_ok=True)

        def resolve_path(value: str, fallback: str) -> Path:
            raw = os.getenv(value, fallback)
            path = Path(raw).expanduser()
            if not path.is_absolute():
                path = (base_dir / path).resolve()
            return path

        return cls(
            listen_host=os.getenv("LISTEN_HOST", "127.0.0.1"),
            listen_port=int(os.getenv("LISTEN_PORT", "9321")),
            timezone_name=os.getenv("TIMEZONE", "Asia/Shanghai"),
            merge_window_seconds=int(os.getenv("MERGE_WINDOW_SECONDS", "300")),
            raw_social_dir=resolve_path("RAW_SOCIAL_DIR", "./local_data/raw/social"),
            state_path=resolve_path("STATE_PATH", str(data_dir / "state.json")),
            feishu_verification_token=os.getenv("FEISHU_VERIFICATION_TOKEN", "").strip(),
            feishu_app_id=os.getenv("FEISHU_APP_ID", "").strip(),
            feishu_app_secret=os.getenv("FEISHU_APP_SECRET", "").strip(),
            feishu_chat_id=os.getenv("FEISHU_CHAT_ID", "").strip(),
            checkpoint_path=resolve_path("CHECKPOINT_PATH", str(data_dir / "checkpoint.json")),
            checkpoint_overlap_seconds=int(os.getenv("CHECKPOINT_OVERLAP_SECONDS", "600")),
            initial_lookback_days=int(os.getenv("INITIAL_LOOKBACK_DAYS", "2")),
        )
