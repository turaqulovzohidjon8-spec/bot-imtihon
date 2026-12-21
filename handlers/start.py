    import asyncio
import html
from aiogram import Router, F
from aiogram.exceptions import TelegramAPIError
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
from handlers.apk_menu import APK_CATALOG
from services.db import get_storage_label, get_users_count, mark_user_left
from services.user_tracker import format_admin_users_page, register_and_notify

router = Router()


def get_main_keyboard(is_admin: bool = False) -> ReplyKeyboardMarkup:
    keyboard = [
        [
            KeyboardButton(text="⚽ DLS Karta Yasash"),
            KeyboardButton(text="🎬 Tabrik Video Yasash"),
        ],
        [
            KeyboardButton(text="🖼️ Orqa Fon Olish"),
            KeyboardButton(text="📱 SIM karta kombinatsiyalar"),
        ],
        [
            KeyboardButton(text=APK_CATALOG[0]["label"]),
            KeyboardButton(text=APK_CATALOG[1]["label"]),
        ],
        [
            KeyboardButton(text=APK_CATALOG[2]["label"]),
            KeyboardButton(text=APK_CATALOG[3]["label"]),
        ],
        [
            KeyboardButton(text=APK_CATALOG[4]["label"]),
            KeyboardButton(text=APK_CATALOG[5]["label"]),
        ],
        [
            KeyboardButton(text=APK_CATALOG[6]["label"]),
            KeyboardButton(text="ℹ️ Bot Haqida"),
        ],
    ]
    return ReplyKeyboardMarkup(keyboard=keyboard, resize_keyboard=True, is_persistent=True)


def get_main_inline_keyboard(is_admin: bool = False) -> InlineKeyboardMarkup:
    buttons = [
        [
            InlineKeyboardButton(text="⚽ DLS Karta Yasash", callback_data="open_dls"),
            InlineKeyboardButton(text="🎬 Tabrik Video Yasash", callback_data="open_video"),
        ],
        [
            InlineKeyboardButton(text="🖼️ Orqa Fon Olish", callback_data="open_bg"),
            InlineKeyboardButton(text="📱 SIM karta kombinatsiyalar", callback_data="sim_menu"),
        ],
        [
            InlineKeyboardButton(text=APK_CATALOG[0]["label"], callback_data=f"apk_get:{APK_CATALOG[0]['key']}"),
            InlineKeyboardButton(text=APK_CATALOG[1]["label"], callback_data=f"apk_get:{APK_CATALOG[1]['key']}"),
        ],
        [
            InlineKeyboardButton(text=APK_CATALOG[2]["label"], callback_data=f"apk_get:{APK_CATALOG[2]['key']}"),
            InlineKeyboardButton(text=APK_CATALOG[3]["label"], callback_data=f"apk_get:{APK_CATALOG[3]['key']}"),
        ],
        [
            InlineKeyboardButton(text=APK_CATALOG[4]["label"], callback_data=f"apk_get:{APK_CATALOG[4]['key']}"),
            InlineKeyboardButton(text=APK_CATALOG[5]["label"], callback_data=f"apk_get:{APK_CATALOG[5]['key']}"),
        ],
        [
            InlineKeyboardButton(text=APK_CATALOG[6]["label"], callback_data=f"apk_get:{APK_CATALOG[6]['key']}"),
            InlineKeyboardButton(text="ℹ️ Bot Haqida", callback_data="open_about"),
        ],
    ]
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def get_about_inline_keyboard(is_admin: bool = False) -> InlineKeyboardMarkup:
    buttons = []
    if is_admin:
        buttons.append(
            [InlineKeyboardButton(text="📋 Qo'shilganlar ro'yxati (Baza)", callback_data="admin_users_0")]
        )
    buttons.append([InlineKeyboardButton(text="🔙 Asosiy Menyu", callback_data="open_main_menu")])
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def get_welcome_text(full_name: str) -> str:
    safe_name = html.escape(full_name or "Foydalanuvchi")
    return (
        f"Assalomu alaykum, <b>{safe_name}</b>!\n\n"
        f"🤖 <b>Foydali Menu Botimizga xush kelibsiz!</b>\n\n"
        f"Kerakli bo'limlardan birini tanlang:\n"
        f"▫️ ⚽ <b>DLS Karta Yasash</b> – Haqiqiy DLS uslubidagi futbolchi kartasini yasang.\n"
        f"▫️ 🎬 <b>Tabrik Video Yasash</b> – Musiqali va fotosuratli maxsus tabrik videolari yarating.\n"
        f"▫️ 🖼️ <b>Orqa Fon Olish</b> – Rasmning orqa fonini tozalab, shaffof PNG ga aylantiring.\n"
        f"▫️ 📱 <b>SIM karta kombinatsiyalar</b> – Barcha operatorlarning kerakli USSD va GSM kodlari.\n"
        f"▫️ 🎮 <b>DLS o'yinlari (20 / 21 / 22 / 23 / 24 / 25 / 27 Mod)</b> – Tugmani bosing, bot darhol APK ni yuboradi.\n"
        f"▫️ ℹ️ <b>Bot Haqida</b> – Bot statistikasi va ma'lumotlar.\n\n"
        f"<i>Quyidagi tugmalardan birini tanlang:</i> 👇"
    )


@router.message(CommandStart())
@router.message(F.text == "/")
async def cmd_start(message: Message, state: FSMContext):
    await state.clear()

    if message.from_user:
        await register_and_notify(message.bot, message.from_user)

    is_admin = is_admin_user(message.from_user)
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
    try:
        await callback.message.edit_text(
            welcome_text,
            reply_markup=get_main_inline_keyboard(is_admin=is_admin),
            parse_mode="HTML",
        )
    except TelegramAPIError:
        await callback.message.answer(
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
        "Siz asosiy menyudasiz. Kerakli bo'limni tanlang: 👇",
        reply_markup=get_main_keyboard(is_admin=is_admin),
    )
    await message.answer(
        "👇 <b>Asosiy Menyu:</b>",
        reply_markup=get_main_inline_keyboard(is_admin=is_admin),
        parse_mode="HTML",
    )


def get_about_text(is_admin: bool = False) -> str:
    total_users = get_users_count()
    storage_info = (
        f"\n🗄️ <b>Baza turi:</b> {html.escape(get_storage_label())}" if is_admin else ""
    )
    admin_note = (
        "\n\n👑 <i>Admin: Qo'shilgan va chiqib ketgan barcha foydalanuvchilar "
        "tartib raqami (1, 2, 3...) bilan bazada saqlangan.</i>"
        f"{storage_info}"
        if is_admin
        else ""
    )
    return (
        "ℹ️ <b>Bot haqida ma'lumot:</b>\n\n"
        f"📊 <b>Foydalanuvchilar statistikasi:</b>\n"
        f"👥 <b>Jami foydalanuvchilar soni:</b> <code>{total_users}</code> ta\n"
        f"<i>(Har bir Telegram akkaunt bazaga 1, 2, 3... tartib raqami bilan saqlanadi va chiqib ketsa ham o'chmaydi)</i>\n\n"
        "Botdagi xizmatlar:\n"
        "1. <b>DLS Karta Yasash</b> – DLS o'yinidagi 14 xil fon bilan futbolchi kartasi yaratish.\n"
        "2. <b>Tabrik Video Yasash</b> – Musiqali va fotosuratli tabrik videoroliklar tayyorlash.\n"
        "3. <b>Orqa Fon Olish</b> – Rasm orqa fonini qirqib olish va shaffof PNG qilish.\n"
        "4. <b>SIM karta kombinatsiyalar</b> – Uzmobile, Beeline, Ucell, Mobiuz, Humans va GSM USSD kodlari.\n"
        "5. <b>DLS o'yinlari</b> – DLS 20, 21, 22, 23, 24, 25 Mod va 27 Mod APK fayllarini to'g'ridan-to'g'ri menyudan olish.\n\n"
        "⚡ <i>Tezkor va qulay foydali menyu bot.</i>"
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
