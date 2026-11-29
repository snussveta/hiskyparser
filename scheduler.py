"""
Background Price Checker and Notification Scheduler.
Handles scheduled checks with request deduplication to avoid hitting HiSky repeatedly.
"""

import asyncio
import logging
from collections import defaultdict
from typing import Dict, List, Any, Tuple

from bot import send_price_change_alert
from database import (
    get_due_subscriptions,
    update_subscription_check,
    get_price_history,
)
from hisky_scraper import fetch_flight_price

logger = logging.getLogger(__name__)


async def check_due_subscriptions_once():
    """Performs a single checking pass for all subscriptions currently due."""
    due_subs = await get_due_subscriptions()
    if not due_subs:
        return

    logger.info("Found %d subscriptions due for check", len(due_subs))

    # Group subscriptions by unique flight query to deduplicate HiSky requests
    # Key: (origin, destination, departure_date, return_date, currency)
    grouped: Dict[Tuple, List[Dict[str, Any]]] = defaultdict(list)
    for sub in due_subs:
        key = (
            sub["origin"],
            sub["destination"],
            sub["departure_date"],
            sub.get("return_date") or "",
            sub.get("currency", "EUR"),
        )
        grouped[key].append(sub)

    logger.info("Deduplicated %d subscriptions into %d unique requests", len(due_subs), len(grouped))

    for (origin, dest, dep_date, ret_date, curr), subs_list in grouped.items():
        try:
            logger.info("Checking HiSky flight: %s -> %s on %s (ret: %s, curr: %s)", origin, dest, dep_date, ret_date or "none", curr)
            result = await fetch_flight_price(
                origin=origin,
                destination=dest,
                departure_date=dep_date,
                return_date=ret_date if ret_date else None,
                currency=curr,
            )

            new_price = result.get("price")
            status_str = result.get("status", "AVAILABLE")

            # Process all subscribers for this flight
            for sub in subs_list:
                old_price = sub.get("current_price")
                interval = sub.get("interval_minutes", 60)

                # Update DB with latest check
                await update_subscription_check(
                    sub_id=sub["id"],
                    new_price=new_price,
                    status=status_str if result.get("available") else "no_flights",
                    interval_minutes=interval,
                )

                # Price changed condition: old_price was None or price differs by more than 0.01
                if new_price is not None:
                    price_changed = old_price is None or abs(new_price - old_price) >= 0.01
                    if price_changed:
                        history = await get_price_history(sub["id"], limit=5)
                        logger.info(
                            "Price changed for sub #%d (user %s): %s -> %s %s. Sending alert...",
                            sub["id"], sub["user_id"], old_price, new_price, curr
                        )
                        await send_price_change_alert(
                            subscription=sub,
                            old_price=old_price,
                            new_price=new_price,
                            price_history=history,
                        )

            # Small polite delay between different routes to be respectful to HiSky servers
            await asyncio.sleep(1.0)

        except Exception as e:
            logger.exception("Error during batch check for %s->%s: %s", origin, dest, e)


async def run_scheduler(poll_interval_seconds: int = 30):
    """Infinite background loop running checks at poll_interval_seconds."""
    logger.info("Starting background price check scheduler (poll interval: %ds)...", poll_interval_seconds)
    while True:
        try:
            await check_due_subscriptions_once()
        except asyncio.CancelledError:
            logger.info("Scheduler task cancelled.")
            break
        except Exception as e:
            logger.exception("Error in scheduler loop: %s", e)

        await asyncio.sleep(poll_interval_seconds)
