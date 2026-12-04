import asyncio
import html
from aiogram import Router, F
from aiogram.filters import CommandStart, Command
from aiogram.types import (
    Message,
    CallbackQuery,
    ChatMemberUpdated,
    ReplyKeyboardMarkup,
    KeyboardButton,
    InlineKeyboardMarkup,
    InlineKeyboardButton,
)
from aiogram.fsm.context import FSMContext
from config import is_admin_user
from services.db import get_storage_label, get_users_count, mark_user_left
from services.movies_db import get_movie_by_code, get_movies_count
from services.user_tracker import format_admin_users_page, register_and_notify
from handlers.movies import send_movie_to_user

router = Router()


def get_main_keyboard(is_admin: bool = False) -> ReplyKeyboardMarkup:
    keyboard = [
        [
            KeyboardButton(text="🎬 Kino Qidirish"),
            KeyboardButton(text="🎞 Kinolar Ro'yxati"),
        ],
        [
            KeyboardButton(text="📱 SIM karta kombinatsiyalar"),
            KeyboardButton(text="ℹ️ Bot Haqida"),
        ],
    ]
    if is_admin:
        keyboard.append([KeyboardButton(text="👑 Admin Panel")])
    return ReplyKeyboardMarkup(keyboard=keyboard, resize_keyboard=True, is_persistent=True)


def get_main_inline_keyboard(is_admin: bool = False) -> InlineKeyboardMarkup:
    buttons = [
        [
            InlineKeyboardButton(text="🎬 Kino Qidirish", callback_data="open_search"),
            InlineKeyboardButton(text="🎞 Kinolar Ro'yxati", callback_data="movies_list:0"),
        ],
        [
            InlineKeyboardButton(text="📱 SIM karta kombinatsiyalar", callback_data="sim_menu"),
        ],
        [
            InlineKeyboardButton(text="ℹ️ Bot Haqida", callback_data="open_about"),
        ],
    ]
    if is_admin:
        buttons.append([InlineKeyboardButton(text="👑 Admin Panel", callback_data="admin_panel")])
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def get_about_inline_keyboard(is_admin: bool = False) -> InlineKeyboardMarkup:
    buttons = []
    if is_admin:
        buttons.append(
            [InlineKeyboardButton(text="📋 Qo'shilganlar ro'yxati (Baza)", callback_data="admin_users_0")]
        )
        buttons.append([InlineKeyboardButton(text="👑 Admin Panel", callback_data="admin_panel")])
    buttons.append([InlineKeyboardButton(text="🔙 Asosiy Menyu", callback_data="open_main_menu")])
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def get_welcome_text(full_name: str) -> str:
    safe_name = html.escape(full_name or "Foydalanuvchi")
    return (
        f"Assalomu alaykum, <b>{safe_name}</b>!\n\n"
        f"🎬 <b>Kino Botga xush kelibsiz!</b>\n\n"
        f"Kino olish uchun menga <b>kino kodini</b> (masalan: <code>1</code>) "
        f"yoki <b>kino nomini</b> yozib yuboring.\n\n"
        f"Shuningdek, quyidagi tugmalar orqali barcha kinolar ro'yxatini va "
        f"<b>SIM karta kombinatsiyalar</b>ini ko'rishingiz mumkin:"
    )


@router.message(CommandStart())
@router.message(F.text == "/")
async def cmd_start(message: Message, state: FSMContext):
    await state.clear()

    if message.from_user:
        await register_and_notify(message.bot, message.from_user)

    is_admin = is_admin_user(message.from_user)

    # Deep link support: /start 101
    if message.text and message.text.startswith("/start "):
        code_arg = message.text.split(maxsplit=1)[1].strip()
        if code_arg:
            movie = await asyncio.to_thread(get_movie_by_code, code_arg)
            if movie is not None:
                await send_movie_to_user(message.bot, message.chat.id, movie)
                return
            await message.answer(
                f"❌ <code>{html.escape(code_arg)}</code> kodli kino topilmadi.",
                reply_markup=get_main_keyboard(is_admin=is_admin),
                parse_mode="HTML",
            )
            return

    welcome_text = get_welcome_text(
        message.from_user.full_name if message.from_user else "Foydalanuvchi"
    )
    await message.answer(
        welcome_text,
        reply_markup=get_main_keyboard(is_admin=is_admin),
        parse_mode="HTML",
    )
    await message.answer(
        "👇 <b>Asosiy Menyu:</b>",
        reply_markup=get_main_inline_keyboard(is_admin=is_admin),
        parse_mode="HTML",
    )


@router.callback_query(F.data == "open_main_menu")
async def callback_main_menu(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    is_admin = is_admin_user(callback.from_user)
    welcome_text = get_welcome_text(
        callback.from_user.full_name if callback.from_user else "Foydalanuvchi"
    )
    await callback.message.edit_text(
        welcome_text,
        reply_markup=get_main_inline_keyboard(is_admin=is_admin),
        parse_mode="HTML",
    )
    await callback.answer()


@router.message(F.text == "🔙 Asosiy Menyu")
async def back_to_main(message: Message, state: FSMContext):
    await state.clear()
    is_admin = is_admin_user(message.from_user)
    await message.answer(
        "Siz asosiy menyudasiz. Kino kodini yoki nomini yuboring: 👇",
        reply_markup=get_main_keyboard(is_admin=is_admin),
    )
    await message.answer(
        "👇 <b>Asosiy Menyu:</b>",
        reply_markup=get_main_inline_keyboard(is_admin=is_admin),
        parse_mode="HTML",
    )


def get_about_text(is_admin: bool = False) -> str:
    total_users = get_users_count()
    total_movies = get_movies_count()
    storage_info = (
        f"\n🗄️ <b>Baza turi:</b> {html.escape(get_storage_label())}" if is_admin else ""
    )
    admin_note = (
        "\n\n👑 <i>Admin panel: Qo'shilgan va chiqib ketgan barcha foydalanuvchilar "
        "tartib raqami (1, 2, 3...) bilan bazada saqlangan.</i>"
        f"{storage_info}"
        if is_admin
        else ""
    )
    return (
        "ℹ️ <b>Kino Bot haqida ma'lumot:</b>\n\n"
        f"📊 <b>Statistika:</b>\n"
        f"👥 <b>Jami foydalanuvchilar soni:</b> <code>{total_users}</code> ta\n"
        f"🎬 <b>Bazadagi kinolar soni:</b> <code>{total_movies}</code> ta\n"
        f"<i>(Har bir Telegram akkaunt bazaga 1, 2, 3... tartib raqami bilan saqlanadi va chiqib ketsa ham o'chmaydi)</i>\n\n"
        "🎥 <i>Kino kodini yoki nomini yuboring va kinoni tezkor yuklab oling!</i>"
        f"{admin_note}"
    )


@router.message(Command("about"))
@router.message(F.text.lower().contains("bot haqida") | (F.text == "ℹ️ Bot Haqida"))
async def about_bot(message: Message):
    if message.from_user:
        await register_and_notify(message.bot, message.from_user)
    is_admin = is_admin_user(message.from_user)
    text = await asyncio.to_thread(get_about_text, is_admin)
    await message.answer(
        text,
        reply_markup=get_about_inline_keyboard(is_admin=is_admin),
        parse_mode="HTML",
    )


@router.callback_query(F.data == "open_about")
async def about_bot_callback(callback: CallbackQuery):
    if callback.from_user:
        await register_and_notify(callback.bot, callback.from_user)
    is_admin = is_admin_user(callback.from_user)
    text = await asyncio.to_thread(get_about_text, is_admin)
    await callback.message.edit_text(
        text,
        reply_markup=get_about_inline_keyboard(is_admin=is_admin),
        parse_mode="HTML",
    )
    await callback.answer()


@router.message(Command("users"))
async def admin_users_command(message: Message):
    if not is_admin_user(message.from_user):
        await message.answer("⛔ Bu bo'lim faqat bot admini uchun.")
        return
    if message.from_user:
        await register_and_notify(message.bot, message.from_user)
    text, markup = await asyncio.to_thread(format_admin_users_page, page=0)
    await message.answer(text, reply_markup=markup, parse_mode="HTML")


@router.callback_query(F.data.startswith("admin_users_"))
async def admin_users_callback(callback: CallbackQuery):
    if not is_admin_user(callback.from_user):
        await callback.answer("⛔ Bu bo'lim faqat bot admini uchun.", show_alert=True)
        return

    try:
        page = int(callback.data.split("_")[2])
    except (IndexError, ValueError):
        page = 0

    text, markup = await asyncio.to_thread(format_admin_users_page, page=page)
    try:
        await callback.message.edit_text(text, reply_markup=markup, parse_mode="HTML")
    except Exception:
        pass
    await callback.answer()


@router.my_chat_member()
async def handle_my_chat_member(event: ChatMemberUpdated):
    if event.chat.type != "private" or not event.from_user or event.from_user.is_bot:
        return

    new_status = event.new_chat_member.status
    if new_status in ("kicked", "left"):
        await asyncio.to_thread(
            mark_user_left,
            user_id=event.from_user.id,
            username=event.from_user.username,
            full_name=event.from_user.full_name,
        )
    elif new_status == "member":
        await register_and_notify(event.bot, event.from_user)
