import asyncio
import html
import json
import logging
import os
import re
import secrets
from pathlib import Path
from typing import Any

from aiogram import F, Router
from aiogram.enums import ChatAction
from aiogram.exceptions import TelegramAPIError, TelegramEntityTooLarge
from aiogram.filters import Command, StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.types import (
    CallbackQuery,
    FSInputFile,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
)

from config import APK_DIR, DATA_DIR, TELEGRAM_API_URL, is_admin_user

logger = logging.getLogger(__name__)
router = Router()

APK_MENU_BUTTON_TEXT = "📦 APK Fayllar"
APK_REGISTRY_PATH = DATA_DIR / "apk_files.json"
MAX_CLOUD_UPLOAD_BYTES = 50 * 1000 * 1000  # Telegram standart Bot API chegarasi (~50 MB)

APK_CATALOG: list[dict[str, Any]] = [
    {
        "key": "dls20",
        "label": "🎮 DLS 20 Offline",
        "file_name": "DLS20-offline.apk",
        "fallback_size": 360246954,
        "description": "Dream League Soccer 20 (Offline versiya)",
    },
    {
        "key": "dls21",
        "label": "🎮 DLS 21 Offline",
        "file_name": "DLS21_offline.apk",
        "fallback_size": 411405799,
        "description": "Dream League Soccer 21 (Offline versiya)",
    },
    {
        "key": "dls22",
        "label": "🎮 DLS 22 Infinito",
        "file_name": "DLS22_INFINITO.apk",
        "fallback_size": 538179196,
        "description": "Dream League Soccer 22 (Infinito mod)",
    },
    {
        "key": "dls23",
        "label": "🎮 DLS 23 Infinito",
        "file_name": "DLS23_INFINITO.apk",
        "fallback_size": 586062556,
        "description": "Dream League Soccer 23 (Infinito mod)",
    },
    {
        "key": "dls24",
        "label": "🎮 DLS 24 (100M)",
        "file_name": "DLS24_100M_ARM64_ARMV7.apk",
        "fallback_size": 576090812,
        "description": "Dream League Soccer 24 (ARM64 / ARMv7)",
    },
    {
        "key": "dls25",
        "label": "🎮 DLS 25 Mod",
        "file_name": "DLS25 bau - huyen thoai ban chia se.apk",
        "fallback_size": 864219451,
        "description": "Dream League Soccer 25 (Mod versiya)",
    },
    {
        "key": "dls27",
        "label": "🎮 DLS 27 Mod",
        "file_name": "DLS 27 UZB Zohidjon.apk",
        "fallback_size": 868821658,
        "description": "Dream League Soccer 27 (UZB Mod versiya)",
    },
]

APK_BY_KEY: dict[str, dict[str, Any]] = {item["key"]: item for item in APK_CATALOG}
APK_BY_LABEL: dict[str, dict[str, Any]] = {item["label"]: item for item in APK_CATALOG}

# Admin yuborgan, lekin nomi avtomatik mos kelmagan APK larni vaqtincha ushlab turish
_PENDING_ADMIN_UPLOADS: dict[str, dict[str, Any]] = {}


def _format_size(size_bytes: int) -> str:
    if not size_bytes or size_bytes <= 0:
        return "—"
    mb = size_bytes / (1024 * 1024)
    if mb >= 1024:
        return f"{mb / 1024:.2f} GB"
    return f"{mb:.1f} MB"


def _normalize_name(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", (name or "").lower())


def _load_registry() -> dict[str, dict[str, Any]]:
    if not APK_REGISTRY_PATH.exists():
        return {}
    try:
        raw = json.loads(APK_REGISTRY_PATH.read_text(encoding="utf-8"))
        return raw if isinstance(raw, dict) else {}
    except Exception as exc:
        logger.warning(f"APK registry o'qishda xatolik: {exc}")
        return {}


def _save_registry(data: dict[str, dict[str, Any]]) -> None:
    APK_REGISTRY_PATH.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = APK_REGISTRY_PATH.with_suffix(".tmp")
    tmp_path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp_path, APK_REGISTRY_PATH)


def _update_registry_entry(key: str, updates: dict[str, Any]) -> None:
    registry = _load_registry()
    item = APK_BY_KEY[key]
    entry = dict(registry.get(key) or {})
    entry.setdefault("file_name", item["file_name"])
    entry.setdefault("size_bytes", item["fallback_size"])
    entry.update(updates)
    registry[key] = entry
    _save_registry(registry)


def _resolve_apk_state(item: dict[str, Any], registry: dict[str, dict[str, Any]]) -> dict[str, Any]:
    key = item["key"]
    entry = registry.get(key) or {}
    env_key = key.upper()

    file_id = (os.getenv(f"APK_FILE_ID_{env_key}") or entry.get("file_id") or "").strip()
    url = (os.getenv(f"APK_URL_{env_key}") or entry.get("url") or "").strip()
    channel_id = str(entry.get("channel_id") or "").strip()
    message_id = entry.get("message_id")
    file_name = (entry.get("file_name") or item["file_name"]).strip()

    local_path: Path = APK_DIR / item["file_name"]
    local_exists = local_path.is_file()
    local_size = local_path.stat().st_size if local_exists else 0

    stored_size = int(entry.get("size_bytes") or 0)
    size_bytes = local_size or stored_size or int(item["fallback_size"])
    can_direct_upload = local_exists and (local_size <= MAX_CLOUD_UPLOAD_BYTES or bool(TELEGRAM_API_URL))
    has_channel_copy = bool(channel_id and message_id)

    is_ready = bool(file_id or has_channel_copy or can_direct_upload or url)
    if file_id:
        source_mode = "file_id"
    elif has_channel_copy:
        source_mode = "channel"
    elif can_direct_upload:
        source_mode = "local"
    elif url:
        source_mode = "url"
    elif local_exists:
        source_mode = "local_too_large"
    else:
        source_mode = "missing"

    return {
        "key": key,
        "label": item["label"],
        "description": item["description"],
        "file_name": file_name,
        "local_path": local_path,
        "local_exists": local_exists,
        "size_bytes": size_bytes,
        "size_text": _format_size(size_bytes),
        "file_id": file_id,
        "url": url,
        "channel_id": channel_id,
        "message_id": message_id,
        "is_ready": is_ready,
        "source_mode": source_mode,
    }


def _build_apk_menu_text(is_admin: bool = False) -> str:
    admin_hint = (
        "\n\n👑 <i>Admin: Katta APK fayllarni (50 MB+) botga Telegram Desktop orqali "
        "yuboring yoki /setapk buyrug'idan foydalaning — bot file_id ni avtomatik saqlaydi.</i>"
        if is_admin
        else ""
    )
    return (
        "📦 <b>DLS APK Fayllar menyusi</b>\n\n"
        "Kerakli o'yin versiyasini tanlang — bot sizga o'sha APK faylini yuboradi:\n"
        "<i>(Hajmi tugma yonida ko'rsatilgan)</i>"
        f"{admin_hint}"
    )


def get_apk_menu_keyboard(is_admin: bool = False) -> InlineKeyboardMarkup:
    registry = _load_registry()
    rows: list[list[InlineKeyboardButton]] = []
    for item in APK_CATALOG:
        info = _resolve_apk_state(item, registry)
        prefix = ""
        if is_admin:
            prefix = "✅ " if info["is_ready"] else "⏳ "
        rows.append(
            [
                InlineKeyboardButton(
                    text=f"{prefix}{info['label']} • {info['size_text']}",
                    callback_data=f"apk_get:{info['key']}",
                )
            ]
        )
    rows.append([InlineKeyboardButton(text="🔙 Asosiy Menyu", callback_data="open_main_menu")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def _apk_back_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="🔙 Asosiy Menyu", callback_data="open_main_menu")],
        ]
    )


def _build_apk_caption(info: dict[str, Any]) -> str:
    return (
        f"<b>{html.escape(info['label'])}</b>\n"
        f"📄 Fayl: <code>{html.escape(info['file_name'])}</code>\n"
        f"💾 Hajmi: <b>{info['size_text']}</b>\n\n"
        f"ℹ️ {html.escape(info['description'])}"
    )


def _admin_attach_hint(info: dict[str, Any]) -> str:
    return (
        f"⚠️ <b>{html.escape(info['label'])}</b> hozircha Telegram serveriga ulanmagan.\n\n"
        f"📄 Fayl: <code>{html.escape(info['file_name'])}</code>\n"
        f"💾 Hajmi: <b>{info['size_text']}</b>\n\n"
        "Telegram standart Bot API bir martalik to'g'ridan-to'g'ri yuklashda "
        "<b>50 MB</b> chegarasiga ega. Shu sababli bu APK ni bir marta Telegram'ga yuklab ulash kerak:\n\n"
        "1️⃣ Telegram Desktop'dan shu APK faylini to'g'ridan-to'g'ri bot chatiga yuboring "
        f"(captionga <code>{info['key']}</code> yozishingiz mumkin) — bot <code>file_id</code> ni avtomatik saqlaydi "
        "va barcha foydalanuvchilarga darhol yubora oladi (2 GB gacha!).\n"
        f"2️⃣ Yoki havola ulang: <code>/setapkurl {info['key']} https://...</code>\n"
        "3️⃣ Yoki lokal Bot API server ishlatsangiz, <code>TELEGRAM_API_URL</code> o'rnating."
    )


def _build_admin_status_text() -> str:
    registry = _load_registry()
    mode_labels = {
        "file_id": "✅ Telegram file_id (tayyor)",
        "channel": "📢 Kanal nusxasi (tayyor)",
        "local": "💻 Lokal fayl (tayyor)",
        "url": "🌐 Tashqi havola (tayyor)",
        "local_too_large": "⏳ Lokal bor, lekin >50 MB (Telegram'ga yuklash kerak)",
        "missing": "⏳ Ulanmagan",
    }
    lines = ["📦 <b>APK fayllar holati (Admin):</b>\n"]
    for item in APK_CATALOG:
        info = _resolve_apk_state(item, registry)
        lines.append(
            f"• <b>{html.escape(info['label'])}</b> (<code>{info['key']}</code>) — {info['size_text']}\n"
            f"  └ {mode_labels[info['source_mode']]}"
        )
    lines.append(
        "\n<b>Ulash usullari:</b>\n"
        "• APK faylni botga yuboring (avtomatik saqlaydi, 2 GB gacha)\n"
        "• <code>/setapkurl &lt;key&gt; &lt;https://...&gt;</code> — havola ulash\n"
        "• <code>/delapk &lt;key&gt;</code> — ulangan file_id/havolani o'chirish"
    )
    return "\n".join(lines)


def _extract_key_from_text(text: str | None) -> str | None:
    if not text:
        return None
    lowered = text.lower()
    for key in APK_BY_KEY:
        if re.search(rf"\b{re.escape(key)}\b", lowered):
            return key
    return None


def _match_key_by_filename(file_name: str | None) -> str | None:
    if not file_name:
        return None
    norm = _normalize_name(file_name)
    for item in APK_CATALOG:
        if _normalize_name(item["file_name"]) == norm:
            return item["key"]
    return None


def _save_document_binding(key: str, file_id: str, file_name: str | None, file_size: int | None) -> dict[str, Any]:
    item = APK_BY_KEY[key]
    updates: dict[str, Any] = {
        "file_id": file_id,
        "file_name": file_name or item["file_name"],
    }
    if file_size and file_size > 0:
        updates["size_bytes"] = int(file_size)
    _update_registry_entry(key, updates)
    return _resolve_apk_state(item, _load_registry())


@router.message(Command("apk"))
@router.message(F.text == APK_MENU_BUTTON_TEXT)
@router.message(F.text.lower().contains("apk fayl"))
async def open_apk_menu(message: Message, state: FSMContext):
    await state.clear()
    is_admin = is_admin_user(message.from_user)
    text = await asyncio.to_thread(_build_apk_menu_text, is_admin)
    markup = await asyncio.to_thread(get_apk_menu_keyboard, is_admin)
    await message.answer(text, reply_markup=markup, parse_mode="HTML")


@router.callback_query(F.data == "apk_menu")
async def apk_menu_callback(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    is_admin = is_admin_user(callback.from_user)
    text = await asyncio.to_thread(_build_apk_menu_text, is_admin)
    markup = await asyncio.to_thread(get_apk_menu_keyboard, is_admin)
    try:
        await callback.message.edit_text(text, reply_markup=markup, parse_mode="HTML")
    except TelegramAPIError:
        await callback.message.answer(text, reply_markup=markup, parse_mode="HTML")
    await callback.answer()


async def _send_apk_to_chat(
    key: str,
    target_message: Message,
    user: Any,
    callback: CallbackQuery | None = None,
) -> None:
    item = APK_BY_KEY.get(key)
    if not item:
        if callback:
            await callback.answer("Bu APK topilmadi.", show_alert=True)
        return

    is_admin = is_admin_user(user)
    registry = await asyncio.to_thread(_load_registry)
    info = _resolve_apk_state(item, registry)
    caption = _build_apk_caption(info)
    back_kb = _apk_back_keyboard()

    if info["file_id"]:
        if callback:
            await callback.answer("Yuborilmoqda...")
        try:
            await target_message.bot.send_chat_action(target_message.chat.id, ChatAction.UPLOAD_DOCUMENT)
        except TelegramAPIError:
            pass
        try:
            await target_message.answer_document(
                document=info["file_id"],
                caption=caption,
                reply_markup=back_kb,
                parse_mode="HTML",
            )
            return
        except TelegramAPIError as exc:
            logger.warning(f"APK file_id yuborishda xatolik ({key}): {exc}")
            if is_admin:
                await target_message.answer(
                    f"⚠️ <code>{html.escape(info['file_name'])}</code> uchun saqlangan "
                    f"<code>file_id</code> ishlamadi:\n<code>{html.escape(str(exc))}</code>\n\n"
                    "Faylni botga qayta yuborib yangilab oling.",
                    reply_markup=back_kb,
                    parse_mode="HTML",
                )
                return

    if info["channel_id"] and info["message_id"]:
        if callback:
            await callback.answer("Yuborilmoqda...")
        try:
            await target_message.bot.copy_message(
                chat_id=target_message.chat.id,
                from_chat_id=info["channel_id"],
                message_id=int(info["message_id"]),
                caption=caption,
                reply_markup=back_kb,
                parse_mode="HTML",
            )
            return
        except (TelegramAPIError, ValueError) as exc:
            logger.warning(f"APK kanal nusxasi yuborishda xatolik ({key}): {exc}")

    if info["source_mode"] == "local":
        if callback:
            await callback.answer("Fayl yuklanmoqda...")
        status_msg = await target_message.answer(
            f"⏳ <b>{html.escape(info['label'])}</b> ({info['size_text']}) yuklanmoqda, biroz kuting...",
            parse_mode="HTML",
        )
        try:
            await target_message.bot.send_chat_action(target_message.chat.id, ChatAction.UPLOAD_DOCUMENT)
            sent = await target_message.answer_document(
                document=FSInputFile(info["local_path"], filename=item["file_name"]),
                caption=caption,
                reply_markup=back_kb,
                parse_mode="HTML",
                request_timeout=600,
            )
            if sent.document and sent.document.file_id:
                await asyncio.to_thread(
                    _save_document_binding,
                    key,
                    sent.document.file_id,
                    sent.document.file_name or item["file_name"],
                    sent.document.file_size or info["size_bytes"],
                )
            try:
                await status_msg.delete()
            except TelegramAPIError:
                pass
            return
        except TelegramEntityTooLarge:
            try:
                await status_msg.delete()
            except TelegramAPIError:
                pass
            if is_admin:
                await target_message.answer(
                    _admin_attach_hint(info),
                    reply_markup=back_kb,
                    parse_mode="HTML",
                )
            else:
                await target_message.answer(
                    f"⏳ <b>{html.escape(info['label'])}</b> ({info['size_text']}) hozircha yuklanmoqda. "
                    "Tez orada tayyor bo'ladi!",
                    reply_markup=back_kb,
                    parse_mode="HTML",
                )
            return
        except TelegramAPIError as exc:
            logger.warning(f"APK lokal yuborishda xatolik ({key}): {exc}")
            try:
                await status_msg.delete()
            except TelegramAPIError:
                pass
            if is_admin:
                await target_message.answer(
                    f"⚠️ Yuklashda xatolik: <code>{html.escape(str(exc))}</code>",
                    reply_markup=back_kb,
                    parse_mode="HTML",
                )
                return

    if info["url"]:
        if callback:
            await callback.answer()
        kb = InlineKeyboardMarkup(
            inline_keyboard=[
                [InlineKeyboardButton(text="⬇️ APK yuklab olish", url=info["url"])],
                [InlineKeyboardButton(text="🔙 Asosiy Menyu", callback_data="open_main_menu")],
            ]
        )
        await target_message.answer(
            caption + "\n\n👇 Yuklab olish uchun quyidagi tugmani bosing:",
            reply_markup=kb,
            parse_mode="HTML",
        )
        return

    if callback:
        await callback.answer()
    if is_admin:
        await target_message.answer(
            _admin_attach_hint(info),
            reply_markup=back_kb,
            parse_mode="HTML",
        )
    else:
        await target_message.answer(
            f"⏳ <b>{html.escape(info['label'])}</b> ({info['size_text']}) "
            "hozircha Telegram serveriga yuklanmoqda.\n"
            "Tez orada shu yerdan yuklab olishingiz mumkin!",
            reply_markup=back_kb,
            parse_mode="HTML",
        )


@router.message(F.text.in_(APK_BY_LABEL))
async def send_apk_from_button(message: Message, state: FSMContext):
    await state.clear()
    item = APK_BY_LABEL.get(message.text or "")
    if not item:
        return
    await _send_apk_to_chat(item["key"], message, message.from_user)


@router.message(Command(*APK_BY_KEY.keys()))
async def send_apk_from_command(message: Message, state: FSMContext):
    await state.clear()
    cmd = (message.text or "").split(maxsplit=1)[0].lstrip("/").split("@", 1)[0].lower()
    if cmd in APK_BY_KEY:
        await _send_apk_to_chat(cmd, message, message.from_user)


@router.callback_query(F.data.startswith("apk_get:"))
async def send_selected_apk(callback: CallbackQuery):
    key = callback.data.split(":", 1)[1].strip().lower()
    await _send_apk_to_chat(key, callback.message, callback.from_user, callback=callback)


@router.message(Command("setapk"))
async def admin_setapk_status(message: Message):
    if not is_admin_user(message.from_user):
        await message.answer("⛔ Bu buyruq faqat bot admini uchun.")
        return
    text = await asyncio.to_thread(_build_admin_status_text)
    await message.answer(text, parse_mode="HTML")


@router.message(Command("setapkurl"))
async def admin_setapk_url(message: Message):
    if not is_admin_user(message.from_user):
        await message.answer("⛔ Bu buyruq faqat bot admini uchun.")
        return

    parts = (message.text or "").split(maxsplit=2)
    if len(parts) < 3:
        keys = ", ".join(APK_BY_KEY.keys())
        await message.answer(
            f"Foydalanish: <code>/setapkurl &lt;key&gt; &lt;https://...&gt;</code>\n"
            f"Kalitlar: <code>{keys}</code>",
            parse_mode="HTML",
        )
        return

    key = parts[1].strip().lower()
    url = parts[2].strip()
    if key not in APK_BY_KEY:
        await message.answer(f"⛔ Noma'lum kalit: <code>{html.escape(key)}</code>", parse_mode="HTML")
        return
    if not url.startswith(("https://", "http://")):
        await message.answer("⛔ Havola <code>https://</code> yoki <code>http://</code> bilan boshlanishi kerak.", parse_mode="HTML")
        return

    await asyncio.to_thread(_update_registry_entry, key, {"url": url})
    await message.answer(
        f"✅ <b>{html.escape(APK_BY_KEY[key]['label'])}</b> uchun havola saqlandi!\n"
        f"🔗 {html.escape(url)}",
        parse_mode="HTML",
    )


@router.message(Command("delapk"))
async def admin_delapk(message: Message):
    if not is_admin_user(message.from_user):
        await message.answer("⛔ Bu buyruq faqat bot admini uchun.")
        return

    parts = (message.text or "").split(maxsplit=1)
    if len(parts) < 2:
        await message.answer("Foydalanish: <code>/delapk &lt;key&gt;</code>", parse_mode="HTML")
        return

    key = parts[1].strip().lower()
    if key not in APK_BY_KEY:
        await message.answer(f"⛔ Noma'lum kalit: <code>{html.escape(key)}</code>", parse_mode="HTML")
        return

    await asyncio.to_thread(
        _update_registry_entry,
        key,
        {"file_id": "", "url": "", "channel_id": "", "message_id": None},
    )
    await message.answer(
        f"🗑 <b>{html.escape(APK_BY_KEY[key]['label'])}</b> bog'lanishi tozalandi.",
        parse_mode="HTML",
    )


@router.message(StateFilter(None), F.document)
async def admin_upload_apk_document(message: Message):
    if not is_admin_user(message.from_user):
        return

    doc = message.document
    if not doc:
        return

    file_name = (doc.file_name or "").strip()
    mime_type = (doc.mime_type or "").lower()
    caption_key = _extract_key_from_text(message.caption)
    is_apk = file_name.lower().endswith(".apk") or "android.package-archive" in mime_type
    if not is_apk and not caption_key:
        return

    matched_key = caption_key or _match_key_by_filename(file_name)
    if matched_key:
        info = await asyncio.to_thread(
            _save_document_binding,
            matched_key,
            doc.file_id,
            file_name,
            doc.file_size,
        )
        await message.answer(
            f"✅ <b>{html.escape(info['label'])}</b> muvaffaqiyatli saqlandi!\n\n"
            f"📄 Fayl: <code>{html.escape(info['file_name'])}</code>\n"
            f"💾 Hajmi: <b>{info['size_text']}</b>\n"
            f"🔑 Render ENV uchun (ixtiyoriy):\n"
            f"<code>APK_FILE_ID_{matched_key.upper()}={html.escape(doc.file_id)}</code>",
            reply_markup=_apk_back_keyboard(),
            parse_mode="HTML",
        )
        return

    # Nomi mos kelmasa, admin qaysi tugmaga ulashni bir bosishda tanlaydi
    if len(_PENDING_ADMIN_UPLOADS) >= 20:
        oldest = next(iter(_PENDING_ADMIN_UPLOADS))
        _PENDING_ADMIN_UPLOADS.pop(oldest, None)

    token = secrets.token_hex(4)
    _PENDING_ADMIN_UPLOADS[token] = {
        "file_id": doc.file_id,
        "file_name": file_name or "app.apk",
        "file_size": doc.file_size or 0,
        "admin_id": message.from_user.id,
    }
    rows = [
        [
            InlineKeyboardButton(
                text=item["label"],
                callback_data=f"apk_bind:{token}:{item['key']}",
            )
        ]
        for item in APK_CATALOG
    ]
    await message.answer(
        f"📥 APK qabul qilindi: <code>{html.escape(file_name or 'app.apk')}</code> "
        f"({_format_size(doc.file_size or 0)})\n\n"
        "Bu faylni qaysi menyu tugmasiga biriktiraylik?",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=rows),
        parse_mode="HTML",
    )


@router.callback_query(F.data.startswith("apk_bind:"))
async def admin_bind_apk_callback(callback: CallbackQuery):
    if not is_admin_user(callback.from_user):
        await callback.answer("⛔ Faqat admin uchun.", show_alert=True)
        return

    parts = callback.data.split(":", 2)
    if len(parts) != 3:
        await callback.answer("Noto'g'ri ma'lumot.", show_alert=True)
        return

    _, token, key = parts
    if key not in APK_BY_KEY:
        await callback.answer("Noma'lum APK kaliti.", show_alert=True)
        return

    pending = _PENDING_ADMIN_UPLOADS.pop(token, None)
    if not pending:
        await callback.answer("Bu yuklash muddati tugagan. Faylni qayta yuboring.", show_alert=True)
        return

    info = await asyncio.to_thread(
        _save_document_binding,
        key,
        pending["file_id"],
        pending["file_name"],
        pending["file_size"],
    )
    await callback.message.edit_text(
        f"✅ <b>{html.escape(info['label'])}</b> muvaffaqiyatli saqlandi!\n\n"
        f"📄 Fayl: <code>{html.escape(info['file_name'])}</code>\n"
        f"💾 Hajmi: <b>{info['size_text']}</b>\n"
        f"🔑 Render ENV uchun (ixtiyoriy):\n"
        f"<code>APK_FILE_ID_{key.upper()}={html.escape(pending['file_id'])}</code>",
        reply_markup=_apk_back_keyboard(),
        parse_mode="HTML",
    )
    await callback.answer("Saqlandi!")
