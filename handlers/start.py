import html
from aiogram import Router, F
from aiogram.filters import CommandStart, Command
from aiogram.types import (
    Message, CallbackQuery,
    ReplyKeyboardMarkup, KeyboardButton,
    InlineKeyboardMarkup, InlineKeyboardButton
)
from aiogram.fsm.context import FSMContext
from services.db import add_user, get_users_count

router = Router()

def get_main_keyboard():
    keyboard = [
        [
            KeyboardButton(text="⚽ DLS Karta Yasash"),
            KeyboardButton(text="📖 Ismlar Ma'nosi")
        ],
        [
            KeyboardButton(text="🎬 Tabrik Video Yasash"),
            KeyboardButton(text="🖼️ Orqa Fon Olish")
        ],
        [
            KeyboardButton(text="🎨 Stiker Yasash"),
            KeyboardButton(text="ℹ️ Bot Haqida")
        ]
    ]
    return ReplyKeyboardMarkup(keyboard=keyboard, resize_keyboard=True, is_persistent=True)

def get_main_inline_keyboard():
    buttons = [
        [
            InlineKeyboardButton(text="⚽ DLS Karta Yasash", callback_data="open_dls"),
            InlineKeyboardButton(text="📖 Ismlar Ma'nosi", callback_data="open_names")
        ],
        [
            InlineKeyboardButton(text="🎬 Tabrik Video Yasash", callback_data="open_video"),
            InlineKeyboardButton(text="🖼️ Orqa Fon Olish", callback_data="open_bg")
        ],
        [
            InlineKeyboardButton(text="🎨 Stiker Yasash", callback_data="open_sticker"),
            InlineKeyboardButton(text="ℹ️ Bot Haqida", callback_data="open_about")
        ]
    ]
    return InlineKeyboardMarkup(inline_keyboard=buttons)

def get_about_inline_keyboard():
    buttons = [
        [InlineKeyboardButton(text="🔙 Asosiy Menyu", callback_data="open_main_menu")]
    ]
    return InlineKeyboardMarkup(inline_keyboard=buttons)

def get_welcome_text(full_name: str) -> str:
    safe_name = html.escape(full_name or "Foydalanuvchi")
    return (
        f"Assalomu alaykum, <b>{safe_name}</b>!\n\n"
        f"🤖 <b>Universal Multi-Funksional Botimizga xush kelibsiz!</b>\n\n"
        f"Kerakli xizmatlardan birini tanlang:\n"
        f"▫️ ⚽ <b>DLS Karta Yasash</b> – Haqiqiy DLS uslubidagi afsonaviy futbolchi kartasini yasang.\n"
        f"▫️ 📖 <b>Ismlar Ma'nosi</b> – Barcha ismlarning rasmiy va to'liq ma'nosini bilib oling.\n"
        f"▫️ 🎬 <b>Tabrik Video Yasash</b> – Ovozli, musiqali va fotosuratli maxsus bayram videolari yarating.\n"
        f"▫️ 🖼️ <b>Orqa Fon Olish</b> – Har qanday rasmning orqa fonini tozalab, shaffof PNG stikerga aylantiring.\n"
        f"▫️ 🎨 <b>Stiker Yasash</b> – Rasmning orqa fonini olib, xohlasangiz matn qo'shib tayyor Telegram stiker yasang.\n\n"
        f"<i>Quyidagi tugmalardan birini tanlang:</i> 👇"
    )

@router.message(CommandStart())
@router.message(F.text == "/")
async def cmd_start(message: Message, state: FSMContext):
    await state.clear()
    
    if message.from_user:
        add_user(
            user_id=message.from_user.id,
            username=message.from_user.username,
            full_name=message.from_user.full_name
        )
    
    welcome_text = get_welcome_text(message.from_user.full_name if message.from_user else "Foydalanuvchi")
    await message.answer(
        welcome_text,
        reply_markup=get_main_keyboard(),
        parse_mode="HTML"
    )
    await message.answer(
        "👇 <b>Asosiy Menyu:</b>",
        reply_markup=get_main_inline_keyboard(),
        parse_mode="HTML"
    )

@router.callback_query(F.data == "open_main_menu")
async def callback_main_menu(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    welcome_text = get_welcome_text(callback.from_user.full_name if callback.from_user else "Foydalanuvchi")
    await callback.message.edit_text(
        welcome_text,
        reply_markup=get_main_inline_keyboard(),
        parse_mode="HTML"
    )
    await callback.answer()

@router.message(F.text == "🔙 Asosiy Menyu")
async def back_to_main(message: Message, state: FSMContext):
    await state.clear()
    await message.answer(
        "Siz asosiy menyudasiz. Kerakli bo'limni tanlang: 👇",
        reply_markup=get_main_keyboard()
    )
    await message.answer(
        "👇 <b>Asosiy Menyu:</b>",
        reply_markup=get_main_inline_keyboard(),
        parse_mode="HTML"
    )

def get_about_text():
    total_users = get_users_count()
    return (
        "ℹ️ <b>Bot haqida ma'lumot:</b>\n\n"
        f"📊 <b>Foydalanuvchilar statistikasi:</b>\n"
        f"👥 <b>Jami foydalanuvchilar soni:</b> <code>{total_users}</code> ta\n"
        f"<i>(Har bir Telegram akkaunt faqat 1 marta hisoblanadi. Botni o'chirib qayta start bosilsa ham hisob 1 tadan oshmaydi)</i>\n\n"
        "Ushbu bot bitta joyda 5 ta kuchli xizmatni birlashtiradi:\n"
        "1. <b>DLS Karta Generator</b> - DLS 24/25 o'yinidagi barcha 14 xil fon bilan afsonaviy karta yaratish.\n"
        "2. <b>Ismlar ensiklopediyasi</b> - Ismlar.com va akademik lug'atlar orqali ismlar ma'nosi.\n"
        "3. <b>Tabrik Video Maker</b> - Musiqali va fotosuratli tantanali tabrik videoroliklar.\n"
        "4. <b>Orqa Fon Tozalash (Remove BG)</b> - Rasm orqa fonini qirqib olish va shaffof PNG qilish.\n"
        "5. <b>Stiker Yasash</b> - Rasm orqa fonini olib, ixtiyoriy matn bilan tayyor Telegram stiker yaratish.\n\n"
        "⚡ <i>Tezkor, sifatli va doimiy yangilanib boruvchi universal bot.</i>"
    )

@router.message(Command("about"))
@router.message(F.text.lower().contains("bot haqida") | (F.text == "ℹ️ Bot Haqida"))
async def about_bot(message: Message):
    if message.from_user:
        add_user(
            user_id=message.from_user.id,
            username=message.from_user.username,
            full_name=message.from_user.full_name
        )
    await message.answer(get_about_text(), reply_markup=get_about_inline_keyboard(), parse_mode="HTML")

@router.callback_query(F.data == "open_about")
async def about_bot_callback(callback: CallbackQuery):
    if callback.from_user:
        add_user(
            user_id=callback.from_user.id,
            username=callback.from_user.username,
            full_name=callback.from_user.full_name
        )
    await callback.message.edit_text(get_about_text(), reply_markup=get_about_inline_keyboard(), parse_mode="HTML")
    await callback.answer()

