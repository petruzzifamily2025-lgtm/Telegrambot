#!/usr/bin/env python3
"""
Telegram Claude Plugin — MCP server exposing Telegram Bot API as Claude Code tools.

Activated via:  claude --channels plugin:telegram@claude-plugins-official
Registered in:  .claude/settings.json under mcpServers
"""

import asyncio
import json
import logging
import os
from pathlib import Path

import httpx
from dotenv import load_dotenv
from mcp.server import Server
from mcp.server.stdio import stdio_server
from mcp.types import TextContent, Tool

load_dotenv(Path(__file__).parent / ".env")

BOT_TOKEN: str = os.environ.get("TELEGRAM_BOT_TOKEN", "")
if not BOT_TOKEN:
    raise RuntimeError("TELEGRAM_BOT_TOKEN is not set")

BASE_URL = f"https://api.telegram.org/bot{BOT_TOKEN}"

logging.basicConfig(level=logging.WARNING)
logger = logging.getLogger("telegram-plugin")

server = Server("telegram-plugin")


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

async def _tg(method: str, **params) -> dict:
    """Call a Telegram Bot API method and return the result dict."""
    async with httpx.AsyncClient(timeout=20) as client:
        resp = await client.post(f"{BASE_URL}/{method}", json={k: v for k, v in params.items() if v is not None})
        resp.raise_for_status()
        data = resp.json()
    if not data.get("ok"):
        raise RuntimeError(f"Telegram API error: {data.get('description', data)}")
    return data["result"]


def _fmt(obj) -> str:
    return json.dumps(obj, ensure_ascii=False, indent=2)


# ---------------------------------------------------------------------------
# Tool definitions
# ---------------------------------------------------------------------------

@server.list_tools()
async def list_tools() -> list[Tool]:
    return [
        Tool(
            name="telegram_get_me",
            description="Return information about this Telegram bot (username, id, name).",
            inputSchema={"type": "object", "properties": {}, "required": []},
        ),
        Tool(
            name="telegram_send_message",
            description="Send a text message to a Telegram chat.",
            inputSchema={
                "type": "object",
                "properties": {
                    "chat_id": {
                        "type": ["integer", "string"],
                        "description": "The target chat id or @username.",
                    },
                    "text": {
                        "type": "string",
                        "description": "Message text (Markdown supported).",
                    },
                    "parse_mode": {
                        "type": "string",
                        "enum": ["Markdown", "HTML"],
                        "description": "Optional parse mode.",
                    },
                },
                "required": ["chat_id", "text"],
            },
        ),
        Tool(
            name="telegram_get_updates",
            description="Fetch the most recent incoming messages/updates for the bot.",
            inputSchema={
                "type": "object",
                "properties": {
                    "limit": {
                        "type": "integer",
                        "description": "Max number of updates to return (1-100, default 20).",
                        "default": 20,
                    },
                },
                "required": [],
            },
        ),
        Tool(
            name="telegram_get_chat",
            description="Get information about a chat (group, channel, or user).",
            inputSchema={
                "type": "object",
                "properties": {
                    "chat_id": {
                        "type": ["integer", "string"],
                        "description": "Chat id or @username.",
                    },
                },
                "required": ["chat_id"],
            },
        ),
        Tool(
            name="telegram_send_photo",
            description="Send a photo to a Telegram chat via a public URL.",
            inputSchema={
                "type": "object",
                "properties": {
                    "chat_id": {
                        "type": ["integer", "string"],
                        "description": "The target chat id or @username.",
                    },
                    "photo": {
                        "type": "string",
                        "description": "Public URL of the photo to send.",
                    },
                    "caption": {
                        "type": "string",
                        "description": "Optional caption for the photo.",
                    },
                },
                "required": ["chat_id", "photo"],
            },
        ),
        Tool(
            name="telegram_delete_message",
            description="Delete a message from a chat.",
            inputSchema={
                "type": "object",
                "properties": {
                    "chat_id": {
                        "type": ["integer", "string"],
                        "description": "Chat id or @username.",
                    },
                    "message_id": {
                        "type": "integer",
                        "description": "ID of the message to delete.",
                    },
                },
                "required": ["chat_id", "message_id"],
            },
        ),
    ]


# ---------------------------------------------------------------------------
# Tool call handler
# ---------------------------------------------------------------------------

@server.call_tool()
async def call_tool(name: str, arguments: dict) -> list[TextContent]:
    try:
        if name == "telegram_get_me":
            result = await _tg("getMe")
            return [TextContent(type="text", text=_fmt(result))]

        elif name == "telegram_send_message":
            result = await _tg(
                "sendMessage",
                chat_id=arguments["chat_id"],
                text=arguments["text"],
                parse_mode=arguments.get("parse_mode"),
            )
            return [TextContent(type="text", text=_fmt(result))]

        elif name == "telegram_get_updates":
            limit = arguments.get("limit", 20)
            result = await _tg("getUpdates", limit=limit)
            return [TextContent(type="text", text=_fmt(result))]

        elif name == "telegram_get_chat":
            result = await _tg("getChat", chat_id=arguments["chat_id"])
            return [TextContent(type="text", text=_fmt(result))]

        elif name == "telegram_send_photo":
            result = await _tg(
                "sendPhoto",
                chat_id=arguments["chat_id"],
                photo=arguments["photo"],
                caption=arguments.get("caption"),
            )
            return [TextContent(type="text", text=_fmt(result))]

        elif name == "telegram_delete_message":
            result = await _tg(
                "deleteMessage",
                chat_id=arguments["chat_id"],
                message_id=arguments["message_id"],
            )
            return [TextContent(type="text", text=_fmt({"deleted": result}))]

        else:
            return [TextContent(type="text", text=f"Unknown tool: {name}")]

    except Exception as exc:
        return [TextContent(type="text", text=f"Error: {exc}")]


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

async def _main():
    async with stdio_server() as (read_stream, write_stream):
        await server.run(read_stream, write_stream, server.create_initialization_options())


if __name__ == "__main__":
    asyncio.run(_main())
