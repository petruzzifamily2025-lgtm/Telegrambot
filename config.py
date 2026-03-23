"""Bot configuration loader."""

import os
from pathlib import Path

from dotenv import load_dotenv

# Load .env if present
load_dotenv(Path(__file__).parent / ".env")

TELEGRAM_BOT_TOKEN: str = os.environ.get("TELEGRAM_BOT_TOKEN", "")
if not TELEGRAM_BOT_TOKEN:
    raise RuntimeError("TELEGRAM_BOT_TOKEN is not configured")

# Telegram user ID of the administrator who approves subscriptions.
# Set ADMIN_ID=123456789 in your .env file.
ADMIN_ID: int = int(os.environ.get("ADMIN_ID", "0"))

# Hostname or IP of your WireGuard VPN server (used in generated configs).
VPN_SERVER_HOST: str = os.environ.get("VPN_SERVER_HOST", "vpn.example.com")

# Payment instructions shown to users after they select a plan.
# Override with PAYMENT_INFO env var for custom instructions.
PAYMENT_INFO: str = os.environ.get(
    "PAYMENT_INFO",
    "PayPal: vpn@example.com\nBetrag + Abo-Typ als Verwendungszweck angeben.",
)
