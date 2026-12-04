import asyncio
import html
from aiogram import Router, F
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
)
from config import ADMIN_ID
from services.db import get_storage_label, get_users_count
from services.movies_db import (
    add_movie,
    delete_movie,
    get_movie_by_code,
    get_movies_count,
    get_movies_page,
    get_next_movie_code,
    update_movie,
)
from handlers.movies import send_movie_to_user

router = Router()

ADMIN_MOVIES_PER_PAGE = 10


class AddMovieState(StatesGroup):
    waiting_media = State()
    waiting_title = State()
    waiting_description = State()
    waiting_code = State()


class EditMovieState(StatesGroup):
    waiting_code_lookup = State()
    waiting_new_value = State()


class DeleteMovieState(StatesGroup):
    waiting_code = State()


def _is_admin(user_id: int | None) -> bool:
    return bool(user_id and user_id == ADMIN_ID)


def _cancel_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[[InlineKeyboardButton(text="❌ Bekor qilish", callback_data="admin_cancel")]]
    )


def _admin_panel_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="➕ Kino qo'shish", callback_data="admin_add_movie")],
            [
                InlineKeyboardButton(text="🎬 Kinolar boshqaruvi", callback_data="admin_movies:0"),
                InlineKeyboardButton(text="✏️ Tahrirlash", callback_data="admin_edit_prompt"),
            ],
            [
                InlineKeyboardButton(text="🗑 Kino o'chirish", callback_data="admin_del_prompt"),
                InlineKeyboardButton(text="👥 Foydalanuvchilar", callback_data="admin_users_0"),
            ],
            [InlineKeyboardButton(text="🔙 Asosiy Menyu", callback_data="open_main_menu")],
        ]
    )


def _admin_panel_text() -> str:
    total_users = get_users_count()
    total_movies = get_movies_count()
    return (
        "👑 <b>Admin Panel — Kino Bot</b>\n\n"
        f"👥 <b>Jami foydalanuvchilar:</b> <code>{total_users}</code> ta\n"
        f"🎬 <b>Jami kinolar:</b> <code>{total_movies}</code> ta\n"
        f"🗄️ <b>Baza:</b> {html.escape(get_storage_label())}\n\n"
        "Kerakli amalni tanlang:"
    )


def _format_admin_movies_page(page: int = 0) -> tuple[str, InlineKeyboardMarkup]:
    total = get_movies_count()
    max_page = max(0, (total - 1) // ADMIN_MOVIES_PER_PAGE)
    page = max(0, min(page, max_page))
    movies = get_movies_page(limit=ADMIN_MOVIES_PER_PAGE, offset=page * ADMIN_MOVIES_PER_PAGE)

    buttons: list[list[InlineKeyboardButton]] = []
    if not movies:
        text = "🎬 <b>Kinolar boshqaruvi</b>\n\n<i>Hozircha kino qo'shilmagan.</i>"
    else:
        lines = [f"🎬 <b>Kinolar boshqaruvi</b> (Jami: <code>{total}</code> ta)\n"]
        for m in movies:
            lines.append(
                f"▫️ <code>#{html.escape(m['code'])}</code> — "
                f"<b>{html.escape(m['title'])}</b> (👁 {m['views']})"
            )
            buttons.append(
                [
                    InlineKeyboardButton(
                        text=f"⚙️ #{m['code']} — {m['title'][:32]}",
                        callback_data=f"admin_movie:{m['code']}",
                    )
                ]
            )
        if total > ADMIN_MOVIES_PER_PAGE:
            lines.append(f"\n📄 Sahifa: <b>{page + 1}/{max_page + 1}</b>")
        text = "\n".join(lines)

    nav_row = []
    if page > 0:
        nav_row.append(
            InlineKeyboardButton(text="⬅️ Oldingi", callback_data=f"admin_movies:{page - 1}")
        )
    if page < max_page:
        nav_row.append(
            InlineKeyboardButton(text="Keyingi ➡️", callback_data=f"admin_movies:{page + 1}")
        )
    if nav_row:
        buttons.append(nav_row)

    buttons.append([InlineKeyboardButton(text="➕ Kino qo'shish", callback_data="admin_add_movie")])
    buttons.append([InlineKeyboardButton(text="🔙 Admin Panel", callback_data="admin_panel")])
    return text, InlineKeyboardMarkup(inline_keyboard=buttons)


def _movie_manage_view(movie: dict) -> tuple[str, InlineKeyboardMarkup]:
    desc = html.escape(movie["description"]) if movie.get("description") else "<i>kiritilmagan</i>"
    text = (
        f"🎬 <b>Kino ma'lumotlari</b>\n\n"
        f"🔢 <b>Kod:</b> <code>#{html.escape(movie['code'])}</code>\n"
        f"📝 <b>Nomi:</b> {html.escape(movie['title'])}\n"
        f"📄 <b>Tavsif:</b> {desc}\n"
        f"📁 <b>Turi:</b> <code>{html.escape(movie['file_type'])}</code>\n"
        f"👁 <b>Ko'rishlar:</b> <code>{movie['views']}</code>"
    )
    code = movie["code"]
    markup = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="▶️ Kinoni ko'rish", callback_data=f"movie_get:{code}")],
            [
                InlineKeyboardButton(text="📝 Nomini tahrirlash", callback_data=f"admin_ef:title:{code}"),
                InlineKeyboardButton(text="🔢 Kodini tahrirlash", callback_data=f"admin_ef:code:{code}"),
            ],
            [
                InlineKeyboardButton(text="📄 Tavsifni tahrirlash", callback_data=f"admin_ef:desc:{code}"),
                InlineKeyboardButton(text="🎥 Videoni almashtirish", callback_data=f"admin_ef:media:{code}"),
            ],
            [InlineKeyboardButton(text="🗑 O'chirish", callback_data=f"admin_del_confirm:{code}")],
            [InlineKeyboardButton(text="🔙 Kinolar ro'yxati", callback_data="admin_movies:0")],
        ]
    )
    return text, markup


@router.message(Command("admin"))
@router.message(F.text == "👑 Admin Panel")
async def open_admin_panel(message: Message, state: FSMContext):
    if not _is_admin(message.from_user.id if message.from_user else None):
        await message.answer("⛔ Bu bo'lim faqat bot admini uchun.")
        return
    await state.clear()
    text = await asyncio.to_thread(_admin_panel_text)
    await message.answer(text, reply_markup=_admin_panel_kb(), parse_mode="HTML")


@router.callback_query(F.data == "admin_panel")
async def open_admin_panel_cb(callback: CallbackQuery, state: FSMContext):
    if not _is_admin(callback.from_user.id if callback.from_user else None):
        await callback.answer("⛔ Bu bo'lim faqat bot admini uchun.", show_alert=True)
        return
    await state.clear()
    text = await asyncio.to_thread(_admin_panel_text)
    await callback.message.edit_text(text, reply_markup=_admin_panel_kb(), parse_mode="HTML")
    await callback.answer()


@router.callback_query(F.data == "admin_cancel")
async def admin_cancel_cb(callback: CallbackQuery, state: FSMContext):
    if not _is_admin(callback.from_user.id if callback.from_user else None):
        await callback.answer("⛔ Ruxsat yo'q.", show_alert=True)
        return
    await state.clear()
    text = await asyncio.to_thread(_admin_panel_text)
    await callback.message.edit_text(text, reply_markup=_admin_panel_kb(), parse_mode="HTML")
    await callback.answer("Bekor qilindi.")


# --- Kino qo'shish ---
@router.callback_query(F.data == "admin_add_movie")
async def admin_add_start(callback: CallbackQuery, state: FSMContext):
    if not _is_admin(callback.from_user.id if callback.from_user else None):
        await callback.answer("⛔ Ruxsat yo'q.", show_alert=True)
        return
    await state.set_state(AddMovieState.waiting_media)
    await callback.message.edit_text(
        "➕ <b>Yangi kino qo'shish (1/4)</b>\n\n"
        "Kino videosini (yoki video fayl/hujjatini) yuboring:",
        reply_markup=_cancel_kb(),
        parse_mode="HTML",
    )
    await callback.answer()


@router.message(AddMovieState.waiting_media, F.video | F.document)
async def admin_add_media(message: Message, state: FSMContext):
    if not _is_admin(message.from_user.id if message.from_user else None):
        return

    if message.video:
        file_id = message.video.file_id
        file_type = "video"
    elif message.document:
        mime = (message.document.mime_type or "").lower()
        if mime and not mime.startswith("video/"):
            await message.answer(
                "⚠️ Iltimos, video fayl yuboring (hozirgi fayl turi video emas).",
                reply_markup=_cancel_kb(),
            )
            return
        file_id = message.document.file_id
        file_type = "document"
    else:
        return

    await state.update_data(file_id=file_id, file_type=file_type)
    await state.set_state(AddMovieState.waiting_title)
    await message.answer(
        "➕ <b>Yangi kino qo'shish (2/4)</b>\n\n"
        "Kino nomini yuboring (masalan: <code>Qasoskorlar: Intiho</code>):",
        reply_markup=_cancel_kb(),
        parse_mode="HTML",
    )


@router.message(AddMovieState.waiting_media)
async def admin_add_media_invalid(message: Message):
    if not _is_admin(message.from_user.id if message.from_user else None):
        return
    await message.answer(
        "⚠️ Iltimos, avval kino videosini (video yoki video fayl) yuboring.",
        reply_markup=_cancel_kb(),
    )


@router.message(AddMovieState.waiting_title, F.text)
async def admin_add_title(message: Message, state: FSMContext):
    if not _is_admin(message.from_user.id if message.from_user else None):
        return
    title = message.text.strip()
    if not title:
        await message.answer("⚠️ Kino nomi bo'sh bo'lmasligi kerak.", reply_markup=_cancel_kb())
        return

    await state.update_data(title=title)
    await state.set_state(AddMovieState.waiting_description)
    markup = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="⏭ O'tkazib yuborish", callback_data="admin_skip_desc")],
            [InlineKeyboardButton(text="❌ Bekor qilish", callback_data="admin_cancel")],
        ]
    )
    await message.answer(
        "➕ <b>Yangi kino qo'shish (3/4)</b>\n\n"
        "Kino haqida qisqacha ma'lumot yuboring (janri, yili, tili, sifati) "
        "yoki <b>O'tkazib yuborish</b> tugmasini bosing:",
        reply_markup=markup,
        parse_mode="HTML",
    )


async def _prompt_movie_code(target_message: Message, state: FSMContext, edit: bool = False):
    suggested = await asyncio.to_thread(get_next_movie_code)
    await state.set_state(AddMovieState.waiting_code)
    markup = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=f"✨ Avto kod (#{suggested})",
                    callback_data=f"admin_auto_code:{suggested}",
                )
            ],
            [InlineKeyboardButton(text="❌ Bekor qilish", callback_data="admin_cancel")],
        ]
    )
    text = (
        "➕ <b>Yangi kino qo'shish (4/4)</b>\n\n"
        f"Kino kodini yozing (masalan: <code>{suggested}</code>) "
        f"yoki <b>Avto kod</b> tugmasini bosing:"
    )
    if edit:
        await target_message.edit_text(text, reply_markup=markup, parse_mode="HTML")
    else:
        await target_message.answer(text, reply_markup=markup, parse_mode="HTML")


@router.callback_query(AddMovieState.waiting_description, F.data == "admin_skip_desc")
async def admin_skip_desc(callback: CallbackQuery, state: FSMContext):
    if not _is_admin(callback.from_user.id if callback.from_user else None):
        return
    await state.update_data(description="")
    await _prompt_movie_code(callback.message, state, edit=True)
    await callback.answer()


@router.message(AddMovieState.waiting_description, F.text)
async def admin_add_desc(message: Message, state: FSMContext):
    if not _is_admin(message.from_user.id if message.from_user else None):
        return
    await state.update_data(description=message.text.strip())
    await _prompt_movie_code(message, state, edit=False)


async def _finalize_add_movie(bot: Bot, chat_id: int, state: FSMContext, code: str) -> None:
    data = await state.get_data()
    try:
        movie = await asyncio.to_thread(
            add_movie,
            code=code,
            title=data["title"],
            file_id=data["file_id"],
            file_type=data.get("file_type", "video"),
            description=data.get("description", ""),
        )
    except ValueError as err:
        await bot.send_message(
            chat_id=chat_id,
            text=f"⚠️ {html.escape(str(err))}\nBoshqa kod kiriting:",
            reply_markup=_cancel_kb(),
            parse_mode="HTML",
        )
        return

    await state.clear()
    bot_info = await bot.get_me()
    deep_link = f"https://t.me/{bot_info.username}?start={movie['code']}"
    await bot.send_message(
        chat_id=chat_id,
        text=(
            "✅ <b>Kino muvaffaqiyatli qo'shildi!</b>\n\n"
            f"🎬 <b>Nomi:</b> {html.escape(movie['title'])}\n"
            f"🔢 <b>Kodi:</b> <code>{html.escape(movie['code'])}</code>\n"
            f"🔗 <b>Havola:</b> {deep_link}"
        ),
        reply_markup=_admin_panel_kb(),
        parse_mode="HTML",
    )


@router.callback_query(AddMovieState.waiting_code, F.data.startswith("admin_auto_code:"))
async def admin_auto_code_cb(callback: CallbackQuery, state: FSMContext):
    if not _is_admin(callback.from_user.id if callback.from_user else None):
        return
    code = callback.data.split(":", 1)[1]
    await callback.answer()
    await _finalize_add_movie(callback.bot, callback.message.chat.id, state, code)


@router.message(AddMovieState.waiting_code, F.text)
async def admin_add_code(message: Message, state: FSMContext):
    if not _is_admin(message.from_user.id if message.from_user else None):
        return
    code = message.text.strip().lstrip("#").strip()
    await _finalize_add_movie(message.bot, message.chat.id, state, code)


# --- Kinolar ro'yxati va boshqaruvi ---
@router.callback_query(F.data.startswith("admin_movies:"))
async def admin_movies_list_cb(callback: CallbackQuery):
    if not _is_admin(callback.from_user.id if callback.from_user else None):
        await callback.answer("⛔ Ruxsat yo'q.", show_alert=True)
        return
    try:
        page = int(callback.data.split(":", 1)[1])
    except (IndexError, ValueError):
        page = 0
    text, markup = await asyncio.to_thread(_format_admin_movies_page, page)
    try:
        await callback.message.edit_text(text, reply_markup=markup, parse_mode="HTML")
    except Exception:
        pass
    await callback.answer()


@router.callback_query(F.data.startswith("admin_movie:"))
async def admin_movie_detail_cb(callback: CallbackQuery):
    if not _is_admin(callback.from_user.id if callback.from_user else None):
        await callback.answer("⛔ Ruxsat yo'q.", show_alert=True)
        return
    code = callback.data.split(":", 1)[1]
    movie = await asyncio.to_thread(get_movie_by_code, code)
    if movie is None:
        await callback.answer("❌ Kino topilmadi.", show_alert=True)
        return
    text, markup = _movie_manage_view(movie)
    await callback.message.edit_text(text, reply_markup=markup, parse_mode="HTML")
    await callback.answer()


# --- Tahrirlash ---
@router.callback_query(F.data == "admin_edit_prompt")
async def admin_edit_prompt_cb(callback: CallbackQuery, state: FSMContext):
    if not _is_admin(callback.from_user.id if callback.from_user else None):
        await callback.answer("⛔ Ruxsat yo'q.", show_alert=True)
        return
    await state.set_state(EditMovieState.waiting_code_lookup)
    await callback.message.edit_text(
        "✏️ <b>Kino tahrirlash</b>\n\nTahrirlamoqchi bo'lgan kino kodini yuboring:",
        reply_markup=_cancel_kb(),
        parse_mode="HTML",
    )
    await callback.answer()


@router.message(EditMovieState.waiting_code_lookup, F.text)
async def admin_edit_lookup(message: Message, state: FSMContext):
    if not _is_admin(message.from_user.id if message.from_user else None):
        return
    code = message.text.strip().lstrip("#").strip()
    movie = await asyncio.to_thread(get_movie_by_code, code)
    if movie is None:
        await message.answer(
            f"❌ <code>{html.escape(code)}</code> kodli kino topilmadi. Qaytadan kiriting:",
            reply_markup=_cancel_kb(),
            parse_mode="HTML",
        )
        return
    await state.clear()
    text, markup = _movie_manage_view(movie)
    await message.answer(text, reply_markup=markup, parse_mode="HTML")


@router.callback_query(F.data.startswith("admin_ef:"))
async def admin_edit_field_start(callback: CallbackQuery, state: FSMContext):
    if not _is_admin(callback.from_user.id if callback.from_user else None):
        await callback.answer("⛔ Ruxsat yo'q.", show_alert=True)
        return
    _, field, code = callback.data.split(":", 2)
    movie = await asyncio.to_thread(get_movie_by_code, code)
    if movie is None:
        await callback.answer("❌ Kino topilmadi.", show_alert=True)
        return

    prompts = {
        "title": "Yangi kino nomini yuboring:",
        "code": "Yangi kino kodini yuboring:",
        "desc": "Yangi tavsifni yuboring (tozalash uchun <code>-</code> yozing):",
        "media": "Yangi kino videosini (yoki video faylni) yuboring:",
    }
    await state.set_state(EditMovieState.waiting_new_value)
    await state.update_data(edit_code=movie["code"], edit_field=field)
    await callback.message.edit_text(
        f"✏️ <b>#{html.escape(movie['code'])} — {html.escape(movie['title'])}</b>\n\n"
        f"{prompts.get(field, 'Yangi qiymatni yuboring:')}",
        reply_markup=_cancel_kb(),
        parse_mode="HTML",
    )
    await callback.answer()


@router.message(EditMovieState.waiting_new_value)
async def admin_edit_field_apply(message: Message, state: FSMContext):
    if not _is_admin(message.from_user.id if message.from_user else None):
        return
    data = await state.get_data()
    code = data.get("edit_code", "")
    field = data.get("edit_field", "")

    kwargs: dict = {}
    if field == "media":
        if message.video:
            kwargs["file_id"] = message.video.file_id
            kwargs["file_type"] = "video"
        elif message.document:
            mime = (message.document.mime_type or "").lower()
            if mime and not mime.startswith("video/"):
                await message.answer(
                    "⚠️ Iltimos, video fayl yuboring (hozirgi fayl turi video emas).",
                    reply_markup=_cancel_kb(),
                )
                return
            kwargs["file_id"] = message.document.file_id
            kwargs["file_type"] = "document"
        else:
            await message.answer("⚠️ Video yoki video fayl yuboring.", reply_markup=_cancel_kb())
            return
    else:
        if not message.text:
            await message.answer("⚠️ Matn yuboring.", reply_markup=_cancel_kb())
            return
        val = message.text.strip()
        if field == "title":
            kwargs["title"] = val
        elif field == "code":
            kwargs["new_code"] = val
        elif field == "desc":
            kwargs["description"] = "" if val == "-" else val

    try:
        updated = await asyncio.to_thread(update_movie, code, **kwargs)
    except ValueError as err:
        await message.answer(f"⚠️ {html.escape(str(err))}", reply_markup=_cancel_kb(), parse_mode="HTML")
        return

    await state.clear()
    if updated is None:
        await message.answer("❌ Kino topilmadi.", reply_markup=_admin_panel_kb())
        return

    text, markup = _movie_manage_view(updated)
    await message.answer(f"✅ Yangilandi!\n\n{text}", reply_markup=markup, parse_mode="HTML")


# --- O'chirish ---
@router.callback_query(F.data == "admin_del_prompt")
async def admin_del_prompt_cb(callback: CallbackQuery, state: FSMContext):
    if not _is_admin(callback.from_user.id if callback.from_user else None):
        await callback.answer("⛔ Ruxsat yo'q.", show_alert=True)
        return
    await state.set_state(DeleteMovieState.waiting_code)
    await callback.message.edit_text(
        "🗑 <b>Kino o'chirish</b>\n\nO'chirmoqchi bo'lgan kino kodini yuboring:",
        reply_markup=_cancel_kb(),
        parse_mode="HTML",
    )
    await callback.answer()


@router.message(DeleteMovieState.waiting_code, F.text)
async def admin_del_by_code(message: Message, state: FSMContext):
    if not _is_admin(message.from_user.id if message.from_user else None):
        return
    code = message.text.strip().lstrip("#").strip()
    movie = await asyncio.to_thread(get_movie_by_code, code)
    if movie is None:
        await message.answer(
            f"❌ <code>{html.escape(code)}</code> kodli kino topilmadi. Qaytadan kiriting:",
            reply_markup=_cancel_kb(),
            parse_mode="HTML",
        )
        return

    await asyncio.to_thread(delete_movie, movie["code"])
    await state.clear()
    await message.answer(
        f"🗑 <b>#{html.escape(movie['code'])} — {html.escape(movie['title'])}</b> bazadan o'chirildi.",
        reply_markup=_admin_panel_kb(),
        parse_mode="HTML",
    )


@router.callback_query(F.data.startswith("admin_del_confirm:"))
async def admin_del_confirm_cb(callback: CallbackQuery):
    if not _is_admin(callback.from_user.id if callback.from_user else None):
        await callback.answer("⛔ Ruxsat yo'q.", show_alert=True)
        return
    code = callback.data.split(":", 1)[1]
    movie = await asyncio.to_thread(get_movie_by_code, code)
    if movie is None:
        await callback.answer("❌ Kino topilmadi.", show_alert=True)
        return
    await asyncio.to_thread(delete_movie, movie["code"])
    await callback.answer("🗑 O'chirildi!")
    text, markup = await asyncio.to_thread(_format_admin_movies_page, 0)
    await callback.message.edit_text(text, reply_markup=markup, parse_mode="HTML")
