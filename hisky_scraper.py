"""
HiSky Flight Price Scraper.
Fetches real-time flight prices and availability using the HiSky booking engine.
"""

import logging
import re
from datetime import datetime
from typing import Optional, Dict, Any, List
from urllib.parse import urlencode

import httpx

logger = logging.getLogger(__name__)

HISKY_DEEPLINK_URL = "https://booking.hisky.aero/VARS/Public/deeplink.aspx"

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/124.0.0.0 Safari/537.36"
)

HEADERS = {
    "User-Agent": USER_AGENT,
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9,ru;q=0.8,ro;q=0.7",
    "Cache-Control": "no-cache",
    "Pragma": "no-cache",
}


def normalize_date(date_str: str) -> str:
    """
    Normalizes a date string to DD.MM.YYYY format expected by HiSky.
    Accepts: 'YYYY-MM-DD', 'DD.MM.YYYY', 'DD/MM/YYYY'.
    """
    date_str = date_str.strip()
    if "-" in date_str:
        # e.g. 2026-12-25
        dt = datetime.strptime(date_str, "%Y-%m-%d")
        return dt.strftime("%d.%m.%Y")
    elif "/" in date_str:
        parts = date_str.split("/")
        if len(parts[0]) == 4:
            dt = datetime.strptime(date_str, "%Y/%m/%d")
        else:
            dt = datetime.strptime(date_str, "%d/%m/%Y")
        return dt.strftime("%d.%m.%Y")
    elif "." in date_str:
        parts = date_str.split(".")
        if len(parts[0]) == 4:
            dt = datetime.strptime(date_str, "%Y.%m.%d")
            return dt.strftime("%d.%m.%Y")
        return date_str
    return date_str


def build_booking_url(
    origin: str,
    destination: str,
    departure_date: str,
    return_date: Optional[str] = None,
    currency: str = "EUR",
) -> str:
    """
    Builds the direct official HiSky booking deeplink URL.
    """
    dep_date = normalize_date(departure_date)
    is_roundtrip = bool(return_date and return_date.strip())

    params: Dict[str, str] = {
        "TripType": "roundtrip" if is_roundtrip else "oneway",
        "UserLanguage": "en",
        "Adult": "1",
        "Child": "0",
        "InfantLap": "0",
        "UserCurrency": currency.upper(),
        "Origin1": origin.upper(),
        "Destination1": destination.upper(),
        "DepartureDate1": dep_date,
    }

    if is_roundtrip and return_date:
        ret_date = normalize_date(return_date)
        params["Origin2"] = destination.upper()
        params["Destination2"] = origin.upper()
        params["DepartureDate2"] = ret_date

    return f"{HISKY_DEEPLINK_URL}?{urlencode(params)}"


def parse_flight_page(html: str, currency: str = "EUR") -> Dict[str, Any]:
    """
    Parses the FlightCal.aspx response HTML to extract price, status, and fare classes.
    """
    if "No Flight available" in html or "No flights found" in html:
        return {
            "available": False,
            "status": "NO_FLIGHTS",
            "price": None,
            "currency": currency,
            "fares": [],
            "message": "На выбранную дату прямых рейсов нет",
        }

    # Extract all prices from data-original-amount attributes
    raw_amounts = re.findall(r"data-original-amount=['\"]([\d\.]+)['\"]", html)
    raw_currencies = re.findall(r"data-original-currency=['\"]([^'\"]+)['\"]", html)

    # Filter valid float prices
    valid_prices: List[float] = []
    for amt in raw_amounts:
        try:
            val = float(amt)
            if val > 0:
                valid_prices.append(val)
        except ValueError:
            continue

    # Also parse direct fare prices like €89.99 or 89.99 €
    if not valid_prices:
        currency_symbols = r"(?:€|\$|EUR|USD|RON|MDL)"
        text_prices = re.findall(
            rf"(?:{currency_symbols}\s*(\d+[\.,]\d{{2}})|(\d+[\.,]\d{{2}})\s*{currency_symbols})",
            html,
            re.IGNORECASE,
        )
        for match in text_prices:
            p_str = match[0] or match[1]
            if p_str:
                try:
                    val = float(p_str.replace(",", "."))
                    if val > 5:  # avoid micro tax fragments
                        valid_prices.append(val)
                except ValueError:
                    continue

    if not valid_prices:
        if "Sold out" in html or "zero-availability" in html:
            return {
                "available": False,
                "status": "SOLD_OUT",
                "price": None,
                "currency": currency,
                "fares": [],
                "message": "Все билеты на эту дату распроданы",
            }
        return {
            "available": False,
            "status": "UNKNOWN_ERROR",
            "price": None,
            "currency": currency,
            "fares": [],
            "message": "Не удалось определить цену (возможно, изменилась разметка)",
        }

    detected_currency = raw_currencies[0].upper() if raw_currencies else currency.upper()

    # Sort prices ascending
    valid_prices.sort()
    min_price = valid_prices[0]

    return {
        "available": True,
        "status": "AVAILABLE",
        "price": min_price,
        "currency": detected_currency,
        "all_prices": valid_prices,
        "message": "Рейс доступен",
    }


async def fetch_flight_price(
    origin: str,
    destination: str,
    departure_date: str,
    return_date: Optional[str] = None,
    currency: str = "EUR",
    timeout: float = 20.0,
) -> Dict[str, Any]:
    """
    Asynchronously queries HiSky for flight prices.
    Returns a dict with price, status, booking_url, etc.
    """
    booking_url = build_booking_url(
        origin=origin,
        destination=destination,
        departure_date=departure_date,
        return_date=return_date,
        currency=currency,
    )

    result = {
        "origin": origin.upper(),
        "destination": destination.upper(),
        "departure_date": normalize_date(departure_date),
        "return_date": normalize_date(return_date) if return_date else None,
        "is_roundtrip": bool(return_date and return_date.strip()),
        "booking_url": booking_url,
        "timestamp": datetime.utcnow().isoformat(),
    }

    try:
        async with httpx.AsyncClient(
            headers=HEADERS,
            follow_redirects=True,
            timeout=timeout,
        ) as client:
            resp = await client.get(booking_url)
            if resp.status_code != 200:
                logger.error("HiSky returned status code %s", resp.status_code)
                result.update({
                    "available": False,
                    "status": f"HTTP_{resp.status_code}",
                    "price": None,
                    "currency": currency,
                    "message": f"Ошибка сервера авиакомпании ({resp.status_code})",
                })
                return result

            parsed = parse_flight_page(resp.text, currency=currency)
            result.update(parsed)
            return result

    except httpx.TimeoutException:
        logger.warning("Timeout while fetching HiSky prices for %s->%s", origin, destination)
        result.update({
            "available": False,
            "status": "TIMEOUT",
            "price": None,
            "currency": currency,
            "message": "Таймаут запроса к сайту HiSky",
        })
        return result
    except Exception as e:
        logger.exception("Unexpected error while fetching HiSky prices: %s", e)
        result.update({
            "available": False,
            "status": "ERROR",
            "price": None,
            "currency": currency,
            "message": f"Ошибка: {str(e)}",
        })
        return result
