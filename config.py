"""
Configuration settings for the Autonomous HCAI Compliance Engine.
"""

import os
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

# Project root
BASE_DIR = Path(__file__).parent

# Data directories
DATA_DIR = BASE_DIR / "data"
OUTPUT_DIR = BASE_DIR / "output"
CHROMA_DB_DIR = BASE_DIR / "chroma_db"

# Directories are NOT created here. Importing a module must not touch the
# filesystem: a container with a read-only root, or an unwritable BASE_DIR,
# would fail at `import config` — before argument parsing, so even `--help`
# would die with a traceback. The writers create what they need instead:
# ReportWriter.__init__ mkdirs OUTPUT_DIR, and ChromaDB creates its own store.


def _int_env(name: str, default: int) -> int:
    """Read an integer setting without raising at import time.

    A malformed value falls back to the default here and is reported properly
    by ``Settings.problems()`` / ``main.py doctor``, which can name the
    variable and the bad value. Raising at import would surface the same
    mistake as an opaque ValueError with no context.
    """
    try:
        return int(os.getenv(name, str(default)))
    except (TypeError, ValueError):
        return default

# Anthropic API
ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY", "")
CLAUDE_MODEL = os.getenv("CLAUDE_MODEL", "claude-sonnet-4-6")

# Compliance engine settings
HCAI_RULES_FILE = DATA_DIR / "hcai_rules.json"
TITLE24_REFS_FILE = DATA_DIR / "title24_references.json"
PINS_FILE = DATA_DIR / "pins_cans.json"
STANDARD_COMMENTS_FILE = DATA_DIR / "hcai_standard_comments.json"

# Severity levels
SEVERITY_LEVELS = ["Critical", "High", "Medium", "Low"]

SEVERITY_COLORS = {
    "Critical": "#E53E3E",
    "High":     "#DD6B20",
    "Medium":   "#D69E2E",
    "Low":      "#38A169",
}

# RAG settings
RAG_TOP_K = 5
RAG_COLLECTION_NAME = "hcai_compliance_kb"

# Parser settings
SUPPORTED_EXTENSIONS = [".pdf", ".dwg", ".dxf"]
MAX_PDF_PAGES = 500

# Supabase
SUPABASE_URL         = os.getenv("SUPABASE_URL", "")
SUPABASE_ANON_KEY    = os.getenv("SUPABASE_ANON_KEY", "")
SUPABASE_SERVICE_KEY = os.getenv("SUPABASE_SERVICE_KEY", "")

# blueprintIQ rules API (replaces local JSON when set)
BLUEPRINTIQ_API_URL  = os.getenv("BLUEPRINTIQ_API_URL", "")   # e.g. https://api.blueprintiq.net
BLUEPRINTIQ_API_KEY  = os.getenv("BLUEPRINTIQ_API_KEY", "")

# Monitoring / alerting
ALERT_WEBHOOK_URL  = os.getenv("ALERT_WEBHOOK_URL", "")    # Slack or Teams incoming webhook
ALERT_EMAIL_FROM   = os.getenv("ALERT_EMAIL_FROM", "")
ALERT_EMAIL_TO     = os.getenv("ALERT_EMAIL_TO", "")
ALERT_SMTP_HOST    = os.getenv("ALERT_SMTP_HOST", "smtp.gmail.com")
ALERT_SMTP_PORT    = _int_env("ALERT_SMTP_PORT", 587)
ALERT_SMTP_USER    = os.getenv("ALERT_SMTP_USER", "")
ALERT_SMTP_PASS    = os.getenv("ALERT_SMTP_PASS", "")

# Batch processing
BATCH_MAX_WORKERS  = _int_env("BATCH_MAX_WORKERS", 4)
BATCH_CHUNK_SIZE   = _int_env("BATCH_CHUNK_SIZE", 10)
