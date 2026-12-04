import asyncio
import html
from aiogram import Bot, Router, F
from aiogram.filters import StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.types import (
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
)
from services.movies_db import (
    get_movie_by_code,
    get_movies_count,
    get_movies_page,
    increment_movie_views,
    search_movies,
)

router = Router()

MOVIES_PER_PAGE = 10


def _format_movie_caption(movie: dict, views_count: int) -> str:
    safe_title = html.escape(movie["title"])
    safe_code = html.escape(movie["code"])
    parts = [
        f"🎬 <b>{safe_title}</b>",
        f"🔢 <b>Kino kodi:</b> <code>{safe_code}</code>",
    ]
    if movie.get("description"):
        parts.append(f"\n📝 {html.escape(movie['description'])}")
    parts.append(f"\n👁 <b>Ko'rishlar:</b> {views_count}")
    return "\n".join(parts)


async def send_movie_to_user(bot: Bot, chat_id: int, movie: dict) -> None:
    """Kinoni foydalanuvchiga yuboradi va ko'rishlar sonini oshiradi."""
    await asyncio.to_thread(increment_movie_views, movie["code"])
    caption = _format_movie_caption(movie, movie.get("views", 0) + 1)

    if movie.get("file_type") == "document":
        await bot.send_document(
            chat_id=chat_id,
            document=movie["file_id"],
            caption=caption,
            parse_mode="HTML",
        )
    else:
        await bot.send_video(
            chat_id=chat_id,
            video=movie["file_id"],
            caption=caption,
            parse_mode="HTML",
            supports_streaming=True,
        )


def _format_movies_page(page: int = 0) -> tuple[str, InlineKeyboardMarkup]:
    total = get_movies_count()
    max_page = max(0, (total - 1) // MOVIES_PER_PAGE)
    page = max(0, min(page, max_page))

    movies = get_movies_page(limit=MOVIES_PER_PAGE, offset=page * MOVIES_PER_PAGE)
    buttons: list[list[InlineKeyboardButton]] = []

    if not movies:
        text = (
            "🎞 <b>Kinolar ro'yxati</b>\n\n"
            "<i>Hozircha bazada kinolar mavjud emas.</i>"
        )
    else:
        lines = [f"🎞 <b>Kinolar ro'yxati</b> (Jami: <code>{total}</code> ta)\n"]
        for m in movies:
            safe_title = html.escape(m["title"])
            safe_code = html.escape(m["code"])
            lines.append(f"▫️ <code>#{safe_code}</code> — <b>{safe_title}</b> (👁 {m['views']})")
            buttons.append(
                [
                    InlineKeyboardButton(
                        text=f"🎬 #{m['code']} — {m['title'][:36]}",
                        callback_data=f"movie_get:{m['code']}",
                    )
                ]
            )
        if total > MOVIES_PER_PAGE:
            lines.append(f"\n📄 Sahifa: <b>{page + 1}/{max_page + 1}</b>")
        lines.append("\n<i>Kerakli kinoni tanlang yoki kodini yozib yuboring:</i>")
        text = "\n".join(lines)

    nav_row = []
    if page > 0:
        nav_row.append(
            InlineKeyboardButton(text="⬅️ Oldingi", callback_data=f"movies_list:{page - 1}")
        )
    if page < max_page:
        nav_row.append(
            InlineKeyboardButton(text="Keyingi ➡️", callback_data=f"movies_list:{page + 1}")
        )
    if nav_row:
        buttons.append(nav_row)

    buttons.append([InlineKeyboardButton(text="🔙 Asosiy Menyu", callback_data="open_main_menu")])
    return text, InlineKeyboardMarkup(inline_keyboard=buttons)


@router.message(F.text == "🎬 Kino Qidirish")
async def search_prompt_message(message: Message, state: FSMContext):
    await state.clear()
    await message.answer(
        "🔍 <b>Kino qidirish</b>\n\n"
        "Kino kodini (masalan: <code>1</code>) yoki kino nomini yozib yuboring:",
        parse_mode="HTML",
    )


@router.callback_query(F.data == "open_search")
async def search_prompt_callback(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    await callback.message.edit_text(
        "🔍 <b>Kino qidirish</b>\n\n"
        "Kino kodini (masalan: <code>1</code>) yoki kino nomini yozib yuboring:",
        reply_markup=InlineKeyboardMarkup(
            inline_keyboard=[
                [InlineKeyboardButton(text="🎞 Kinolar Ro'yxati", callback_data="movies_list:0")],
                [InlineKeyboardButton(text="🔙 Asosiy Menyu", callback_data="open_main_menu")],
            ]
        ),
        parse_mode="HTML",
    )
    await callback.answer()


@router.message(F.text == "🎞 Kinolar Ro'yxati")
async def movies_list_message(message: Message, state: FSMContext):
    await state.clear()
    text, markup = await asyncio.to_thread(_format_movies_page, 0)
    await message.answer(text, reply_markup=markup, parse_mode="HTML")


@router.callback_query(F.data.startswith("movies_list:"))
async def movies_list_callback(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    try:
        page = int(callback.data.split(":", 1)[1])
    except (IndexError, ValueError):
        page = 0
    text, markup = await asyncio.to_thread(_format_movies_page, page)
    try:
        await callback.message.edit_text(text, reply_markup=markup, parse_mode="HTML")
    except Exception:
        pass
    await callback.answer()


@router.callback_query(F.data.startswith("movie_get:"))
async def movie_get_callback(callback: CallbackQuery):
    code = callback.data.split(":", 1)[1]
    movie = await asyncio.to_thread(get_movie_by_code, code)
    if movie is None:
        await callback.answer("❌ Bu kino topilmadi yoki o'chirilgan.", show_alert=True)
        return
    await callback.answer("🎬 Kino yuborilmoqda...")
    await send_movie_to_user(callback.bot, callback.message.chat.id, movie)


@router.message(StateFilter(None), F.text & ~F.text.startswith("/"))
async def handle_movie_query(message: Message):
    query = (message.text or "").strip()
    if not query:
        return

    exact = await asyncio.to_thread(get_movie_by_code, query)
    if exact is not None:
        await send_movie_to_user(message.bot, message.chat.id, exact)
        return

    results = await asyncio.to_thread(search_movies, query, 10)
    if not results:
        await message.answer(
            f"❌ <b>{html.escape(query)}</b> bo'yicha kino topilmadi.\n\n"
            "Kino kodini to'g'ri yozganingizni tekshiring yoki "
            "<b>🎞 Kinolar Ro'yxati</b> tugmasini bosing.",
            reply_markup=InlineKeyboardMarkup(
                inline_keyboard=[
                    [InlineKeyboardButton(text="🎞 Kinolar Ro'yxati", callback_data="movies_list:0")]
                ]
            ),
            parse_mode="HTML",
        )
        return

    if len(results) == 1:
        await send_movie_to_user(message.bot, message.chat.id, results[0])
        return

    buttons = [
        [
            InlineKeyboardButton(
                text=f"🎬 #{m['code']} — {m['title'][:36]}",
                callback_data=f"movie_get:{m['code']}",
            )
        ]
        for m in results
    ]
    await message.answer(
        f"🔍 <b>{html.escape(query)}</b> bo'yicha topilgan kinolar:",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons),
        parse_mode="HTML",
    )
