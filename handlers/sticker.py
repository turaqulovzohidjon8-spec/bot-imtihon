import asyncio
from collections import OrderedDict
import html
import io
import logging
import uuid
from aiogram import Router, F
from aiogram.exceptions import TelegramBadRequest
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (
    BufferedInputFile,
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    InputSticker,
    KeyboardButton,
    Message,
    ReplyKeyboardMarkup,
    User,
)
from services.sticker_maker import create_sticker_outputs, extract_subject_png

logger = logging.getLogger(__name__)

router = Router()

MAX_TEXT_LEN = 60
MAX_DOWNLOAD_CACHE = 40
_DOWNLOAD_CACHE: OrderedDict[str, tuple[bytes, bytes]] = OrderedDict()

MENU_BUTTON_TEXTS = {
    "⚽ DLS Karta Yasash",
    "📖 Ismlar Ma'nosi",
    "🎬 Tabrik Video Yasash",
    "🖼️ Orqa Fon Olish",
    "🎨 Stiker Yasash",
    "📥 Video Yuklash",
    "ℹ️ Bot Haqida",
    "🔙 Asosiy Menyu",
}


class StickerStates(StatesGroup):
    waiting_for_photo = State()
    waiting_for_text_choice = State()
    waiting_for_text = State()
    waiting_for_style = State()


def get_cancel_keyboard() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text="🔙 Asosiy Menyu")]],
        resize_keyboard=True,
    )


def get_text_choice_keyboard() -> InlineKeyboardMarkup:
    buttons = [
        [InlineKeyboardButton(text="✍️ Ha, matn qo'shish", callback_data="stk_add_text")],
        [InlineKeyboardButton(text="🚀 Yo'q, matnsiz stiker yasash", callback_data="stk_no_text")],
        [InlineKeyboardButton(text="🔄 Boshqa rasm yuklash", callback_data="stk_new_photo")],
    ]
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def get_style_keyboard(position: str = "bottom") -> InlineKeyboardMarkup:
    pos_label = "Pastda ⬇️" if position == "bottom" else "Tepada ⬆️"
    buttons = [
        [
            InlineKeyboardButton(
                text=f"📍 Matn joyi: {pos_label} (almashtirish)",
                callback_data="stk_pos_toggle",
            )
        ],
        [
            InlineKeyboardButton(text="⚪ Oq", callback_data="stk_color_white"),
            InlineKeyboardButton(text="🟡 Sariq", callback_data="stk_color_yellow"),
            InlineKeyboardButton(text="🔴 Qizil", callback_data="stk_color_red"),
        ],
        [
            InlineKeyboardButton(text="🟢 Yashil", callback_data="stk_color_green"),
            InlineKeyboardButton(text="🔵 Moviy", callback_data="stk_color_blue"),
            InlineKeyboardButton(text="⚫ Qora", callback_data="stk_color_black"),
        ],
        [InlineKeyboardButton(text="◀️ Matnni o'zgartirish", callback_data="stk_edit_text")],
    ]
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def _store_download_files(webp_bytes: bytes, png_bytes: bytes) -> str:
    token = uuid.uuid4().hex[:10]
    _DOWNLOAD_CACHE[token] = (webp_bytes, png_bytes)
    while len(_DOWNLOAD_CACHE) > MAX_DOWNLOAD_CACHE:
        _DOWNLOAD_CACHE.popitem(last=False)
    return token


def get_after_sticker_keyboard(dl_token: str, pack_name: str | None = None) -> InlineKeyboardMarkup:
    buttons = []
    if pack_name:
        buttons.append(
            [
                InlineKeyboardButton(
                    text="📦 Stikerlarga qo'shish (Stiker pak)",
                    url=f"https://t.me/addstickers/{pack_name}",
                )
            ]
        )
    buttons.extend(
        [
            [
                InlineKeyboardButton(text="📥 WEBP yuklab olish", callback_data=f"stk_dl_webp_{dl_token}"),
                InlineKeyboardButton(text="🖼️ PNG yuklab olish", callback_data=f"stk_dl_png_{dl_token}"),
            ],
            [InlineKeyboardButton(text="🎨 Yana stiker yasash", callback_data="open_sticker")],
            [InlineKeyboardButton(text="🔙 Asosiy Menyu", callback_data="open_main_menu")],
        ]
    )
    return InlineKeyboardMarkup(inline_keyboard=buttons)


async def _add_to_user_sticker_pack(
    message: Message,
    user: User | None,
    webp_bytes: bytes,
) -> tuple[str | None, str | None]:
    """
    Stikerni foydalanuvchining shaxsiy Telegram stiker pakiga qo'shadi,
    shunda stiker bosilganda "Stikerlarga qo'shish" tugmasi chiqadi.
    """
    if user is None or user.is_bot:
        return None, None

    try:
        me = await message.bot.get_me()
        bot_username = me.username
        if not bot_username:
            return None, None

        first = (user.first_name or "Mening").strip()[:25]
        pack_title = f"{first} stikerlari (@{bot_username})"[:64]

        for suffix in ("", "_2", "_3", "_4", "_5"):
            pack_name = f"u{user.id}{suffix}_by_{bot_username}"
            if len(pack_name) > 64:
                continue

            input_sticker = InputSticker(
                sticker=BufferedInputFile(webp_bytes, filename="sticker.webp"),
                format="static",
                emoji_list=["🎨"],
            )

            try:
                existing = await message.bot.get_sticker_set(name=pack_name)
                if len(existing.stickers) >= 120:
                    continue
                await message.bot.add_sticker_to_set(
                    user_id=user.id,
                    name=pack_name,
                    sticker=input_sticker,
                )
            except TelegramBadRequest as err:
                err_msg = str(err).upper()
                if "STICKERSET_INVALID" in err_msg:
                    await message.bot.create_new_sticker_set(
                        user_id=user.id,
                        name=pack_name,
                        title=pack_title,
                        stickers=[input_sticker],
                    )
                elif "STICKERS_TOO_MUCH" in err_msg:
                    continue
                else:
                    logger.warning(f"Stiker pak xatoligi ({pack_name}): {err}")
                    return None, None

            updated = await message.bot.get_sticker_set(name=pack_name)
            if updated.stickers:
                return updated.stickers[-1].file_id, pack_name
            return None, pack_name
    except Exception as exc:
        logger.warning(f"Shaxsiy stiker pak yaratishda xatolik: {exc}")

    return None, None


async def _send_sticker_intro(target_message: Message, state: FSMContext) -> None:
    await state.clear()
    await state.set_state(StickerStates.waiting_for_photo)
    text = (
        "🎨 <b>Stiker Yasash bo'limiga xush kelibsiz!</b>\n\n"
        "Stikerga aylantirish uchun <b>rasm (foto)</b> yuboring 📸.\n\n"
        "<i>Bot rasmning orqa fonini avtomatik olib tashlaydi. "
        "Shundan so'ng xohlasangiz ustiga matn qo'shib tayyor Telegram stiker yasab beradi!</i>"
    )
    await target_message.answer(text, reply_markup=get_cancel_keyboard(), parse_mode="HTML")


async def _process_uploaded_image(message: Message, state: FSMContext, raw_bytes: bytes) -> None:
    loading_msg = await message.answer(
        "⏳ <b>Rasm tahlil qilinmoqda va orqa fon olib tashlanmoqda...</b>\n"
        "<i>Iltimos, kuting (3-5 soniya).</i>",
        parse_mode="HTML",
    )
    try:
        subject_png_bytes = await asyncio.to_thread(extract_subject_png, raw_bytes)
        await state.update_data(subject_png=subject_png_bytes, text_position="bottom")
        await state.set_state(StickerStates.waiting_for_text_choice)
        await loading_msg.delete()

        await message.answer(
            "✅ <b>Orqa fon muvaffaqiyatli olib tashlandi!</b>\n\n"
            "Endi stikerga <b>matn qo'shishni</b> xohlaysizmi?\n"
            "<i>(Xohlasangiz to'g'ridan-to'g'ri matn yozib yuborishingiz ham mumkin)</i>",
            reply_markup=get_text_choice_keyboard(),
            parse_mode="HTML",
        )
    except Exception:
        try:
            await loading_msg.delete()
        except Exception:
            pass
        await message.answer(
            "⚠️ Rasmni qayta ishlashda xatolik yuz berdi. Iltimos, boshqa aniqroq rasm yuborib ko'ring."
        )


async def _build_and_send_sticker(
    message: Message,
    state: FSMContext,
    user: User | None = None,
    text: str | None = None,
    text_color: str = "white",
    text_position: str = "bottom",
) -> None:
    data = await state.get_data()
    subject_png = data.get("subject_png")
    if not subject_png:
        await state.clear()
        await message.answer(
            "⚠️ Ma'lumot topilmadi. Qaytadan boshlash uchun <b>🎨 Stiker Yasash</b> tugmasini bosing.",
            parse_mode="HTML",
        )
        return

    loading_msg = await message.answer("⏳ <b>Stiker tayyorlanmoqda...</b>", parse_mode="HTML")
    try:
        webp_bytes, png_bytes = await asyncio.to_thread(
            create_sticker_outputs,
            subject_png,
            text,
            text_color,
            text_position,
        )
        pack_file_id, pack_name = await _add_to_user_sticker_pack(
            message,
            user or message.from_user,
            webp_bytes,
        )
        await loading_msg.delete()

        dl_token = _store_download_files(webp_bytes, png_bytes)
        from handlers.start import get_main_keyboard

        sticker_to_send = pack_file_id or BufferedInputFile(webp_bytes, filename="sticker.webp")
        await message.answer_sticker(sticker=sticker_to_send, reply_markup=get_main_keyboard())

        pack_hint = (
            "• <b>Stikerlarga qo'shish</b> uchun yuqoridagi stikerni bosing yoki quyidagi «📦 Stikerlarga qo'shish» tugmasidan foydalaning.\n"
            if pack_name
            else "• Telegramda saqlash uchun stiker ustiga bosib ko'ring.\n"
        )
        await message.answer(
            "✅ <b>Stikeringiz tayyor!</b>\n\n"
            f"{pack_hint}"
            "• Qurilmangizga fayl sifatida yuklab olish uchun WEBP/PNG tugmalarini bosing: 👇",
            reply_markup=get_after_sticker_keyboard(dl_token, pack_name=pack_name),
            parse_mode="HTML",
        )
    except Exception:
        try:
            await loading_msg.delete()
        except Exception:
            pass
        await message.answer("⚠️ Stiker yasashda xatolik yuz berdi. Iltimos, qaytadan urinib ko'ring.")
    finally:
        await state.clear()


@router.message(Command("stiker", "sticker"))
@router.message(F.text == "🎨 Stiker Yasash")
async def start_sticker_menu(message: Message, state: FSMContext):
    await _send_sticker_intro(message, state)


@router.callback_query(F.data == "open_sticker")
async def start_sticker_callback(callback: CallbackQuery, state: FSMContext):
    await callback.answer()
    await _send_sticker_intro(callback.message, state)


@router.message(StickerStates.waiting_for_photo, F.photo)
@router.message(StickerStates.waiting_for_text_choice, F.photo)
async def handle_sticker_photo(message: Message, state: FSMContext):
    photo = message.photo[-1]
    buf = io.BytesIO()
    await message.bot.download(photo, destination=buf)
    await _process_uploaded_image(message, state, buf.getvalue())


@router.message(StickerStates.waiting_for_photo, F.document)
async def handle_sticker_document(message: Message, state: FSMContext):
    doc = message.document
    is_img = bool(doc.mime_type and doc.mime_type.startswith("image/"))
    if not is_img and doc.file_name:
        is_img = doc.file_name.lower().endswith((".png", ".jpg", ".jpeg", ".webp"))

    if not is_img:
        await message.answer("⚠️ Iltimos, rasm faylini (.jpg, .png, .webp) yuboring!")
        return

    buf = io.BytesIO()
    await message.bot.download(doc, destination=buf)
    await _process_uploaded_image(message, state, buf.getvalue())


@router.message(StickerStates.waiting_for_photo, F.sticker)
async def handle_sticker_input(message: Message, state: FSMContext):
    stk = message.sticker
    if stk.is_animated or stk.is_video:
        await message.answer(
            "⚠️ Animatsion yoki video stikerlar qo'llab-quvvatlanmaydi. "
            "Iltimos, oddiy rasm (foto) yuboring 📸."
        )
        return

    buf = io.BytesIO()
    await message.bot.download(stk, destination=buf)
    await _process_uploaded_image(message, state, buf.getvalue())


@router.message(StickerStates.waiting_for_photo)
async def handle_sticker_photo_invalid(message: Message, state: FSMContext):
    if message.text in MENU_BUTTON_TEXTS:
        return
    await message.answer(
        "📸 Stiker yasash uchun iltimos <b>rasm (foto)</b> yuboring!\n"
        "<i>(Chiqish uchun \"🔙 Asosiy Menyu\" tugmasini bosing)</i>",
        parse_mode="HTML",
    )


@router.callback_query(F.data == "stk_no_text", StickerStates.waiting_for_text_choice)
async def handle_no_text(callback: CallbackQuery, state: FSMContext):
    await callback.answer()
    try:
        await callback.message.delete()
    except Exception:
        pass
    await _build_and_send_sticker(callback.message, state, user=callback.from_user, text=None)


@router.callback_query(F.data == "stk_add_text", StickerStates.waiting_for_text_choice)
async def handle_choose_add_text(callback: CallbackQuery, state: FSMContext):
    await callback.answer()
    await state.set_state(StickerStates.waiting_for_text)
    await callback.message.edit_text(
        "✍️ <b>Stikerga yoziladigan matnni yuboring:</b>\n"
        f"<i>(Masalan: Salom!, Gap yo'q, Jigarim — maksimum {MAX_TEXT_LEN} ta belgi)</i>",
        parse_mode="HTML",
    )


@router.callback_query(F.data == "stk_new_photo", StickerStates.waiting_for_text_choice)
async def handle_new_photo(callback: CallbackQuery, state: FSMContext):
    await callback.answer()
    await state.set_state(StickerStates.waiting_for_photo)
    await callback.message.edit_text(
        "📸 Yaxshi, stikerga aylantirish uchun <b>yangi rasm (foto)</b> yuboring:"
    , parse_mode="HTML")


async def _accept_sticker_text(message: Message, state: FSMContext, text: str) -> None:
    clean_text = text.strip()
    if not clean_text:
        await message.answer("⚠️ Bo'sh matn kiritib bo'lmaydi. Iltimos, matn yozing:")
        return

    if len(clean_text) > MAX_TEXT_LEN:
        await message.answer(
            f"⚠️ Matn juda uzun ({len(clean_text)} ta belgi). "
            f"Iltimos, {MAX_TEXT_LEN} ta belgidan oshmaydigan qisqa matn kiriting:"
        )
        return

    data = await state.get_data()
    position = data.get("text_position", "bottom")
    await state.update_data(sticker_text=clean_text)
    await state.set_state(StickerStates.waiting_for_style)

    safe_text = html.escape(clean_text)
    await message.answer(
        f"📝 Matn: <b>{safe_text}</b>\n\n"
        "🎨 <b>Matn rangini tanlang</b> (tanlashingiz bilan stiker yasaladi):",
        reply_markup=get_style_keyboard(position),
        parse_mode="HTML",
    )


@router.message(StickerStates.waiting_for_text_choice, F.text)
async def handle_direct_text_in_choice(message: Message, state: FSMContext):
    if message.text in MENU_BUTTON_TEXTS:
        return
    await _accept_sticker_text(message, state, message.text)


@router.message(StickerStates.waiting_for_text, F.text)
async def handle_sticker_text(message: Message, state: FSMContext):
    if message.text in MENU_BUTTON_TEXTS:
        return
    await _accept_sticker_text(message, state, message.text)


@router.message(StickerStates.waiting_for_text)
async def handle_sticker_text_invalid(message: Message):
    await message.answer("✍️ Iltimos, stikerga qo'shish uchun matn yozib yuboring:")


@router.callback_query(F.data == "stk_pos_toggle", StickerStates.waiting_for_style)
async def handle_toggle_position(callback: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    current_pos = data.get("text_position", "bottom")
    new_pos = "top" if current_pos == "bottom" else "bottom"
    await state.update_data(text_position=new_pos)
    await callback.message.edit_reply_markup(reply_markup=get_style_keyboard(new_pos))
    await callback.answer(
        "Matn tepaga qo'yildi ⬆️" if new_pos == "top" else "Matn pastga qo'yildi ⬇️"
    )


@router.callback_query(F.data == "stk_edit_text", StickerStates.waiting_for_style)
async def handle_edit_text(callback: CallbackQuery, state: FSMContext):
    await callback.answer()
    await state.set_state(StickerStates.waiting_for_text)
    await callback.message.edit_text(
        "✍️ <b>Yangi matnni kiriting:</b>\n"
        f"<i>(Maksimum {MAX_TEXT_LEN} ta belgi)</i>",
        parse_mode="HTML",
    )


@router.callback_query(F.data.startswith("stk_dl_"))
async def handle_download_sticker_file(callback: CallbackQuery):
    parts = callback.data.split("_", 3)
    if len(parts) != 4:
        await callback.answer("⚠️ Noto'g'ri so'rov.", show_alert=True)
        return

    fmt, token = parts[2], parts[3]
    cached = _DOWNLOAD_CACHE.get(token)
    if not cached:
        await callback.answer(
            "⚠️ Yuklash muddati tugagan. Iltimos, stikerni qaytadan yasang.",
            show_alert=True,
        )
        return

    webp_bytes, png_bytes = cached
    if fmt == "webp":
        doc_file = BufferedInputFile(webp_bytes, filename="stiker.webp")
        caption = "📥 <b>Tayyor stiker (WEBP)</b> — @Stickers botiga yoki qurilmangizga saqlash uchun."
    else:
        doc_file = BufferedInputFile(png_bytes, filename="stiker.png")
        caption = "🖼️ <b>Shaffof stiker rasmi (PNG)</b> — galereyaga saqlash va dizaynlar uchun."

    await callback.answer("Fayl yuborilmoqda...")
    await callback.message.answer_document(document=doc_file, caption=caption, parse_mode="HTML")


@router.callback_query(F.data.startswith("stk_color_"), StickerStates.waiting_for_style)
async def handle_select_color(callback: CallbackQuery, state: FSMContext):
    await callback.answer()
    color = callback.data.split("_", 2)[2]
    data = await state.get_data()
    text = data.get("sticker_text")
    position = data.get("text_position", "bottom")
    try:
        await callback.message.delete()
    except Exception:
        pass
    await _build_and_send_sticker(
        callback.message,
        state,
        user=callback.from_user,
        text=text,
        text_color=color,
        text_position=position,
    )
