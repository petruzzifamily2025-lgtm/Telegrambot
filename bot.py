#!/usr/bin/env python3
"""Telegram VPN-Abo Bot – main entry point."""

import logging

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.constants import ParseMode
from telegram.ext import (
    Application,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

import database as db
from config import ADMIN_ID, PAYMENT_INFO, TELEGRAM_BOT_TOKEN, VPN_SERVER_HOST
from database import PLANS
from vpn import format_config_as_code, generate_vpn_config

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _plans_keyboard() -> InlineKeyboardMarkup:
    buttons = [
        [InlineKeyboardButton(
            f"{info['emoji']} {info['name']} – {info['price']:.2f}€",
            callback_data=f"plan_{key}",
        )]
        for key, info in PLANS.items()
    ]
    return InlineKeyboardMarkup(buttons)


def _is_admin(user_id: int) -> bool:
    return ADMIN_ID != 0 and user_id == ADMIN_ID


async def _notify_admin(context: ContextTypes.DEFAULT_TYPE, user_id: int, username: str | None, plan_key: str) -> None:
    if not ADMIN_ID:
        return
    plan = PLANS[plan_key]
    name_tag = f"@{username}" if username else f"ID {user_id}"
    keyboard = InlineKeyboardMarkup([
        [
            InlineKeyboardButton("✅ Bestätigen", callback_data=f"admin_approve_{user_id}"),
            InlineKeyboardButton("❌ Ablehnen",   callback_data=f"admin_reject_{user_id}"),
        ]
    ])
    await context.bot.send_message(
        ADMIN_ID,
        f"📬 Neue Abo-Anfrage:\n"
        f"Nutzer: {name_tag}\n"
        f"Plan: {plan['emoji']} {plan['name']} ({plan['price']:.2f}€)\n\n"
        f"Bitte Zahlung prüfen und bestätigen.",
        reply_markup=keyboard,
    )


# ---------------------------------------------------------------------------
# User commands
# ---------------------------------------------------------------------------

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = update.effective_user
    await db.register_user(user.id, user.username, user.first_name)
    await update.message.reply_text(
        f"Hallo {user.first_name}! 👋\n\n"
        "Ich bin dein VPN-Abo-Bot. Hier bekommst du schnell und einfach Zugang zu einem sicheren VPN.\n\n"
        "📋 *Verfügbare Befehle:*\n"
        "/abo – Abo-Pakete ansehen & buchen\n"
        "/meinabo – Aktuellen Abo-Status prüfen\n"
        "/kuendigen – Abo kündigen\n"
        "/hilfe – Hilfe anzeigen",
        parse_mode=ParseMode.MARKDOWN,
    )


async def hilfe(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await update.message.reply_text(
        "📋 *Befehle:*\n\n"
        "/abo – Abo-Pakete ansehen und buchen\n"
        "/meinabo – Deinen aktuellen Abo-Status prüfen\n"
        "/kuendigen – Dein Abo kündigen\n\n"
        "Bei Fragen wende dich an den Support.",
        parse_mode=ParseMode.MARKDOWN,
    )


async def abo(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Show available VPN plans."""
    user = update.effective_user
    await db.register_user(user.id, user.username, user.first_name)

    lines = ["🔒 *VPN-Abo-Pakete*\n"]
    for info in PLANS.values():
        lines.append(f"{info['emoji']} *{info['name']}* – {info['price']:.2f}€\n_{info['description']}_\n")

    await update.message.reply_text(
        "\n".join(lines) + "\nWähle ein Paket:",
        parse_mode=ParseMode.MARKDOWN,
        reply_markup=_plans_keyboard(),
    )


async def meinabo(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Show the user's current subscription status."""
    user_id = update.effective_user.id
    active = await db.get_active_subscription(user_id)

    if active:
        plan = PLANS.get(active["plan"], {})
        end = active["end_date"][:10] if active["end_date"] else "?"
        config_hint = "\nSende /config um deine VPN-Konfiguration erneut abzurufen." if active["vpn_config"] else ""
        await update.message.reply_text(
            f"✅ *Aktives Abo*\n"
            f"Paket: {plan.get('emoji','')} {plan.get('name', active['plan'])}\n"
            f"Gültig bis: {end}"
            f"{config_hint}",
            parse_mode=ParseMode.MARKDOWN,
        )
        return

    pending = await db.get_pending_subscription(user_id)
    if pending:
        await update.message.reply_text(
            "⏳ Deine Abo-Anfrage wird gerade bearbeitet.\n"
            "Du erhältst eine Nachricht, sobald die Zahlung bestätigt wurde."
        )
        return

    await update.message.reply_text(
        "Du hast aktuell kein aktives Abo.\nMit /abo kannst du ein Paket buchen."
    )


async def config_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Re-send the user's VPN config."""
    user_id = update.effective_user.id
    active = await db.get_active_subscription(user_id)
    if not active or not active["vpn_config"]:
        await update.message.reply_text(
            "Kein aktives Abo gefunden. Mit /abo kannst du ein Paket buchen."
        )
        return
    await update.message.reply_text(
        "🔐 *Deine WireGuard-Konfiguration:*\n\n"
        + format_config_as_code(active["vpn_config"]),
        parse_mode=ParseMode.MARKDOWN,
    )


async def kuendigen(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Ask for confirmation before cancelling."""
    user_id = update.effective_user.id
    active = await db.get_active_subscription(user_id)
    pending = await db.get_pending_subscription(user_id)

    if not active and not pending:
        await update.message.reply_text("Du hast kein aktives oder ausstehlendes Abo.")
        return

    keyboard = InlineKeyboardMarkup([
        [
            InlineKeyboardButton("Ja, kündigen", callback_data="confirm_cancel"),
            InlineKeyboardButton("Abbrechen",    callback_data="abort_cancel"),
        ]
    ])
    await update.message.reply_text(
        "⚠️ Möchtest du dein Abo wirklich kündigen?\n"
        "Dein Zugang wird sofort deaktiviert.",
        reply_markup=keyboard,
    )


# ---------------------------------------------------------------------------
# Admin commands
# ---------------------------------------------------------------------------

async def admin_panel(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not _is_admin(update.effective_user.id):
        await update.message.reply_text("Kein Zugriff.")
        return

    pending = await db.get_pending_subscriptions()
    users = await db.get_all_users()

    text = f"🛠 *Admin-Panel*\n\nAusstehende Anfragen: {len(pending)}\nNutzer gesamt: {len(users)}\n\n"

    if pending:
        text += "*Ausstehende Anfragen:*\n"
        for row in pending:
            name = f"@{row['username']}" if row["username"] else row["first_name"]
            plan = PLANS.get(row["plan"], {})
            text += f"• {name} (ID: {row['user_id']}) → {plan.get('name', row['plan'])}\n"
        text += "\nMit /approve USER\\_ID bestätigen."

    await update.message.reply_text(text, parse_mode=ParseMode.MARKDOWN)


async def approve_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not _is_admin(update.effective_user.id):
        await update.message.reply_text("Kein Zugriff.")
        return

    if not context.args:
        await update.message.reply_text("Verwendung: /approve USER_ID")
        return

    try:
        target_id = int(context.args[0])
    except ValueError:
        await update.message.reply_text("Ungültige USER_ID.")
        return

    await _do_approve(context, target_id, update.message)


async def _do_approve(context: ContextTypes.DEFAULT_TYPE, target_id: int, reply_target=None) -> None:
    vpn_config = generate_vpn_config(target_id, VPN_SERVER_HOST)
    success = await db.approve_subscription(target_id, vpn_config)

    if not success:
        msg = f"Keine ausstehende Anfrage für Nutzer {target_id} gefunden."
        if reply_target:
            await reply_target.reply_text(msg)
        return

    # Notify user
    await context.bot.send_message(
        target_id,
        "✅ *Dein Abo ist jetzt aktiv!*\n\n"
        "Hier ist deine WireGuard-Konfiguration:\n\n"
        + format_config_as_code(vpn_config)
        + "\n\nImportiere die Konfiguration in die WireGuard-App und verbinde dich.",
        parse_mode=ParseMode.MARKDOWN,
    )

    if reply_target:
        await reply_target.reply_text(f"✅ Abo für Nutzer {target_id} aktiviert und Konfiguration gesendet.")


async def reject_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not _is_admin(update.effective_user.id):
        await update.message.reply_text("Kein Zugriff.")
        return

    if not context.args:
        await update.message.reply_text("Verwendung: /reject USER_ID")
        return

    try:
        target_id = int(context.args[0])
    except ValueError:
        await update.message.reply_text("Ungültige USER_ID.")
        return

    await db.cancel_subscription(target_id)
    await context.bot.send_message(
        target_id,
        "❌ Deine Abo-Anfrage wurde abgelehnt.\n"
        "Bei Fragen wende dich an den Support.",
    )
    await update.message.reply_text(f"Anfrage von Nutzer {target_id} abgelehnt.")


async def users_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not _is_admin(update.effective_user.id):
        await update.message.reply_text("Kein Zugriff.")
        return

    users = await db.get_all_users()
    if not users:
        await update.message.reply_text("Keine Nutzer vorhanden.")
        return

    lines = ["👥 *Alle Nutzer:*\n"]
    for row in users:
        name = f"@{row['username']}" if row["username"] else row["first_name"]
        status = row["status"] or "–"
        plan_name = PLANS.get(row["plan"] or "", {}).get("name", row["plan"] or "–")
        end = (row["end_date"] or "")[:10] or "–"
        lines.append(f"• {name} ({row['user_id']}): {plan_name} | {status} | bis {end}")

    await update.message.reply_text("\n".join(lines), parse_mode=ParseMode.MARKDOWN)


# ---------------------------------------------------------------------------
# Callback query handler
# ---------------------------------------------------------------------------

async def button_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()
    data = query.data
    user = query.from_user

    # ---- Plan selection ----
    if data.startswith("plan_"):
        plan_key = data[len("plan_"):]
        if plan_key not in PLANS:
            await query.edit_message_text("Ungültiger Plan.")
            return

        plan = PLANS[plan_key]
        await db.register_user(user.id, user.username, user.first_name)
        await db.create_subscription(user.id, plan_key)
        await _notify_admin(context, user.id, user.username, plan_key)

        await query.edit_message_text(
            f"✅ *{plan['emoji']} {plan['name']}* ausgewählt!\n\n"
            f"Preis: *{plan['price']:.2f}€*\n\n"
            f"Bitte überweise den Betrag an:\n{PAYMENT_INFO}\n\n"
            "Verwende als Verwendungszweck: "
            f"`VPN {plan['name']} {user.id}`\n\n"
            "Nach Zahlungseingang erhältst du deine VPN-Konfiguration automatisch.",
            parse_mode=ParseMode.MARKDOWN,
        )

    # ---- Cancel confirmation ----
    elif data == "confirm_cancel":
        cancelled = await db.cancel_subscription(user.id)
        if cancelled:
            await query.edit_message_text(
                "✅ Dein Abo wurde gekündigt.\nDu kannst jederzeit ein neues Abo mit /abo buchen."
            )
        else:
            await query.edit_message_text("Kein aktives Abo gefunden.")

    elif data == "abort_cancel":
        await query.edit_message_text("Kündigung abgebrochen. Dein Abo läuft weiter.")

    # ---- Admin approve / reject from inline button ----
    elif data.startswith("admin_approve_"):
        if not _is_admin(user.id):
            await query.answer("Kein Zugriff.", show_alert=True)
            return
        target_id = int(data[len("admin_approve_"):])
        await _do_approve(context, target_id)
        await query.edit_message_text(
            query.message.text + f"\n\n✅ Genehmigt von {user.first_name}."
        )

    elif data.startswith("admin_reject_"):
        if not _is_admin(user.id):
            await query.answer("Kein Zugriff.", show_alert=True)
            return
        target_id = int(data[len("admin_reject_"):])
        await db.cancel_subscription(target_id)
        await context.bot.send_message(
            target_id,
            "❌ Deine Abo-Anfrage wurde abgelehnt.\nBei Fragen wende dich an den Support.",
        )
        await query.edit_message_text(
            query.message.text + f"\n\n❌ Abgelehnt von {user.first_name}."
        )


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main() -> None:
    """Initialise DB and start the bot."""
    import asyncio
    asyncio.get_event_loop().run_until_complete(db.init_db())

    app = Application.builder().token(TELEGRAM_BOT_TOKEN).build()

    # User commands
    app.add_handler(CommandHandler("start",    start))
    app.add_handler(CommandHandler("hilfe",    hilfe))
    app.add_handler(CommandHandler("help",     hilfe))
    app.add_handler(CommandHandler("abo",      abo))
    app.add_handler(CommandHandler("meinabo",  meinabo))
    app.add_handler(CommandHandler("config",   config_command))
    app.add_handler(CommandHandler("kuendigen", kuendigen))

    # Admin commands
    app.add_handler(CommandHandler("admin",   admin_panel))
    app.add_handler(CommandHandler("approve", approve_command))
    app.add_handler(CommandHandler("reject",  reject_command))
    app.add_handler(CommandHandler("users",   users_command))

    # Inline button callbacks
    app.add_handler(CallbackQueryHandler(button_handler))

    # Fallback: echo unknown text (optional, remove in production)
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, hilfe))

    logger.info("VPN-Abo-Bot gestartet. Ctrl+C zum Beenden.")
    app.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()
