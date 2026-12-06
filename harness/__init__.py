"""CMPE586 harness: mini-swe-agent loop on the host, Harbor sandbox for commands (see README.md)."""

import os

# Read by mini-swe-agent at import / call time; set before any `minisweagent` import.
os.environ.setdefault("MSWEA_SILENT_STARTUP", "1")
os.environ.setdefault("MSWEA_MODEL_RETRY_STOP_AFTER_ATTEMPT", "5")
