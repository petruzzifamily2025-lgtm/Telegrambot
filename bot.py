#!/usr/bin/env python3
"""Telegram bot powered by Claude."""

import logging
from collections import defaultdict

import anthropic
from telegram import Update
from telegram.constants import ChatAction
from telegram.ext import Application, CommandHandler, MessageHandler, filters, ContextTypes

from config import TELEGRAM_BOT_TOKEN, ANTHROPIC_API_KEY

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)

claude = anthropic.AsyncAnthropic(api_key=ANTHROPIC_API_KEY)

MODEL = "claude-opus-4-6"
MAX_TOKENS = 16000
SYSTEM_PROMPT = (
    "You are a helpful, concise assistant in a Telegram chat. "
    "Keep responses clear and to the point."
)

# Per-user conversation history: {user_id: [{"role": ..., "content": ...}, ...]}
conversation_history: dict[int, list[dict]] = defaultdict(list)


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle /start command."""
    user_id = update.effective_user.id
    conversation_history[user_id].clear()
    await update.message.reply_text(
        "Hi! I'm Claude, an AI assistant by Anthropic. How can I help you today?\n\n"
        "Use /clear to reset the conversation."
    )


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle /help command."""
    await update.message.reply_text(
        "/start — Start a new conversation\n"
        "/clear — Clear conversation history\n"
        "/help — Show this help message\n\n"
        "Just send any message to chat with Claude!"
    )


async def clear_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle /clear command — reset conversation history."""
    user_id = update.effective_user.id
    conversation_history[user_id].clear()
    await update.message.reply_text("Conversation history cleared. Starting fresh!")


async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle user messages by forwarding them to Claude and streaming the reply."""
    user_id = update.effective_user.id
    user_text = update.message.text

    # Show typing indicator
    await update.message.chat.send_action(ChatAction.TYPING)

    history = conversation_history[user_id]
    history.append({"role": "user", "content": user_text})

    try:
        reply_parts: list[str] = []
        async with claude.messages.stream(
            model=MODEL,
            max_tokens=MAX_TOKENS,
            system=SYSTEM_PROMPT,
            messages=history,
            thinking={"type": "adaptive"},
        ) as stream:
            async for text in stream.text_stream:
                reply_parts.append(text)

        reply = "".join(reply_parts)
        history.append({"role": "assistant", "content": reply})

        # Telegram message limit is 4096 chars — split if needed
        for chunk in _split_text(reply, 4096):
            await update.message.reply_text(chunk)

    except anthropic.APIStatusError as exc:
        logger.error("Claude API error: %s", exc)
        history.pop()  # remove the unanswered user message
        await update.message.reply_text(
            "Sorry, I encountered an error talking to Claude. Please try again."
        )


def _split_text(text: str, max_length: int) -> list[str]:
    """Split text into chunks no longer than max_length."""
    if len(text) <= max_length:
        return [text]
    chunks = []
    while text:
        chunks.append(text[:max_length])
        text = text[max_length:]
    return chunks


def main() -> None:
    """Run the bot."""
    app = Application.builder().token(TELEGRAM_BOT_TOKEN).build()

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("help", help_command))
    app.add_handler(CommandHandler("clear", clear_command))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))

    logger.info("Claude-powered Telegram bot started. Press Ctrl+C to stop.")
    app.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()
