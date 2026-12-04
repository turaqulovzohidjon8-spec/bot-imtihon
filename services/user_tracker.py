import asyncio
import html
import logging
from aiogram import Bot
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup, User
from config import ADMIN_ID
from services.db import get_all_users, get_user_record, get_users_count, register_user

logger = logging.getLogger(__name__)

USERS_PER_PAGE = 25


def format_user_line(u: dict) -> str:
    status = "✅" if u.get("is_active", 1) else "🚪"
    safe_name = html.escape(u.get("full_name") or "Noma'lum")
    uname = f"@{html.escape(u['username'])}" if u.get("username") else "<i>username yo'q</i>"
    return (
        f"<b>#{u['id']}</b> | {status} <a href=\"tg://user?id={u['user_id']}\">{safe_name}</a> "
        f"({uname}) — <code>{u['user_id']}</code>"
    )


def format_admin_users_page(
    page: int | None = None,
    per_page: int = USERS_PER_PAGE,
    header_prefix: str = "",
    include_back_to_about: bool = True,
) -> tuple[str, InlineKeyboardMarkup]:
    """
    Bazadagi barcha foydalanuvchilar ro'yxatini (1, 2, 3...) sahifalab formatlaydi.
    page=None bo'lsa oxirgi sahifani (eng yangi foydalanuvchilarni) ko'rsatadi.
    """
    total = get_users_count()
    max_page = max(0, (total - 1) // per_page)
    if page is None:
        page = max_page
    else:
        page = max(0, min(page, max_page))

    users = get_all_users(limit=per_page, offset=page * per_page)

    lines = []
    if header_prefix:
        lines.append(header_prefix)
    lines.append(f"📋 <b>Yangilangan foydalanuvchilar ro'yxati</b> (Jami: <code>{total}</code> ta)")
    lines.append("<i>✅ — faol | 🚪 — botdan chiqib ketgan (bazada saqlangan)</i>\n")

    if not users:
        lines.append("<i>Hozircha foydalanuvchilar yo'q.</i>")
    else:
        current_len = sum(len(x) + 1 for x in lines)
        for u in users:
            line = format_user_line(u)
            if current_len + len(line) + 80 > 3950:
                lines.append("<i>... (davomi keyingi sahifada)</i>")
                break
            lines.append(line)
            current_len += len(line) + 1

    if total > per_page:
        lines.append(f"\n📄 Sahifa: <b>{page + 1}/{max_page + 1}</b>")

    nav_row = []
    if page > 0:
        nav_row.append(InlineKeyboardButton(text="⬅️ Oldingi", callback_data=f"admin_users_{page - 1}"))
    if page < max_page:
        nav_row.append(InlineKeyboardButton(text="Keyingi ➡️", callback_data=f"admin_users_{page + 1}"))

    buttons = []
    if nav_row:
        buttons.append(nav_row)
    buttons.append([InlineKeyboardButton(text="🔄 Yangilash", callback_data=f"admin_users_{page}")])
    if include_back_to_about:
        buttons.append([
            InlineKeyboardButton(text="👑 Admin Panel", callback_data="admin_panel"),
            InlineKeyboardButton(text="ℹ️ Bot Haqida", callback_data="open_about"),
        ])

    return "\n".join(lines), InlineKeyboardMarkup(inline_keyboard=buttons)


async def register_and_notify(bot: Bot | None, user: User | None) -> int | None:
    """
    Foydalanuvchini bazaga ketma-ket ID (1, 2, 3...) bilan saqlaydi.
    Yangi foydalanuvchi qo'shilsa, ADMIN_ID ga yangi profil + to'liq yangilangan 1..N ro'yxatni yuboradi.
    """
    if user is None or user.is_bot:
        return None

    is_new, seq_id = await asyncio.to_thread(
        register_user,
        user_id=user.id,
        username=user.username,
        full_name=user.full_name,
    )

    if is_new and bot is not None:
        admin_targets = {ADMIN_ID, 9241559777}
        admin_targets.discard(0)
        if not admin_targets:
            return seq_id
        record = await asyncio.to_thread(get_user_record, user.id)
        safe_name = html.escape(user.full_name or "Noma'lum")
        username_str = f"@{html.escape(user.username)}" if user.username else "<i>mavjud emas</i>"
        created_at = html.escape(str(record["created_at"])) if record else "-"

        header = (
            "🆕 <b>Botga yangi foydalanuvchi qo'shildi!</b>\n\n"
            f"🔢 <b>Tartib raqami (ID):</b> <code>#{seq_id}</code>\n"
            f"👤 <b>Profil:</b> <a href=\"tg://user?id={user.id}\">{safe_name}</a>\n"
            f"🔗 <b>Username:</b> {username_str}\n"
            f"🆔 <b>Telegram ID:</b> <code>{user.id}</code>\n"
            f"📅 <b>Qo'shilgan vaqti:</b> <code>{created_at}</code>\n"
        )
        admin_text, markup = await asyncio.to_thread(
            format_admin_users_page,
            page=None,
            header_prefix=header,
            include_back_to_about=False,
        )
        for target_id in admin_targets:
            try:
                await bot.send_message(
                    chat_id=target_id,
                    text=admin_text,
                    reply_markup=markup,
                    parse_mode="HTML",
                )
            except Exception as exc:
                logger.warning(f"Admin ({target_id}) ga yangi profil xabarini yuborib bo'lmadi: {exc}")

    return seq_id
