"""Database layer for VPN subscription management."""

import aiosqlite
from datetime import datetime, timedelta
from pathlib import Path

DB_PATH = Path(__file__).parent / "vpn_bot.db"

PLANS: dict[str, dict] = {
    "monthly": {
        "name": "Monats-Abo",
        "duration_days": 30,
        "price": 5.99,
        "emoji": "📅",
        "description": "30 Tage VPN-Zugang",
    },
    "quarterly": {
        "name": "3-Monats-Abo",
        "duration_days": 90,
        "price": 14.99,
        "emoji": "🗓️",
        "description": "90 Tage VPN-Zugang (spare 17%)",
    },
    "yearly": {
        "name": "Jahres-Abo",
        "duration_days": 365,
        "price": 49.99,
        "emoji": "🏆",
        "description": "365 Tage VPN-Zugang (spare 30%)",
    },
}


async def init_db() -> None:
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("""
            CREATE TABLE IF NOT EXISTS users (
                user_id    INTEGER PRIMARY KEY,
                username   TEXT,
                first_name TEXT,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS subscriptions (
                id           INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id      INTEGER NOT NULL,
                plan         TEXT    NOT NULL,
                status       TEXT    NOT NULL DEFAULT 'pending',
                start_date   TEXT,
                end_date     TEXT,
                vpn_config   TEXT,
                requested_at TEXT    DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (user_id) REFERENCES users (user_id)
            )
        """)
        await db.commit()


async def register_user(user_id: int, username: str | None, first_name: str) -> None:
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "INSERT OR IGNORE INTO users (user_id, username, first_name) VALUES (?, ?, ?)",
            (user_id, username, first_name),
        )
        await db.commit()


async def create_subscription(user_id: int, plan: str) -> int:
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "UPDATE subscriptions SET status = 'cancelled' WHERE user_id = ? AND status = 'pending'",
            (user_id,),
        )
        cursor = await db.execute(
            "INSERT INTO subscriptions (user_id, plan) VALUES (?, ?)",
            (user_id, plan),
        )
        await db.commit()
        return cursor.lastrowid  # type: ignore[return-value]


async def get_active_subscription(user_id: int) -> aiosqlite.Row | None:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cursor = await db.execute(
            "SELECT * FROM subscriptions WHERE user_id = ? AND status = 'active' ORDER BY end_date DESC LIMIT 1",
            (user_id,),
        )
        return await cursor.fetchone()


async def get_pending_subscription(user_id: int) -> aiosqlite.Row | None:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cursor = await db.execute(
            "SELECT * FROM subscriptions WHERE user_id = ? AND status = 'pending' ORDER BY requested_at DESC LIMIT 1",
            (user_id,),
        )
        return await cursor.fetchone()


async def approve_subscription(user_id: int, vpn_config: str) -> bool:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cursor = await db.execute(
            "SELECT * FROM subscriptions WHERE user_id = ? AND status = 'pending' ORDER BY requested_at DESC LIMIT 1",
            (user_id,),
        )
        sub = await cursor.fetchone()
        if not sub:
            return False

        duration = PLANS[sub["plan"]]["duration_days"]
        start = datetime.now()
        end = start + timedelta(days=duration)

        await db.execute(
            """UPDATE subscriptions
               SET status = 'active', start_date = ?, end_date = ?, vpn_config = ?
               WHERE id = ?""",
            (start.isoformat(), end.isoformat(), vpn_config, sub["id"]),
        )
        await db.commit()
        return True


async def cancel_subscription(user_id: int) -> bool:
    async with aiosqlite.connect(DB_PATH) as db:
        result = await db.execute(
            "UPDATE subscriptions SET status = 'cancelled' WHERE user_id = ? AND status IN ('active', 'pending')",
            (user_id,),
        )
        await db.commit()
        return result.rowcount > 0


async def get_all_users() -> list[aiosqlite.Row]:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cursor = await db.execute("""
            SELECT u.user_id, u.username, u.first_name, s.plan, s.status, s.end_date
            FROM users u
            LEFT JOIN subscriptions s ON u.user_id = s.user_id
                AND s.id = (SELECT MAX(id) FROM subscriptions WHERE user_id = u.user_id)
            ORDER BY u.created_at DESC
        """)
        return await cursor.fetchall()


async def get_pending_subscriptions() -> list[aiosqlite.Row]:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cursor = await db.execute("""
            SELECT s.*, u.username, u.first_name
            FROM subscriptions s
            JOIN users u ON s.user_id = u.user_id
            WHERE s.status = 'pending'
            ORDER BY s.requested_at ASC
        """)
        return await cursor.fetchall()
