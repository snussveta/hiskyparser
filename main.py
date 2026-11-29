"""
Main Application Entrypoint.
Orchestrates FastAPI, Telegram Bot, Database, and Background Scheduler.
"""

import asyncio
import logging
import sys
from contextlib import asynccontextmanager

import uvicorn
from fastapi import FastAPI

from bot import bot, dp
from config import BOT_TOKEN, HOST, PORT, WEBAPP_URL
from database import init_db
from scheduler import run_scheduler
from web_app import app as web_api

# Setup logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)],
)
logger = logging.getLogger("hisky_app")


@asynccontextmanager
async def lifespan(app: FastAPI):
    # --- Startup ---
    logger.info("Initializing database...")
    await init_db()

    # Start background scheduler
    logger.info("Launching background price scheduler...")
    scheduler_task = asyncio.create_task(run_scheduler(poll_interval_seconds=30))

    bot_task = None
    if bot and BOT_TOKEN:
        logger.info("Starting Telegram Bot polling...")
        # Delete any existing webhook to ensure polling works smoothly
        try:
            await bot.delete_webhook(drop_pending_updates=False)
        except Exception as e:
            logger.warning("Could not delete webhook: %s", e)

        bot_task = asyncio.create_task(dp.start_polling(bot))
    else:
        logger.warning("=" * 60)
        logger.warning("⚠️  BOT_TOKEN is not set in .env!")
        logger.warning("Telegram Bot is in standby mode.")
        logger.warning(f"Mini App is accessible directly at: http://{HOST}:{PORT}")
        logger.warning("=" * 60)

    logger.info("🚀 HiSky Price Tracker is running on http://%s:%s", HOST, PORT)
    logger.info("📱 Configured Mini App Web URL: %s", WEBAPP_URL)

    yield

    # --- Shutdown ---
    logger.info("Shutting down HiSky Price Tracker...")
    scheduler_task.cancel()
    try:
        await scheduler_task
    except asyncio.CancelledError:
        pass

    if bot_task and bot:
        logger.info("Stopping Telegram Bot...")
        await dp.stop_polling()
        await bot.session.close()

    logger.info("Shutdown complete.")


# Attach lifespan to FastAPI app
web_api.router.lifespan_context = lifespan

if __name__ == "__main__":
    uvicorn.run("main:web_api", host=HOST, port=PORT, reload=False)
