#!/usr/bin/env python3
"""Telegram bot powered by Claude AI."""

import logging
from collections import defaultdict

import anthropic
from telegram import Update
from telegram.ext import Application, CommandHandler, MessageHandler, filters, ContextTypes

from config import TELEGRAM_BOT_TOKEN, ANTHROPIC_API_KEY

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)

claude = anthropic.Anthropic(api_key=ANTHROPIC_API_KEY)

# Per-chat conversation history: {chat_id: [{"role": ..., "content": ...}]}
_histories: dict[int, list[dict]] = defaultdict(list)

SYSTEM_PROMPT = (
    "You are a helpful assistant embedded in a Telegram bot. "
    "Be concise, friendly, and accurate."
)


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle /start command."""
    chat_id = update.effective_chat.id
    _histories[chat_id].clear()
    await update.message.reply_text(
        "Hello! I'm your Claude-powered Telegram bot. Send me any message and I'll respond. "
        "Use /help to see available commands."
    )


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle /help command."""
    await update.message.reply_text(
        "/start - Start a new conversation\n"
        "/help - Show this help message\n"
        "/reset - Clear conversation history\n"
        "\nJust send any message to chat with Claude!"
    )


async def reset(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Clear conversation history for this chat."""
    chat_id = update.effective_chat.id
    _histories[chat_id].clear()
    await update.message.reply_text("Conversation history cleared. Let's start fresh!")


async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Forward user message to Claude and reply with the response."""
    chat_id = update.effective_chat.id
    user_text = update.message.text

    history = _histories[chat_id]
    history.append({"role": "user", "content": user_text})

    try:
        with claude.messages.stream(
            model="claude-opus-4-6",
            max_tokens=1024,
            system=SYSTEM_PROMPT,
            thinking={"type": "adaptive"},
            messages=history,
        ) as stream:
            response = stream.get_final_message()

        reply = next(
            (block.text for block in response.content if block.type == "text"), ""
        )
        history.append({"role": "assistant", "content": reply})
        await update.message.reply_text(reply)

    except anthropic.APIError as exc:
        logger.error("Claude API error: %s", exc)
        await update.message.reply_text(
            "Sorry, I encountered an error communicating with Claude. Please try again."
        )


def main() -> None:
    """Run the bot."""
    app = Application.builder().token(TELEGRAM_BOT_TOKEN).build()

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("help", help_command))
    app.add_handler(CommandHandler("reset", reset))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))

    logger.info("Bot started. Press Ctrl+C to stop.")
    app.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()
