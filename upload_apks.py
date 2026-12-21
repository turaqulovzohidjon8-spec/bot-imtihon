"""
Papkadagi katta APK fayllarni (50 MB+) Telethon orqali Telegram bot chatiga
avtomatik yuklaydigan yordamchi skript.

Ishlatish:
  1. pip install telethon
  2. https://my.telegram.org saytidan api_id va api_hash oling
  3. Bot ishlab turgan holatda (lokal yoki Render'da) ishga tushiring:
       python upload_apks.py
     Bitta APK sinash uchun:
       python upload_apks.py --only dls27
     Oldin ulanganlarini ham qayta yuklash uchun:
       python upload_apks.py --force
"""

import argparse
import asyncio
import os
import re
import sys
import time
from pathlib import Path

import requests

from config import ADMIN_ID, ADMIN_USERNAMES, APK_DIR, BOT_TOKEN, DATA_DIR
from handlers.apk_menu import APK_BY_KEY, APK_CATALOG, _format_size, _load_registry

try:
    from telethon import TelegramClient
    from telethon.errors import SessionPasswordNeededError
except ImportError:
    print("\n[!] Telethon o'rnatilmagan. Avval quyidagi buyruqni ishga tushiring:\n")
    print("    pip install telethon\n")
    sys.exit(1)

SESSION_PATH = DATA_DIR / "uploader"
_ENV_LINE_RE = re.compile(r"(APK_FILE_ID_[A-Z0-9_]+=[A-Za-z0-9_\-]+)")


def _detect_bot_username(cli_bot: str | None) -> str:
    if cli_bot:
        return cli_bot.strip().lstrip("@")
    env_bot = (os.getenv("BOT_USERNAME") or "").strip().lstrip("@")
    if env_bot:
        return env_bot
    if not BOT_TOKEN:
        raise RuntimeError("BOT_TOKEN topilmadi. --bot @bot_username bilan kiriting.")
    resp = requests.get(f"https://api.telegram.org/bot{BOT_TOKEN}/getMe", timeout=15)
    resp.raise_for_status()
    payload = resp.json()
    if not payload.get("ok") or not payload.get("result", {}).get("username"):
        raise RuntimeError(f"Bot username aniqlanmadi: {payload}")
    return str(payload["result"]["username"])


def _read_api_credentials() -> tuple[int, str]:
    api_id_raw = (os.getenv("TG_API_ID") or "").strip()
    api_hash = (os.getenv("TG_API_HASH") or "").strip()

    if not api_id_raw or not api_hash:
        print("\n=== Telegram API ma'lumotlari (https://my.telegram.org) ===")
        if not api_id_raw:
            api_id_raw = input("TG_API_ID ni kiriting: ").strip()
        if not api_hash:
            api_hash = input("TG_API_HASH ni kiriting: ").strip()

    try:
        api_id = int(api_id_raw)
    except ValueError as exc:
        raise RuntimeError("TG_API_ID faqat raqamlardan iborat bo'lishi kerak.") from exc

    if len(api_hash) < 10:
        raise RuntimeError("TG_API_HASH noto'g'ri ko'rinadi.")
    return api_id, api_hash


def _make_progress_printer(label: str, idx: int, total: int, total_bytes: int):
    last_print = [0.0]

    def _callback(current: int, _total: int) -> None:
        now = time.monotonic()
        denom = _total or total_bytes or 1
        if current < denom and (now - last_print[0]) < 1.0:
            return
        last_print[0] = now
        pct = min(100.0, current * 100.0 / denom)
        line = (
            f"\r[{idx}/{total}] {label}: {pct:5.1f}% "
            f"({_format_size(current)} / {_format_size(denom)})   "
        )
        print(line, end="", flush=True)

    return _callback


async def _wait_for_bot_env_line(
    client: TelegramClient,
    bot_entity,
    min_msg_id: int,
    timeout: float = 30.0,
) -> tuple[str | None, str | None]:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        await asyncio.sleep(1.5)
        messages = await client.get_messages(bot_entity, limit=5)
        for msg in messages:
            if msg.id <= min_msg_id or msg.out:
                continue
            text = msg.raw_text or msg.message or ""
            match = _ENV_LINE_RE.search(text)
            if match:
                return match.group(1), text
            if "saqlandi" in text.lower() or "xatolik" in text.lower():
                return None, text
    return None, None


async def _run_upload(args: argparse.Namespace) -> None:
    bot_username = _detect_bot_username(args.bot)
    api_id, api_hash = _read_api_credentials()

    if args.only:
        key = args.only.strip().lower()
        if key not in APK_BY_KEY:
            print(f"[!] Noma'lum kalit: {key}. Mavjud kalitlar: {', '.join(APK_BY_KEY)}")
            sys.exit(1)
        items = [APK_BY_KEY[key]]
    else:
        items = list(APK_CATALOG)

    registry = _load_registry()
    print(f"\n[*] Bot: @{bot_username}")
    print(f"[*] APK papka: {APK_DIR}")
    print(f"[*] Session fayl: {SESSION_PATH}.session\n")

    client = TelegramClient(str(SESSION_PATH), api_id, api_hash)
    await client.connect()
    try:
        if not await client.is_user_authorized():
            phone = input("Telegram telefon raqamingiz (+998...): ").strip()
            await client.send_code_request(phone)
            code = input("Telegram'dan kelgan tasdiqlash kodini kiriting: ").strip()
            try:
                await client.sign_in(phone=phone, code=code)
            except SessionPasswordNeededError:
                password = input("Ikki bosqichli parol (2FA password): ").strip()
                await client.sign_in(password=password)

        me = await client.get_me()
        me_username = (me.username or "").lstrip("@").lower()
        is_admin = (me.id == ADMIN_ID) or (bool(me_username) and me_username in ADMIN_USERNAMES)
        print(f"[+] Akkaunt: {me.first_name or ''} (@{me.username or 'username_yoq'}, ID={me.id})")
        if not is_admin:
            print(
                f"\n[!] DIQQAT: Bu akkaunt bot admini emas!\n"
                f"    Admin ID: {ADMIN_ID}, username: {', '.join(sorted(ADMIN_USERNAMES))}\n"
                "    Bot faqat admin yuborgan APK larni saqlaydi.\n"
            )
            confirm = input("Baribir davom etasizmi? (ha/yoq): ").strip().lower()
            if confirm not in ("ha", "y", "yes"):
                return

        bot_entity = await client.get_entity(bot_username)
        saved_env_lines: list[str] = []

        for idx, item in enumerate(items, start=1):
            key = item["key"]
            label = item["label"]
            file_path: Path = APK_DIR / item["file_name"]
            existing_file_id = (
                os.getenv(f"APK_FILE_ID_{key.upper()}")
                or (registry.get(key) or {}).get("file_id")
                or ""
            ).strip()

            if existing_file_id and not args.force:
                print(f"[{idx}/{len(items)}] ⏭ {label} ({key}) — allaqachon ulangan, o'tkazildi (--force bilan qayta yuklash mumkin)")
                continue

            if not file_path.is_file():
                print(f"[{idx}/{len(items)}] ⚠️ Fayl topilmadi: {file_path}")
                continue

            file_size = file_path.stat().st_size
            print(f"[{idx}/{len(items)}] 📤 Yuklanmoqda: {label} — {item['file_name']} ({_format_size(file_size)})")

            progress_cb = _make_progress_printer(label, idx, len(items), file_size)
            sent_msg = await client.send_file(
                bot_entity,
                file=str(file_path),
                caption=key,
                force_document=True,
                progress_callback=progress_cb,
            )
            print()  # progress qatoridan keyin yangi qator

            env_line, bot_reply = await _wait_for_bot_env_line(client, bot_entity, sent_msg.id)
            if env_line:
                print(f"    ✅ Bot saqladi: {env_line}\n")
                saved_env_lines.append(env_line)
            elif bot_reply:
                print(f"    ℹ️ Bot javobi: {bot_reply.splitlines()[0]}\n")
            else:
                print(
                    "    ⏳ Fayl yuborildi, lekin botdan 30 soniyada javob kelmadi.\n"
                    "       Bot ishlab turganini tekshiring (lokal yoki Render).\n"
                )

        if saved_env_lines:
            print("=" * 60)
            print("Render -> Environment Variables ga qo'shish uchun (ixtiyoriy):")
            print("=" * 60)
            for line in saved_env_lines:
                print(line)
            print("=" * 60)
        print("\n[+] Tugadi! Endi Telegram'da bot menyusidagi tugmalarni bosib tekshiring.")
    finally:
        await client.disconnect()


def main() -> None:
    parser = argparse.ArgumentParser(description="Papkadagi APK larni Telegram botga avtomatik yuklash")
    parser.add_argument("--only", help="Faqat bitta APK ni yuklash (masalan: dls27)")
    parser.add_argument("--force", action="store_true", help="Oldin ulangan APK larni ham qayta yuklash")
    parser.add_argument("--bot", help="Bot username (ko'rsatilmasa BOT_TOKEN dan avtomatik olinadi)")
    args = parser.parse_args()
    asyncio.run(_run_upload(args))


if __name__ == "__main__":
    main()
