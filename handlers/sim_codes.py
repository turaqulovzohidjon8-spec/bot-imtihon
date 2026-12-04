from aiogram import Router, F
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.types import (
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
)

router = Router()

SIM_MENU_BUTTON_TEXT = "📱 SIM karta kombinatsiyalar"

_SIM_CATEGORIES: dict[str, tuple[str, str]] = {
    "uzmobile": (
        "🔵 Uzmobile (Uztelecom)",
        (
            "🔵 <b>Uzmobile (Uztelecom) — USSD kombinatsiyalar</b>\n\n"
            "💰 <b>Balans va limitlar:</b>\n"
            "• <code>*100#</code> — Asosiy balansni tekshirish\n"
            "• <code>*100*2#</code> — Daqiqa, MB va SMS qoldig'i\n"
            "• <code>*100*3#</code> — Ovozli paketlar (daqiqa) qoldig'i\n\n"
            "👤 <b>Raqam va menyu:</b>\n"
            "• <code>*100*4#</code> — O'z raqamini aniqlash\n"
            "• <code>*100*5#</code> — Nomingizdagi barcha raqamlar ro'yxati\n"
            "• <code>*111#</code> — Asosiy USSD xizmatlar menyusi\n\n"
            "⚙️ <b>Foydali xizmatlar:</b>\n"
            "• <code>*555#</code> — «Restart» (tarif limitlarini yangilash)\n"
            "• <code>*111*2*7*1#</code> — 4G (LTE) ni yoqish\n"
            "• <code>*111*2*7*2#</code> — 4G (LTE) ni o'chirish\n"
            "• <code>*199#</code> — Barcha pullik kontent xizmatlarni o'chirish\n"
            "• <code>1099</code> — Qo'llab-quvvatlash markazi\n\n"
            "💡 <i>Kodni nusxalash uchun ustiga bosing.</i>"
        ),
    ),
    "beeline": (
        "🟡 Beeline",
        (
            "🟡 <b>Beeline — USSD kombinatsiyalar</b>\n\n"
            "💰 <b>Balans va limitlar:</b>\n"
            "• <code>*102#</code> — Balansni tekshirish\n"
            "• <code>*103#</code> — Internet-paket (MB) qoldig'i\n"
            "• <code>*108#</code> — Tarif rejasidagi limitlar qoldig'i\n\n"
            "👤 <b>Raqam va tarif:</b>\n"
            "• <code>*148#</code> — O'z telefon raqamini aniqlash\n"
            "• <code>*110*05#</code> — Joriy tarif rejasini bilish\n"
            "• <code>*111#</code> — Barcha xizmatlar USSD menyusi\n\n"
            "☎️ <b>Qo'llab-quvvatlash:</b>\n"
            "• <code>0611</code> — Mijozlarni qo'llab-quvvatlash xizmati\n\n"
            "💡 <i>Kodni nusxalash uchun ustiga bosing.</i>"
        ),
    ),
    "ucell": (
        "🟣 Ucell",
        (
            "🟣 <b>Ucell — USSD kombinatsiyalar</b>\n\n"
            "💰 <b>Balans va limitlar:</b>\n"
            "• <code>*100#</code> — Balansni tekshirish\n"
            "• <code>*107#</code> — Internet-paketlar (MB) qoldig'i\n"
            "• <code>*102#</code> / <code>*103#</code> — Trafik va daqiqalar qoldig'i\n\n"
            "👤 <b>Raqam va tarif:</b>\n"
            "• <code>*450#</code> — «Men kimman» (raqam va tarifni aniqlash)\n"
            "• <code>*111#</code> — Asosiy USSD menyu\n"
            "• <code>*120#</code> — Tarif rejasini tekshirish / o'zgartirish\n\n"
            "⚙️ <b>Xizmatlarni boshqarish:</b>\n"
            "• <code>*350#</code> — Barcha pullik xizmatlarni o'chirish (STOP)\n\n"
            "💡 <i>Kodni nusxalash uchun ustiga bosing.</i>"
        ),
    ),
    "mobiuz": (
        "🔴 Mobiuz",
        (
            "🔴 <b>Mobiuz (UMS) — USSD kombinatsiyalar</b>\n\n"
            "💰 <b>Balans va limitlar:</b>\n"
            "• <code>*100#</code> — Balans, tarif va asosiy limitlar\n"
            "• <code>*102#</code> — Internet-trafik (MB) qoldig'i\n"
            "• <code>*102*0#</code> — Bonus internet-paketlar qoldig'i\n"
            "• <code>*103#</code> — Daqiqalar qoldig'i\n"
            "• <code>*104#</code> — SMS qoldig'i\n\n"
            "👤 <b>Raqam va xizmatlar:</b>\n"
            "• <code>*150#</code> — O'z telefon raqamini aniqlash\n"
            "• <code>*140#</code> — Faol xizmatlarni tekshirish\n"
            "• <code>*111#</code> — Mobil yordamchi (asosiy menyu)\n"
            "• <code>*111*0101#</code> — Anti-AON (raqamni yashirish) yoqish\n"
            "• <code>*111*0100#</code> — Anti-AON xizmatini o'chirish\n\n"
            "💡 <i>Kodni nusxalash uchun ustiga bosing.</i>"
        ),
    ),
    "humans": (
        "🟠 Humans",
        (
            "🟠 <b>Humans — USSD kombinatsiyalar</b>\n\n"
            "💰 <b>Balans va raqam:</b>\n"
            "• <code>*880#</code> — Raqam, balans, daqiqa va GB qoldig'i\n"
            "• <code>*110#</code> — Daqiqa va internet (GB) qoldig'i\n\n"
            "⚙️ <b>Paket va xizmatlar:</b>\n"
            "• <code>*111#</code> — 30 kunlik tarif paketini ulash / o'zgartirish\n"
            "• <code>*100#</code> — Qo'shimcha daqiqa va GB qo'shish\n"
            "• <code>*107#</code> — Hisobga 100 MB (0.1 GB) qo'shish\n"
            "• <code>*114#</code> — Messenger va ijtimoiy tarmoqlar opsiyasi\n"
            "• <code>1234</code> — Qo'llab-quvvatlash markazi (bepul)\n\n"
            "💡 <i>Kodni nusxalash uchun ustiga bosing.</i>"
        ),
    ),
    "gsm": (
        "⚙️ Umumiy GSM kodlari",
        (
            "⚙️ <b>Umumiy GSM va SIM karta kombinatsiyalari</b>\n"
            "<i>(Barcha operatorlarda ishlaydigan standart kodlar)</i>\n\n"
            "📱 <b>IMEI va qurilma:</b>\n"
            "• <code>*#06#</code> — Telefon IMEI kodini ko'rish\n"
            "• <code>*1170#</code> — UZIMEI ro'yxat holatini tekshirish\n\n"
            "🕶 <b>Raqamni yashirish:</b>\n"
            "• <code>#31#Raqam</code> — Bir martalik yashirin qo'ng'iroq\n\n"
            "↪️ <b>Pereadresatsiya (qo'ng'iroqni yo'naltirish):</b>\n"
            "• <code>**21*Raqam#</code> — Barcha qo'ng'iroqlarni yo'naltirish\n"
            "• <code>*#21#</code> — Yo'naltirish holatini tekshirish\n"
            "• <code>##21#</code> — Barcha yo'naltirishni o'chirish\n"
            "• <code>**67*Raqam#</code> / <code>##67#</code> — Band bo'lganda (yoqish / o'chirish)\n"
            "• <code>**61*Raqam**20#</code> / <code>##61#</code> — Javob bermaganda\n"
            "• <code>**62*Raqam#</code> / <code>##62#</code> — Tarmoqdan tashqarida\n"
            "• <code>##002#</code> — Barcha pereadresatsiyalarni o'chirish\n\n"
            "⏳ <b>Chaqiruvni kutish:</b>\n"
            "• <code>*43#</code> — Yoqish  |  <code>#43#</code> — O'chirish  |  <code>*#43#</code> — Tekshirish\n\n"
            "💡 <i>Kodni nusxalash uchun ustiga bosing.</i>"
        ),
    ),
}

_SIM_MENU_TEXT = (
    "📱 <b>SIM karta kombinatsiyalar (USSD kodlar)</b>\n\n"
    "Kerakli mobil operatorni yoki umumiy GSM kodlar bo'limini tanlang:"
)


def get_sim_menu_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="🔵 Uzmobile", callback_data="sim_cat:uzmobile"),
                InlineKeyboardButton(text="🟡 Beeline", callback_data="sim_cat:beeline"),
            ],
            [
                InlineKeyboardButton(text="🟣 Ucell", callback_data="sim_cat:ucell"),
                InlineKeyboardButton(text="🔴 Mobiuz", callback_data="sim_cat:mobiuz"),
            ],
            [
                InlineKeyboardButton(text="🟠 Humans", callback_data="sim_cat:humans"),
                InlineKeyboardButton(text="⚙️ Umumiy GSM", callback_data="sim_cat:gsm"),
            ],
            [InlineKeyboardButton(text="🔙 Asosiy Menyu", callback_data="open_main_menu")],
        ]
    )


def get_sim_detail_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="⬅️ Operatorlar ro'yxati", callback_data="sim_menu")],
            [InlineKeyboardButton(text="🔙 Asosiy Menyu", callback_data="open_main_menu")],
        ]
    )


@router.message(Command("sim"))
@router.message(F.text == SIM_MENU_BUTTON_TEXT)
async def sim_menu_message(message: Message, state: FSMContext):
    await state.clear()
    await message.answer(
        _SIM_MENU_TEXT,
        reply_markup=get_sim_menu_keyboard(),
        parse_mode="HTML",
    )


@router.callback_query(F.data == "sim_menu")
async def sim_menu_callback(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    try:
        await callback.message.edit_text(
            _SIM_MENU_TEXT,
            reply_markup=get_sim_menu_keyboard(),
            parse_mode="HTML",
        )
    except Exception:
        await callback.message.answer(
            _SIM_MENU_TEXT,
            reply_markup=get_sim_menu_keyboard(),
            parse_mode="HTML",
        )
    await callback.answer()


@router.callback_query(F.data.startswith("sim_cat:"))
async def sim_category_callback(callback: CallbackQuery):
    category = callback.data.split(":", 1)[1]
    entry = _SIM_CATEGORIES.get(category)
    if entry is None:
        await callback.answer("❌ Bo'lim topilmadi.", show_alert=True)
        return

    _, text = entry
    try:
        await callback.message.edit_text(
            text,
            reply_markup=get_sim_detail_keyboard(),
            parse_mode="HTML",
        )
    except Exception:
        await callback.message.answer(
            text,
            reply_markup=get_sim_detail_keyboard(),
            parse_mode="HTML",
        )
    await callback.answer()
