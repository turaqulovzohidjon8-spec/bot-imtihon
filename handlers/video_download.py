import asyncio
import html
import shutil
from aiogram import Router, F
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (
    CallbackQuery,
    FSInputFile,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    Message,
    ReplyKeyboardMarkup,
)
from services.video_downloader import download_video_from_url, extract_valid_url

router = Router()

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


class VideoDownloadStates(StatesGroup):
    waiting_for_url = State()


def get_cancel_keyboard() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text="🔙 Asosiy Menyu")]],
        resize_keyboard=True,
    )


def get_after_download_keyboard() -> InlineKeyboardMarkup:
    buttons = [
        [InlineKeyboardButton(text="🔙 Asosiy Menyu", callback_data="open_main_menu")],
    ]
    return InlineKeyboardMarkup(inline_keyboard=buttons)


async def _send_intro(target_message: Message, state: FSMContext) -> None:
    await state.clear()
    await state.set_state(VideoDownloadStates.waiting_for_url)
    text = (
        "📥 <b>Video Yuklash bo'limiga xush kelibsiz!</b>\n\n"
        "YouTube (Shorts), Instagram (Reels/Post), TikTok, Facebook, Pinterest "
        "va boshqa platformalardan <b>video havolasini (link)</b> yuboring 🔗.\n\n"
        "<i>Bot videoni yuklab olib, tayyor holda yuboradi (Telegram limiti: 50 MB gacha).</i>"
    )
    await target_message.answer(text, reply_markup=get_cancel_keyboard(), parse_mode="HTML")


@router.message(Command("video", "download"))
@router.message(F.text == "📥 Video Yuklash")
async def start_video_download(message: Message, state: FSMContext):
    await _send_intro(message, state)


@router.callback_query(F.data == "open_video_dl")
async def start_video_download_cb(callback: CallbackQuery, state: FSMContext):
    await callback.answer()
    await _send_intro(callback.message, state)


@router.message(VideoDownloadStates.waiting_for_url, F.text)
async def handle_video_url(message: Message, state: FSMContext):
    if message.text in MENU_BUTTON_TEXTS:
        return

    url = extract_valid_url(message.text)
    if not url:
        await message.answer(
            "⚠️ Iltimos, to'g'ri video havolasini yuboring (masalan: <code>https://www.instagram.com/reel/...</code>).\n"
            "<i>Chiqish uchun \"🔙 Asosiy Menyu\" tugmasini bosing.</i>",
            parse_mode="HTML",
        )
        return

    loading_msg = await message.answer(
        "⏳ <b>Video yuklab olinmoqda...</b>\n<i>Iltimos, kuting (video hajmiga qarab 5-25 soniya).</i>",
        parse_mode="HTML",
    )

    result = None
    try:
        result = await asyncio.to_thread(download_video_from_url, url)
        await loading_msg.delete()

        safe_title = html.escape(result.title)
        caption = (
            f"✅ <b>{safe_title}</b>\n\n"
            "<i>Yana video yuklash uchun yangi havola yuboring yoki asosiy menyuga qayting.</i>"
        )
        video_file = FSInputFile(result.file_path)
        await message.answer_video(
            video=video_file,
            caption=caption,
            duration=result.duration,
            width=result.width,
            height=result.height,
            supports_streaming=True,
            reply_markup=get_after_download_keyboard(),
            parse_mode="HTML",
        )
    except ValueError as err:
        try:
            await loading_msg.delete()
        except Exception:
            pass
        if "FILE_TOO_LARGE" in str(err):
            await message.answer(
                "⚠️ <b>Video hajmi 50 MB dan katta!</b>\n"
                "Telegram botlari 50 MB dan katta fayllarni yubora olmaydi. "
                "Iltimos, qisqaroq yoki kichikroq hajmli video havolasini yuboring.",
                parse_mode="HTML",
            )
        else:
            await message.answer("⚠️ Ushbu havoladan videoni yuklab bo'lmadi. Boshqa havola yuborib ko'ring.")
    except Exception:
        try:
            await loading_msg.delete()
        except Exception:
            pass
        await message.answer(
            "⚠️ Videoni yuklab olishda xatolik yuz berdi.\n"
            "<i>Havola yopiq profilga tegishli bo'lishi, o'chirilgan bo'lishi yoki 50 MB dan katta bo'lishi mumkin.</i>",
            parse_mode="HTML",
        )
    finally:
        if result and result.temp_dir:
            shutil.rmtree(result.temp_dir, ignore_errors=True)


@router.message(VideoDownloadStates.waiting_for_url)
async def handle_video_url_invalid(message: Message):
    await message.answer("🔗 Iltimos, video havolasini (link) matn ko'rinishida yuboring!")
