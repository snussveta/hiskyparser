"""
Database layer for HiSky Price Tracker.
Uses SQLite with aiosqlite in WAL mode for high concurrency and speed.
"""

import logging
from contextlib import asynccontextmanager
from datetime import datetime, timedelta
from typing import List, Optional, Dict, Any, AsyncGenerator

import aiosqlite
from config import DB_PATH

logger = logging.getLogger(__name__)


@asynccontextmanager
async def get_db() -> AsyncGenerator[aiosqlite.Connection, None]:
    async with aiosqlite.connect(DB_PATH) as conn:
        conn.row_factory = aiosqlite.Row
        await conn.execute("PRAGMA journal_mode=WAL;")
        await conn.execute("PRAGMA synchronous=NORMAL;")
        await conn.execute("PRAGMA foreign_keys=ON;")
        yield conn


async def init_db() -> None:
    """Initializes tables and indices."""
    async with get_db() as conn:
        await conn.executescript("""
        CREATE TABLE IF NOT EXISTS users (
            telegram_id INTEGER PRIMARY KEY,
            username TEXT,
            first_name TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );

        CREATE TABLE IF NOT EXISTS subscriptions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            origin TEXT NOT NULL,
            destination TEXT NOT NULL,
            departure_date TEXT NOT NULL,
            return_date TEXT,
            is_roundtrip INTEGER DEFAULT 0,
            currency TEXT DEFAULT 'EUR',
            interval_minutes INTEGER DEFAULT 60,
            current_price REAL,
            min_price REAL,
            status TEXT DEFAULT 'active',
            last_checked_at TIMESTAMP,
            next_check_at TIMESTAMP,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (user_id) REFERENCES users (telegram_id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS price_history (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            subscription_id INTEGER NOT NULL,
            price REAL NOT NULL,
            currency TEXT DEFAULT 'EUR',
            status TEXT,
            recorded_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (subscription_id) REFERENCES subscriptions (id) ON DELETE CASCADE
        );

        CREATE INDEX IF NOT EXISTS idx_subs_user ON subscriptions(user_id);
        CREATE INDEX IF NOT EXISTS idx_subs_next_check ON subscriptions(next_check_at, status);
        CREATE INDEX IF NOT EXISTS idx_price_hist_sub ON price_history(subscription_id, recorded_at);
        """)
        await conn.commit()
    logger.info("Database initialized at %s", DB_PATH)


async def get_or_create_user(
    telegram_id: int, username: Optional[str] = None, first_name: Optional[str] = None
) -> Dict[str, Any]:
    async with get_db() as conn:
        async with conn.execute("SELECT * FROM users WHERE telegram_id = ?", (telegram_id,)) as cursor:
            row = await cursor.fetchone()
            if row:
                return dict(row)

        await conn.execute(
            "INSERT INTO users (telegram_id, username, first_name) VALUES (?, ?, ?)",
            (telegram_id, username, first_name),
        )
        await conn.commit()
        return {"telegram_id": telegram_id, "username": username, "first_name": first_name}


async def create_subscription(
    user_id: int,
    origin: str,
    destination: str,
    departure_date: str,
    return_date: Optional[str] = None,
    currency: str = "EUR",
    interval_minutes: int = 60,
    initial_price: Optional[float] = None,
    status: str = "active",
) -> int:
    is_roundtrip = 1 if return_date and return_date.strip() else 0
    now = datetime.utcnow()
    next_check = now + timedelta(minutes=max(10, interval_minutes))

    async with get_db() as conn:
        cursor = await conn.execute(
            """
            INSERT INTO subscriptions (
                user_id, origin, destination, departure_date, return_date,
                is_roundtrip, currency, interval_minutes, current_price,
                min_price, status, last_checked_at, next_check_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                user_id,
                origin.upper(),
                destination.upper(),
                departure_date,
                return_date,
                is_roundtrip,
                currency.upper(),
                max(10, interval_minutes),
                initial_price,
                initial_price,
                status,
                now.isoformat(),
                next_check.isoformat(),
            ),
        )
        sub_id = cursor.lastrowid
        if initial_price is not None:
            await conn.execute(
                """
                INSERT INTO price_history (subscription_id, price, currency, status, recorded_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (sub_id, initial_price, currency.upper(), status, now.isoformat()),
            )
        await conn.commit()
        return sub_id


async def get_user_subscriptions(user_id: int) -> List[Dict[str, Any]]:
    async with get_db() as conn:
        async with conn.execute(
            "SELECT * FROM subscriptions WHERE user_id = ? ORDER BY id DESC",
            (user_id,),
        ) as cursor:
            rows = await cursor.fetchall()
            return [dict(r) for r in rows]


async def get_subscription(sub_id: int) -> Optional[Dict[str, Any]]:
    async with get_db() as conn:
        async with conn.execute("SELECT * FROM subscriptions WHERE id = ?", (sub_id,)) as cursor:
            row = await cursor.fetchone()
            return dict(row) if row else None


async def delete_subscription(sub_id: int, user_id: Optional[int] = None) -> bool:
    async with get_db() as conn:
        if user_id is not None:
            cursor = await conn.execute(
                "DELETE FROM subscriptions WHERE id = ? AND user_id = ?",
                (sub_id, user_id),
            )
        else:
            cursor = await conn.execute("DELETE FROM subscriptions WHERE id = ?", (sub_id,))
        await conn.commit()
        return cursor.rowcount > 0


async def get_due_subscriptions() -> List[Dict[str, Any]]:
    now_str = datetime.utcnow().isoformat()
    async with get_db() as conn:
        async with conn.execute(
            """
            SELECT * FROM subscriptions
            WHERE status = 'active' AND (next_check_at IS NULL OR next_check_at <= ?)
            ORDER BY next_check_at ASC
            LIMIT 50
            """,
            (now_str,),
        ) as cursor:
            rows = await cursor.fetchall()
            return [dict(r) for r in rows]


async def update_subscription_check(
    sub_id: int,
    new_price: Optional[float],
    status: str,
    interval_minutes: int,
) -> None:
    now = datetime.utcnow()
    next_check = now + timedelta(minutes=max(10, interval_minutes))

    async with get_db() as conn:
        sub = await get_subscription(sub_id)
        if not sub:
            return

        min_price = sub.get("min_price")
        if new_price is not None:
            if min_price is None or new_price < min_price:
                min_price = new_price

        await conn.execute(
            """
            UPDATE subscriptions
            SET current_price = ?,
                min_price = ?,
                status = ?,
                last_checked_at = ?,
                next_check_at = ?
            WHERE id = ?
            """,
            (new_price, min_price, status, now.isoformat(), next_check.isoformat(), sub_id),
        )

        if new_price is not None:
            await conn.execute(
                """
                INSERT INTO price_history (subscription_id, price, currency, status, recorded_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (sub_id, new_price, sub.get("currency", "EUR"), status, now.isoformat()),
            )
        await conn.commit()


async def get_price_history(sub_id: int, limit: int = 10) -> List[Dict[str, Any]]:
    async with get_db() as conn:
        async with conn.execute(
            """
            SELECT price, currency, status, recorded_at
            FROM price_history
            WHERE subscription_id = ?
            ORDER BY recorded_at DESC
            LIMIT ?
            """,
            (sub_id, limit),
        ) as cursor:
            rows = await cursor.fetchall()
            return [dict(r) for r in rows]
