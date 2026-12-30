"""Isolate the browser verification database and synthetic principals."""

import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

import uvicorn

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

if __name__ == "__main__":
    parent = ROOT / ".velora-dev" / "m5a"
    parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix="browser-", dir=parent) as directory:
        os.environ.update({
            "VELORA_DEV_MODE": "1",
            "VELORA_DEV_SQLITE": "1",
            "VELORA_DATABASE_URL": "",
            "VELORA_DATA_DIR": directory,
            "VELORA_ENABLE_RAG": "0",
            "VELORA_OCR_PROVIDER": "none",
            "VELORA_DEV_PRINCIPALS": json.dumps([
                {"id": "ca-synthetic", "role": "CA", "token": os.environ["M5A_CA_TOKEN"]},
                {"id": "secondary-ca", "role": "CA", "token": os.environ["M5A_OTHER_CA_TOKEN"]},
                {"id": "client-synthetic", "role": "CLIENT", "token": os.environ["M5A_CLIENT_TOKEN"]},
            ]),
        })
        uvicorn.run("velora.api:app", host="127.0.0.1", port=int(os.environ["M5A_API_PORT"]),
                    proxy_headers=False, access_log=False)
