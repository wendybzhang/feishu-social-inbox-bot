from flask import Flask, jsonify, request

from config import Settings
from feishu_handler import FeishuEventHandler
from markdown_store import MarkdownStore
from state import StateStore


def create_app() -> Flask:
    settings = Settings.from_env()
    state_store = StateStore(settings.state_path)
    markdown_store = MarkdownStore(settings.raw_social_dir, settings.timezone_name)
    handler = FeishuEventHandler(settings, state_store, markdown_store)

    app = Flask(__name__)

    @app.get("/healthz")
    def healthz():
        return jsonify({"ok": True})

    @app.post("/feishu/events")
    def feishu_events():
        payload = request.get_json(silent=True) or {}
        result = handler.handle_payload(payload)
        return jsonify(result["body"]), result["status_code"]

    return app


app = create_app()


if __name__ == "__main__":
    settings = Settings.from_env()
    app.run(host=settings.listen_host, port=settings.listen_port, debug=False)
