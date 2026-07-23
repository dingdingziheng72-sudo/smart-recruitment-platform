"""Trace import chain; writes to boot_trace.log in cwd."""
from __future__ import annotations

import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

LOG = ROOT / "boot_trace.log"


def log(msg: str) -> None:
    t = time.strftime("%H:%M:%S")
    line = f"[{t}] {msg}\n"
    LOG.parent.mkdir(parents=True, exist_ok=True)
    with LOG.open("a", encoding="utf-8") as f:
        f.write(line)
    sys.stderr.write(line)
    sys.stderr.flush()


LOG.unlink(missing_ok=True)
log("start")
try:
    log("import tortoise")
    import tortoise  # noqa: F401

    log("import app.models")
    import app.models  # noqa: F401

    log("import app.api.admin_api")
    import app.api.admin_api  # noqa: F401

    log("import app.api.company_api")
    import app.api.company_api  # noqa: F401

    log("import app.api.third_party")
    import app.api.third_party  # noqa: F401

    log("import app.api.upload_file_api")
    import app.api.upload_file_api  # noqa: F401

    log("import app.api.candidate_api")
    import app.api.candidate_api  # noqa: F401

    log("import app.core.database")
    import app.core.database  # noqa: F401

    log("import app.core.rabbitmq_consume")
    import app.core.rabbitmq_consume  # noqa: F401

    log("before import main")
    import main  # noqa: F401

    log("DONE")
except BaseException as e:
    log(f"FAIL: {type(e).__name__}: {e}")
    raise
