#!/usr/bin/env python3
"""
monitor.py

Checks services every 5 minutes.
If a service is down → restarts it automatically (up to 3 attempts).
All activity is logged to file and stdout.

Usage:
  python3 monitor.py              # run once (via systemd timer or cron)
  python3 monitor.py --loop       # run forever with 5-min sleep
"""

import os
import sys
import time
import logging
import argparse
import subprocess
from pathlib import Path
from datetime import datetime, timezone

# ── Config ────────────────────────────────────────────────────────────────────

MONITORED_SERVICES = [
    s.strip()
    for s in os.environ.get("MONITORED_SERVICES", "backup").split(",")
    if s.strip()
]
RESTART_ATTEMPTS   = int(os.environ.get("RESTART_ATTEMPTS",   "3"))
RESTART_WAIT_SEC   = int(os.environ.get("RESTART_WAIT_SEC",   "10"))
VERIFY_WAIT_SEC    = int(os.environ.get("VERIFY_WAIT_SEC",    "5"))
CHECK_INTERVAL_SEC = int(os.environ.get("CHECK_INTERVAL_SEC", "300"))  # 5 minutes

LOG_FILE = os.environ.get("LOG_FILE", "/var/log/service-monitor/monitor.log")

# ── Logging ───────────────────────────────────────────────────────────────────

Path(LOG_FILE).parent.mkdir(parents=True, exist_ok=True)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-7s  %(message)s",
    datefmt="%Y-%m-%dT%H:%M:%S",
    handlers=[
        logging.StreamHandler(sys.stdout),
        logging.FileHandler(LOG_FILE),
    ],
)
log = logging.getLogger(__name__)

# ── systemctl helpers ─────────────────────────────────────────────────────────

def is_running(service: str) -> bool:
    """Returns True if the service is active (running)."""
    try:
        result = subprocess.run(
            ["systemctl", "is-active", service],
            capture_output=True, text=True, timeout=10,
        )
        return result.stdout.strip() == "active"
    except Exception as e:
        log.error(f"[{service}] Status check failed: {e}")
        return False

def restart_service(service: str) -> bool:
    """
    Tries to restart the service up to RESTART_ATTEMPTS times.
    Returns True if the service comes up on any attempt.
    """
    for attempt in range(1, RESTART_ATTEMPTS + 1):
        log.info(f"[{service}] Restart attempt {attempt}/{RESTART_ATTEMPTS} ...")
        try:
            subprocess.run(
                ["sudo", "systemctl", "restart", service],
                capture_output=True, text=True, timeout=30, check=True,
            )
        except subprocess.CalledProcessError as e:
            log.warning(f"[{service}] systemctl restart error: {e.stderr.strip()}")
        except Exception as e:
            log.warning(f"[{service}] Attempt {attempt} exception: {e}")

        log.info(f"[{service}] Waiting {VERIFY_WAIT_SEC}s to verify ...")
        time.sleep(VERIFY_WAIT_SEC)

        if is_running(service):
            log.info(f"[{service}] Attempt {attempt} succeeded — service is running ✓")
            return True

        log.warning(f"[{service}] Attempt {attempt} failed — still not running")
        if attempt < RESTART_ATTEMPTS:
            log.info(f"[{service}] Waiting {RESTART_WAIT_SEC}s before next attempt ...")
            time.sleep(RESTART_WAIT_SEC)

    log.error(f"[{service}] All {RESTART_ATTEMPTS} restart attempts exhausted — manual action required")
    return False

# ── Core logic ────────────────────────────────────────────────────────────────

def check_and_heal(service: str):
    log.info(f"[{service}] Checking ...")

    if is_running(service):
        log.info(f"[{service}] OK — running")
        return

    log.warning(f"[{service}] DOWN — attempting restart ...")
    restarted = restart_service(service)

    if restarted:
        log.info(f"[{service}] Recovered successfully")
    else:
        log.error(f"[{service}] FAILED to recover — please investigate manually")

# ── Runner ────────────────────────────────────────────────────────────────────

def run_once():
    log.info(f"{'='*50}")
    log.info(f"Cycle start | monitoring: {MONITORED_SERVICES}")
    for service in MONITORED_SERVICES:
        try:
            check_and_heal(service)
        except Exception as e:
            log.exception(f"[{service}] Unexpected error: {e}")
    log.info("Cycle complete")

def main():
    parser = argparse.ArgumentParser(description="Service monitor and auto-restart agent")
    parser.add_argument("--loop", action="store_true",
                        help=f"Run forever, sleeping {CHECK_INTERVAL_SEC}s between cycles")
    args = parser.parse_args()

    if args.loop:
        log.info(f"Loop mode — interval: {CHECK_INTERVAL_SEC}s")
        while True:
            run_once()
            log.info(f"Next check in {CHECK_INTERVAL_SEC}s ...")
            time.sleep(CHECK_INTERVAL_SEC)
    else:
        run_once()

if __name__ == "__main__":
    main()
