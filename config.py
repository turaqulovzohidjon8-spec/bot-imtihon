import os
from pathlib import Path

# Bot Token (environment variable: BOT_TOKEN yoki Bot_token orqali olinadi)
BOT_TOKEN = (
    os.getenv("BOT_TOKEN")
    or os.getenv("Bot_token")
    or os.getenv("bot_token")
    or "8861624599:AAFBY2zsyMN5-qS63Dx3U65Vc0F12SdNmiM"
)

# Veb server porti (standart 8000 yoki environment orqali)
PORT = int(os.getenv("PORT", "8000"))

# Papkalar
BASE_DIR = Path(__file__).resolve().parent
ASSETS_DIR = BASE_DIR / "assets"
FONTS_DIR = ASSETS_DIR / "fonts"
TEMPLATES_DIR = ASSETS_DIR / "templates"
OUTPUT_DIR = BASE_DIR / "output"

# Output papkasini tekshirish
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
