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

# Admin Telegram ID (yangi qo'shilgan foydalanuvchi profillari yuboriladi)
ADMIN_ID = int(os.getenv("ADMIN_ID", "9241559777"))

# Supabase sozlamalari (Render'da doimiy baza uchun)
SUPABASE_URL = (
    os.getenv("SUPABASE_URL")
    or "https://usfebiutuiejeruyjqmg.supabase.co"
).strip().rstrip("/")
SUPABASE_KEY = (
    os.getenv("SUPABASE_KEY")
    or os.getenv("SUPABASE_SERVICE_ROLE_KEY")
    or os.getenv("SUPABASE_ANON_KEY")
    or "sb_publishable_idLXE4nQzm-Aa9g2L_0qWA_U_fqFpO2"
).strip()

# Papkalar
BASE_DIR = Path(__file__).resolve().parent
ASSETS_DIR = BASE_DIR / "assets"
FONTS_DIR = ASSETS_DIR / "fonts"
TEMPLATES_DIR = ASSETS_DIR / "templates"
OUTPUT_DIR = BASE_DIR / "output"

# Output papkasini tekshirish
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
