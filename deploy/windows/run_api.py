"""Run StockFlow's production API from the deployment configuration."""

import json
import os
import sys
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

import uvicorn


def main() -> None:
    config = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8-sig"))
    os.environ.update({
        "DATABASE_URL": config["database_url"],
        "APP_ORIGIN": config["origin"],
        "COOKIE_SECURE": "true",
    })
    sys.path.insert(0, config["backend_dir"])
    with Path(config["log_file"]).open("a", encoding="utf-8", buffering=1) as log:
        with redirect_stdout(log), redirect_stderr(log):
            uvicorn.run(
                "app.main:app",
                host="127.0.0.1",
                port=config["port"],
                forwarded_allow_ips="127.0.0.1",
                timeout_graceful_shutdown=20,
                access_log=True,
            )


if __name__ == "__main__":
    main()
