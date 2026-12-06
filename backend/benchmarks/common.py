"""Shared helpers for the reproducible evaluation harness (paper Section IV).

Every script writes raw samples + an environment record into benchmarks/results/.
Run from the backend directory with POSTGRES_DB pointing at a scratch database
(default: amader_bench), never at a database holding real data.
"""
import json
import os
import platform
import statistics
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
RESULTS_DIR = Path(__file__).resolve().parent / "results" / os.environ.get("BENCH_PHASE", "after")
RESULTS_DIR.mkdir(parents=True, exist_ok=True)


def setup_django():
    os.environ.setdefault("POSTGRES_DB", "amader_bench")
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
    if str(BACKEND_DIR) not in sys.path:
        sys.path.insert(0, str(BACKEND_DIR))
    import django

    django.setup()


def _cmd(args):
    try:
        return subprocess.run(args, capture_output=True, text=True, timeout=20).stdout.strip()
    except Exception as exc:  # pragma: no cover - best effort metadata
        return f"unavailable ({exc})"


def environment_record(cursor=None):
    env = {
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "python": sys.version.split()[0],
        "client_os": platform.platform(),
        "client_cpu": platform.processor(),
        "git_commit": _cmd(["git", "-C", str(BACKEND_DIR), "rev-parse", "HEAD"]),
        "git_dirty": bool(_cmd(["git", "-C", str(BACKEND_DIR), "status", "--porcelain"])),
        "database": os.environ.get("POSTGRES_DB"),
    }
    if cursor is not None:
        cursor.execute("select version()")
        env["postgres"] = cursor.fetchone()[0]
        cursor.execute("select postgis_lib_version()")
        env["postgis"] = cursor.fetchone()[0]
        for setting in ("shared_buffers", "work_mem", "max_connections", "default_transaction_isolation"):
            cursor.execute(f"show {setting}")
            env[setting] = cursor.fetchone()[0]
    return env


def percentile(values, p):
    if not values:
        return None
    ordered = sorted(values)
    k = (len(ordered) - 1) * p / 100.0
    lo, hi = int(k), min(int(k) + 1, len(ordered) - 1)
    return ordered[lo] + (ordered[hi] - ordered[lo]) * (k - lo)


def summarize(values):
    if not values:
        return {"n": 0}
    return {
        "n": len(values),
        "median": statistics.median(values),
        "p95": percentile(values, 95),
        "mean": statistics.fmean(values),
        "stdev": statistics.stdev(values) if len(values) > 1 else 0.0,
        "iqr": percentile(values, 75) - percentile(values, 25),
        "min": min(values),
        "max": max(values),
    }


def write_json(name, payload):
    path = RESULTS_DIR / name
    path.write_text(json.dumps(payload, indent=2, default=str), encoding="utf-8")
    print(f"wrote {path}")
    return path
