"""
Telegram Bot implementation using aiogram 3.
Provides commands, Mini App integration, and formatted price change notifications.
"""

import logging
from typing import Optional, List, Dict, Any

from aiogram import Bot, Dispatcher, F
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.filters import CommandStart, Command
from aiogram.types import (
    Message,
    CallbackQuery,
    InlineKeyboardMarkup,
    InlineKeyboardButton,
    WebAppInfo,
    MenuButtonWebApp,
)

from airports import get_airport_name
from config import BOT_TOKEN, WEBAPP_URL
from database import (
    get_or_create_user,
    get_user_subscriptions,
    get_subscription,
    delete_subscription,
    get_price_history,
)
from hisky_scraper import build_booking_url

logger = logging.getLogger(__name__)

bot: Optional[Bot] = None
dp = Dispatcher()

if BOT_TOKEN:
    bot = Bot(token=BOT_TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
else:
    logger.warning("BOT_TOKEN is not set. Telegram Bot features will be disabled until token is configured.")


def get_main_menu_keyboard() -> InlineKeyboardMarkup:
    """Builds inline keyboard with Mini App button and navigation."""
    buttons = [
        [
            InlineKeyboardButton(
                text="✈️ Открыть HiSky Tracker (Mini App)",
                web_app=WebAppInfo(url=WEBAPP_URL),
            )
        ],
        [
            InlineKeyboardButton(text="📋 Мои подписки", callback_data="list_subs"),
            InlineKeyboardButton(text="ℹ️ Помощь", callback_data="help_info"),
        ],
    ]
    return InlineKeyboardMarkup(inline_keyboard=buttons)


@dp.message(CommandStart())
async def handle_start(message: Message):
    """Handles /start command: greets user and sets persistent menu button."""
    user = message.from_user
    if not user:
        return

    await get_or_create_user(
        telegram_id=user.id,
        username=user.username,
        first_name=user.first_name,
    )

    # Set persistent Menu Button in Telegram bottom-left corner
    if bot:
        try:
            await bot.set_chat_menu_button(
                chat_id=message.chat.id,
                menu_button=MenuButtonWebApp(
                    text="✈️ HiSky Tracker",
                    web_app=WebAppInfo(url=WEBAPP_URL),
                ),
            )
        except Exception as e:
            logger.debug("Could not set chat menu button: %s", e)

    welcome_text = (
        f"👋 <b>Привет, {user.first_name or 'друг'}!</b>\n\n"
        "Я бот для отслеживания цен на авиарейсы <b>HiSky</b>.\n\n"
        "🔍 <b>Что я умею:</b>\n"
        "• Проверять цены на перелёты в одну сторону и туда-обратно с точными датами.\n"
        "• Проверять цену через заданный вами интервал (от 10 минут).\n"
        "• Моментально присылать уведомление при <b>любом изменении цены</b> (и снижении 📉, и повышении 📈).\n"
        "• Показывать динамику и историю цен.\n\n"
        "Нажмите кнопку ниже, чтобы запустить <b>HiSky Tracker</b>:"
    )

    await message.answer(welcome_text, reply_markup=get_main_menu_keyboard())


@dp.message(Command("help"))
async def handle_help(message: Message):
    """Handles /help command."""
    help_text = (
        "📖 <b>Как пользоваться HiSky Tracker:</b>\n\n"
        "1. Нажмите кнопку <b>«Открыть HiSky Tracker»</b> или воспользуйтесь постоянной кнопкой меню внизу экрана.\n"
        "2. Выберите тип перелёта (в одну сторону или туда-обратно).\n"
        "3. Выберите аэропорты вылета и прилёта из выпадающего списка (Кишинёв, Бухарест, Дублин и др.).\n"
        "4. Укажите дату вылета (и возврата), валюту и интервал проверки (например, каждые 30 или 60 мин).\n"
        "5. Нажмите <b>«Начать отслеживание»</b>.\n\n"
        "🔔 <b>Уведомления:</b>\n"
        "Как только авиакомпания изменит стоимость билета, вы получите сообщение с историей изменения цены и прямой ссылкой на бронирование."
    )
    await message.answer(help_text, reply_markup=get_main_menu_keyboard())


@dp.message(Command("my_flights", "list"))
async def handle_my_flights(message: Message):
    """Handles /my_flights or /list command."""
    user = message.from_user
    if not user:
        return
    await send_user_subscriptions_list(chat_id=message.chat.id, user_id=user.id)


@dp.callback_query(F.data == "list_subs")
async def cb_list_subs(callback: CallbackQuery):
    """Callback for listing subscriptions."""
    await callback.answer()
    if callback.message:
        await send_user_subscriptions_list(
            chat_id=callback.message.chat.id,
            user_id=callback.from_user.id,
        )


@dp.callback_query(F.data == "help_info")
async def cb_help_info(callback: CallbackQuery):
    """Callback for help info."""
    await callback.answer()
    if callback.message:
        await handle_help(callback.message)


@dp.callback_query(F.data.startswith("del_"))
async def cb_delete_sub(callback: CallbackQuery):
    """Callback to delete a subscription from inline button."""
    try:
        sub_id = int(callback.data.split("_")[1])
    except (IndexError, ValueError):
        await callback.answer("Ошибка в ID подписки", show_alert=True)
        return

    success = await delete_subscription(sub_id=sub_id, user_id=callback.from_user.id)
    if success:
        await callback.answer("✅ Отслеживание остановлено и удалено!", show_alert=True)
        if callback.message:
            try:
                await callback.message.edit_text(
                    f"🗑 <b>Отслеживание рейса #{sub_id} остановлено.</b>",
                    reply_markup=get_main_menu_keyboard(),
                )
            except Exception:
                pass
    else:
        await callback.answer("Подписка не найдена", show_alert=True)


async def send_user_subscriptions_list(chat_id: int, user_id: int):
    """Renders user's active subscriptions with inline management buttons."""
    if not bot:
        return

    subs = await get_user_subscriptions(user_id)
    if not subs:
        empty_text = (
            "📭 <b>У вас пока нет активных отслеживаний.</b>\n\n"
            "Нажмите кнопку ниже, чтобы открыть Mini App и добавить рейс:"
        )
        await bot.send_message(
            chat_id=chat_id,
            text=empty_text,
            reply_markup=get_main_menu_keyboard(),
        )
        return

    header_text = f"📋 <b>Ваши активные отслеживания ({len(subs)}):</b>\n"
    await bot.send_message(chat_id=chat_id, text=header_text)

    for sub in subs:
        sub_id = sub["id"]
        origin_name = get_airport_name(sub["origin"])
        dest_name = get_airport_name(sub["destination"])
        is_round = sub["is_roundtrip"]

        curr_price_str = f"<b>{sub['current_price']} {sub['currency']}</b>" if sub["current_price"] else "<i>проверяется</i>"
        min_price_str = f"{sub['min_price']} {sub['currency']}" if sub.get("min_price") else "-"

        dates_str = f"📅 <b>{sub['departure_date']}</b>"
        if is_round and sub.get("return_date"):
            dates_str += f" ➔ <b>{sub['return_date']}</b>"

        book_url = build_booking_url(
            origin=sub["origin"],
            destination=sub["destination"],
            departure_date=sub["departure_date"],
            return_date=sub.get("return_date"),
            currency=sub.get("currency", "EUR"),
        )

        card_text = (
            f"✈️ <b>{sub['origin']} ➔ {sub['destination']}</b> ({'Туда-обратно' if is_round else 'В одну сторону'})\n"
            f"📍 {origin_name} ➔ {dest_name}\n"
            f"{dates_str}\n"
            f"💰 Текущая цена: {curr_price_str} (Мин: {min_price_str})\n"
            f"⏱ Интервал проверки: каждые {sub['interval_minutes']} мин"
        )

        kb = InlineKeyboardMarkup(
            inline_keyboard=[
                [
                    InlineKeyboardButton(text="🎫 Купить на HiSky", url=book_url),
                    InlineKeyboardButton(text="🗑 Отписаться", callback_data=f"del_{sub_id}"),
                ]
            ]
        )

        await bot.send_message(chat_id=chat_id, text=card_text, reply_markup=kb)


async def send_price_change_alert(
    subscription: Dict[str, Any],
    old_price: Optional[float],
    new_price: float,
    price_history: List[Dict[str, Any]],
):
    """Sends a rich price change notification directly to the user in Telegram."""
    if not bot:
        return

    user_id = subscription["user_id"]
    sub_id = subscription["id"]
    origin = subscription["origin"]
    destination = subscription["destination"]
    dep_date = subscription["departure_date"]
    ret_date = subscription.get("return_date")
    is_round = subscription["is_roundtrip"]
    currency = subscription.get("currency", "EUR")

    origin_name = get_airport_name(origin)
    dest_name = get_airport_name(destination)

    # Determine direction of price change
    if old_price is None:
        title = "✈️ <b>Первая фиксация цены на рейс HiSky!</b>"
        diff_str = ""
    elif new_price < old_price:
        diff = old_price - new_price
        pct = (diff / old_price) * 100
        title = f"📉 <b>Снижение цены на {diff:.2f} {currency} (-{pct:.0f}%)!</b>"
        diff_str = f"\n📉 <b>Экономия:</b> -{diff:.2f} {currency}"
    else:
        diff = new_price - old_price
        pct = (diff / old_price) * 100
        title = f"📈 <b>Повышение цены на +{diff:.2f} {currency} (+{pct:.0f}%)!</b>"
        diff_str = f"\n📈 <b>Рост цены:</b> +{diff:.2f} {currency}"

    dates_line = f"📅 <b>Вылет:</b> {dep_date}"
    if is_round and ret_date:
        dates_line += f" | <b>Возврат:</b> {ret_date}"

    # Price comparison line
    old_str = f"<s>{old_price:.2f} {currency}</s>" if old_price is not None else "нет данных"
    price_line = f"💰 <b>Цена:</b> {old_str} ➔ <b>{new_price:.2f} {currency}</b>{diff_str}"

    # Build history section
    history_lines = []
    if price_history:
        history_lines.append("\n📊 <b>История предыдущих проверок:</b>")
        for h in price_history[:5]:
            rec_at = h.get("recorded_at", "")[:16].replace("T", " ")
            history_lines.append(f"• {rec_at} — <b>{h['price']} {h.get('currency', currency)}</b>")

    history_text = "\n".join(history_lines)

    book_url = build_booking_url(
        origin=origin,
        destination=destination,
        departure_date=dep_date,
        return_date=ret_date,
        currency=currency,
    )

    message_text = (
        f"{title}\n\n"
        f"🛫 <b>{origin} ➔ {destination}</b> ({'Туда-обратно' if is_round else 'В одну сторону'})\n"
        f"📍 {origin_name} ➔ {dest_name}\n"
        f"{dates_line}\n"
        f"{price_line}\n"
        f"{history_text}\n\n"
        "<i>Бронируйте сейчас, пока билеты по этому тарифу доступны!</i>"
    )

    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="🎫 Забронировать на сайте HiSky", url=book_url),
            ],
            [
                InlineKeyboardButton(text="🗑 Отписаться от рейса", callback_data=f"del_{sub_id}"),
            ],
        ]
    )

    try:
        await bot.send_message(
            chat_id=user_id,
            text=message_text,
            reply_markup=kb,
            disable_web_page_preview=True,
        )
        logger.info("Price alert sent to user %s for sub %s", user_id, sub_id)
    except Exception as e:
        logger.error("Failed to send price alert to user %s: %s", user_id, e)
