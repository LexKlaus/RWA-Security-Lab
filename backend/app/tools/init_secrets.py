"""Generate the lab's Phase 5 secrets into Docker volumes on first start (CTL-27). Nothing is committed.

``python -m app.tools.init_secrets`` is run by the one-shot ``secrets-init`` service. It writes a file only if
it does not exist, so restarting keeps the same keys. Two directories, two audiences:

* ``LAB_SECRETS_DIR``: what the API needs (its own database password, data key, webhook secret).
* ``LAB_DEMO_DIR``: passwords and TOTP secrets of the FICTIONAL portal accounts. The API container does not
  mount it; only the migration and the ``demo-accounts`` tool do.

``python -m app.tools.init_secrets --show`` prints the demo accounts with their current simulated TOTP codes.
"""

from __future__ import annotations

import argparse
import base64
import json
import os
import secrets
import time
from pathlib import Path

from app.services.auth import TOTP_STEP, totp_at_step
from app.services.reference import platform_data


def _write_once(path: Path, value: str) -> bool:
    try:
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o400)
    except FileExistsError:
        return False
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(value)
    return True


def init(secrets_dir: Path, demo_dir: Path) -> list[str]:
    values = {
        secrets_dir / "lab_db_password": secrets.token_urlsafe(32),
        secrets_dir / "lab_data_key": base64.b64encode(secrets.token_bytes(32)).decode(),
        secrets_dir / "lab_webhook_secret": secrets.token_urlsafe(48),
        demo_dir / "accounts.json": json.dumps(
            {
                u["username"]: {"password": secrets.token_urlsafe(12), "totp": secrets.token_hex(20)}
                for u in platform_data()["users"]
            }
        ),
    }
    return [p.name for p, v in values.items() if _write_once(p, v)]


def demo_credentials(demo_dir: Path | None = None) -> dict[str, tuple[str, bytes]]:
    path = (demo_dir or Path(os.environ["LAB_DEMO_DIR"])) / "accounts.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    return {name: (v["password"], bytes.fromhex(v["totp"])) for name, v in data.items()}


def show() -> None:
    now = time.time()
    left = TOTP_STEP - int(now) % TOTP_STEP
    print("FICTIONAL demo accounts (generated on this machine, valid only in this lab)")
    print(f"{'user':<16}{'role':<20}{'password':<20}one-time code (changes in {left} s)")
    creds = demo_credentials()
    for u in platform_data()["users"]:
        password, totp = creds[u["username"]]
        print(f"{u['username']:<16}{u['role']:<20}{password:<20}{totp_at_step(totp, int(now) // TOTP_STEP)}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--show", action="store_true", help="print the demo accounts and current codes")
    if parser.parse_args().show:
        show()
    else:
        created = init(Path(os.environ["LAB_SECRETS_DIR"]), Path(os.environ["LAB_DEMO_DIR"]))
        print("created:", ", ".join(created) or "nothing (secrets already exist)")


if __name__ == "__main__":
    main()
