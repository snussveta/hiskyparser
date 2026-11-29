"""
FastAPI Web Application and REST API.
Serves the Telegram Mini App and endpoints for managing subscriptions.
"""

import logging
from pathlib import Path
from typing import Optional, List, Dict, Any

from fastapi import FastAPI, HTTPException, Query, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from airports import AIRPORTS, get_airport_name
from database import (
    get_or_create_user,
    create_subscription,
    get_user_subscriptions,
    get_subscription,
    delete_subscription,
    get_price_history,
)
from frontend import HTML_PAGE, JS_CODE, CSS_CODE
from hisky_scraper import fetch_flight_price, normalize_date

logger = logging.getLogger(__name__)

STATIC_DIR = Path(__file__).resolve().parent / "static"

app = FastAPI(
    title="HiSky Flight Price Tracker",
    description="Telegram Mini App and API for HiSky Flight Tracking",
    version="1.0.0",
)

# CORS middleware for WebApp access
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Mount static folder if it exists
if STATIC_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


@app.get("/", response_class=HTMLResponse)
async def root():
    """Serves the self-contained Mini App HTML interface."""
    return HTMLResponse(content=HTML_PAGE, status_code=200)


@app.get("/app.js")
@app.get("/static/app.js")
async def get_app_js():
    """Serves app.js client script."""
    return Response(content=JS_CODE, media_type="application/javascript")


@app.get("/style.css")
@app.get("/static/style.css")
async def get_style_css():
    """Serves style.css stylesheet."""
    return Response(content=CSS_CODE, media_type="text/css")


@app.get("/api/health")
async def health_check():
    """Health check endpoint for Render/Railway/Fly.io."""
    return {"status": "ok", "app": "HiSky Tracker"}


@app.get("/api/airports")
async def get_airports():
    """Returns the directory of HiSky destinations."""
    return AIRPORTS


@app.get("/api/check_flight")
async def check_flight(
    origin: str = Query(..., min_length=3, max_length=4),
    destination: str = Query(..., min_length=3, max_length=4),
    departure_date: str = Query(...),
    return_date: Optional[str] = Query(None),
    currency: str = Query("EUR"),
):
    """Instant live price check on HiSky without saving."""
    if origin.upper() == destination.upper():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Город вылета и прилёта не могут совпадать",
        )

    result = await fetch_flight_price(
        origin=origin,
        destination=destination,
        departure_date=departure_date,
        return_date=return_date,
        currency=currency,
    )
    return result


@app.get("/api/subscriptions")
async def list_subscriptions(user_id: int = Query(...)):
    """Lists all active and past subscriptions for a given Telegram user."""
    subs = await get_user_subscriptions(user_id)
    return subs


class CreateSubscriptionRequest(BaseModel):
    user_id: int
    username: Optional[str] = None
    first_name: Optional[str] = None
    origin: str = Field(..., min_length=3, max_length=4)
    destination: str = Field(..., min_length=3, max_length=4)
    departure_date: str
    return_date: Optional[str] = None
    currency: str = "EUR"
    interval_minutes: int = Field(default=60, ge=10, le=1440)


@app.post("/api/subscriptions", status_code=status.HTTP_201_CREATED)
async def add_subscription(req: CreateSubscriptionRequest):
    """Creates a new flight price tracking subscription."""
    if req.origin.upper() == req.destination.upper():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Город вылета и назначения должны различаться",
        )

    # Ensure user exists in db
    await get_or_create_user(
        telegram_id=req.user_id,
        username=req.username,
        first_name=req.first_name,
    )

    # Normalize dates to DD.MM.YYYY
    norm_dep_date = normalize_date(req.departure_date)
    norm_ret_date = normalize_date(req.return_date) if req.return_date else None

    # Perform initial price check
    check_result = await fetch_flight_price(
        origin=req.origin,
        destination=req.destination,
        departure_date=norm_dep_date,
        return_date=norm_ret_date,
        currency=req.currency,
    )

    initial_price = check_result.get("price")
    sub_status = "active"
    if not check_result.get("available"):
        sub_status = "no_flights" if check_result.get("status") == "NO_FLIGHTS" else "active"

    sub_id = await create_subscription(
        user_id=req.user_id,
        origin=req.origin,
        destination=req.destination,
        departure_date=norm_dep_date,
        return_date=norm_ret_date,
        currency=req.currency,
        interval_minutes=req.interval_minutes,
        initial_price=initial_price,
        status=sub_status,
    )

    created_sub = await get_subscription(sub_id)
    return {
        "success": True,
        "subscription": created_sub,
        "check_result": check_result,
    }


@app.delete("/api/subscriptions/{sub_id}")
async def remove_subscription(sub_id: int, user_id: int = Query(...)):
    """Deletes a subscription for a given user."""
    success = await delete_subscription(sub_id=sub_id, user_id=user_id)
    if not success:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Подписка не найдена или принадлежит другому пользователю",
        )
    return {"success": True, "deleted_id": sub_id}


@app.get("/api/subscriptions/{sub_id}/history")
async def get_history(sub_id: int, limit: int = Query(10, le=50)):
    """Returns price history for a given subscription."""
    history = await get_price_history(sub_id=sub_id, limit=limit)
    return history
