import asyncio
import logging
import sys
import os
from aiohttp import web, ClientSession, TCPConnector
from aiogram import Bot, Dispatcher, __version__ as aiogram_version
from aiogram.enums import ParseMode
from aiogram.client.default import DefaultBotProperties
from aiogram.client.session.aiohttp import AiohttpSession, SERVER_SOFTWARE
from aiogram.client.telegram import TelegramAPIServer
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.exceptions import TelegramNetworkError, TelegramConflictError, TelegramAPIError

# PythonAnywhere muhiti uchun proksini avtomatik sozlash (bepul hisoblar uchun kerak)
if "PYTHONANYWHERE_DOMAIN" in os.environ or "PYTHONANYWHERE_SITE" in os.environ or "Antonette12" in os.path.expanduser("~"):
    if not os.getenv("http_proxy"):
        os.environ["http_proxy"] = "http://proxy.server:3128"
    if not os.getenv("https_proxy"):
        os.environ["https_proxy"] = "http://proxy.server:3128"

class CustomAiohttpSession(AiohttpSession):
    async def create_session(self) -> ClientSession:
        if self._should_reset_connector:
            await self.close()

        if self._session is None or self._session.closed:
            self._session = ClientSession(
                connector=self._connector_type(**self._connector_init),
                headers={
                    "User-Agent": f"{SERVER_SOFTWARE} aiogram/{aiogram_version}",
                },
                trust_env=True,
            )
            self._should_reset_connector = False

        return self._session

from config import BOT_TOKEN, PORT, TELEGRAM_API_URL
from handlers import start, dls_card, greeting_video, remove_bg, sim_codes, apk_menu
from services.db import init_db
from services.user_tracker import register_and_notify
from aiogram import BaseMiddleware
from aiogram.types import BotCommand
from typing import Callable, Dict, Any, Awaitable
from aiogram.types import TelegramObject

class UserTrackingMiddleware(BaseMiddleware):
    async def __call__(
        self,
        handler: Callable[[TelegramObject, Dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: Dict[str, Any]
    ) -> Any:
        user = data.get("event_from_user")
        bot = data.get("bot") or getattr(event, "bot", None)
        if user and not user.is_bot:
            await register_and_notify(bot, user)
        return await handler(event, data)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)]
)
logger = logging.getLogger(__name__)

# --- UptimeRobot va Render uchun Web Server (Health Check) ---
async def handle_ping(request):
    return web.json_response({
        "status": "ok",
        "service": "Telegram Multi-Functional Bot",
        "message": "Bot is alive and polling actively!"
    })

async def start_web_server():
    try:
        app = web.Application()
        app.router.add_get("/", handle_ping)
        app.router.add_get("/health", handle_ping)
        app.router.add_get("/ping", handle_ping)

        runner = web.AppRunner(app)
        await runner.setup()
        site = web.TCPSite(runner, "0.0.0.0", PORT)
        await site.start()
        logger.info(f"🌐 Veb server UptimeRobot uchun ishga tushdi: http://0.0.0.0:{PORT}")
        return runner
    except Exception as e:
        logger.warning(f"⚠️ Port {PORT} band yoki ochib bo'lmadi ({e}). Bot veb-serversiz (oddiy Telegram pollingda) ishlashda davom etadi.")
        return None

# --- Asosiy bot va polling ---
async def main():
    if not BOT_TOKEN or BOT_TOKEN.strip() == "":
        print("\n" + "="*60)
        print("DIQQAT: Bot Token kiritilmagan!")
        print("Iltimos, BOT_TOKEN environment variable ni o'rnating.")
        print("="*60 + "\n")
        return

    # Ma'lumotlar bazasini tekshirish/ishga tushirish
    try:
        init_db()
    except Exception as e:
        logger.warning(f"Baza tekshirildi: {e}")

    if TELEGRAM_API_URL:
        session = CustomAiohttpSession(api=TelegramAPIServer.from_base(TELEGRAM_API_URL))
        logger.info(f"🔗 Lokal Telegram Bot API server ishlatilmoqda: {TELEGRAM_API_URL}")
    else:
        session = CustomAiohttpSession()
    bot = Bot(token=BOT_TOKEN, session=session, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    dp = Dispatcher(storage=MemoryStorage())

    # Har qanday foydalanuvchini avtomatik ro'yxatga olish (1 akkaunt = 1)
    dp.message.outer_middleware(UserTrackingMiddleware())
    dp.callback_query.outer_middleware(UserTrackingMiddleware())

    # Handler routerlarini bir marta ro'yxatdan o'tkazish
    dp.include_router(start.router)
    dp.include_router(apk_menu.router)
    dp.include_router(sim_codes.router)
    dp.include_router(dls_card.router)
    dp.include_router(greeting_video.router)
    dp.include_router(remove_bg.router)

    # Veb serverni parallel ishga tushirish (Render / UptimeRobot uchun)
    web_runner = await start_web_server()

    retry_delay = 5
    try:
        while True:
            try:
                await bot.delete_webhook(drop_pending_updates=True)

                # Telegram menyusiga / buyruqlarini o'rnatish (Bosh menyu)
                await bot.set_my_commands([
                    BotCommand(command="start", description="🏠 Bosh Menyu"),
                    BotCommand(command="dls", description="⚽ DLS Karta Yasash"),
                    BotCommand(command="tabrik", description="🎬 Tabrik Video Yasash"),
                    BotCommand(command="bg", description="🖼️ Orqa Fon Olish"),
                    BotCommand(command="sim", description="📱 SIM karta kombinatsiyalar"),
                    *[
                        BotCommand(command=item["key"], description=item["label"])
                        for item in apk_menu.APK_CATALOG
                    ],
                    BotCommand(command="about", description="ℹ️ Bot haqida"),
                ])

                bot_info = await bot.get_me()
                logger.info(f"Bot muvaffaqiyatli ishga tushdi: @{bot_info.username}")
                print(f"\n[+] Bot ishlamoqda: @{bot_info.username}\n")

                # Telegram Polling rejimini ishga tushirish
                await dp.start_polling(bot)
                break
            except TelegramConflictError as conf_err:
                logger.warning(
                    f"⚠️ TelegramConflictError (boshqa nusxa ishlayotgan bo'lishi mumkin, "
                    f"masalan Render deploy almashuvi): {conf_err}. {retry_delay} soniyadan so'ng qayta uriniladi..."
                )
                await asyncio.sleep(retry_delay)
            except TelegramNetworkError as net_err:
                logger.warning(
                    f"⚠️ Telegram tarmoq xatoligi ({net_err}). "
                    f"{retry_delay} soniyadan so'ng qayta ulanadi..."
                )
                await asyncio.sleep(retry_delay)
            except TelegramAPIError as api_err:
                logger.error(
                    f"⚠️ Telegram API xatoligi ({api_err}). "
                    f"{retry_delay} soniyadan so'ng qayta uriniladi..."
                )
                await asyncio.sleep(retry_delay)
            except (KeyboardInterrupt, SystemExit):
                logger.info("Bot to'xtatildi!")
                break
            except Exception as exc:
                logger.exception(f"⚠️ Kutilmagan xatolik ({exc}). {retry_delay} soniyadan so'ng qayta uriniladi...")
                await asyncio.sleep(retry_delay)
    finally:
        if web_runner:
            try:
                await web_runner.cleanup()
            except Exception:
                pass
        await bot.session.close()

if __name__ == "__main__":
    try:
        asyncio.run(main())
    except (KeyboardInterrupt, SystemExit):
        logger.info("Bot to'xtatildi!")
