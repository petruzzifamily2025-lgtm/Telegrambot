"""VPN configuration generation utilities."""

import base64
import secrets


def generate_vpn_config(user_id: int, server_host: str) -> str:
    """Generate a WireGuard config file for the given user.

    In production, replace this with your VPN management API calls
    (e.g. WireGuard API, Outline, or OpenVPN server automation).
    """
    private_key = base64.b64encode(secrets.token_bytes(32)).decode()

    # Derive a stable /32 address from user_id (simple, deterministic)
    octet3 = ((user_id >> 8) & 0xFF) or 1
    octet4 = (user_id & 0xFF) or 1

    config = (
        "[Interface]\n"
        f"PrivateKey = {private_key}\n"
        f"Address = 10.8.{octet3}.{octet4}/32\n"
        "DNS = 1.1.1.1, 8.8.8.8\n"
        "\n"
        "[Peer]\n"
        "# Dein VPN-Server – bitte Server-PublicKey eintragen\n"
        "PublicKey = <SERVER_PUBLIC_KEY>\n"
        f"Endpoint = {server_host}:51820\n"
        "AllowedIPs = 0.0.0.0/0, ::/0\n"
        "PersistentKeepalive = 25\n"
    )
    return config


def format_config_as_code(config: str) -> str:
    """Wrap config in a Markdown code block for Telegram."""
    return f"```\n{config}\n```"
