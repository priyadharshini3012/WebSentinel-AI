"""Local entry point to start the WebSentinel AI Flask server."""

from backend import create_app
from backend.config import Config

if __name__ == "__main__":
    cfg = Config.from_env()
    app = create_app(cfg)
    print(f"WebSentinel AI running at http://{cfg.HOST}:{cfg.PORT}")
    app.run(host=cfg.HOST, port=cfg.PORT, debug=cfg.DEBUG, use_reloader=False)
