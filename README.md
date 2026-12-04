# 🎬 Telegram Kino Bot

Kod va nom bo'yicha kinolarni qidirish va yuklab olish uchun Telegram bot. Foydalanuvchilar hisobi (Supabase + lokal SQLite) saqlanib qolgan.

## Imkoniyatlar

- **Kino olish** – foydalanuvchi kino kodini (`1`, `101`) yoki nomini yuborishi bilan kinoni oladi.
- **Kinolar ro'yxati** – barcha kinolarni sahifalab ko'rish va tugma orqali yuklab olish.
- **SIM karta kombinatsiyalar (`/sim`)** – Uzmobile, Beeline, Ucell, Mobiuz, Humans hamda umumiy GSM/USSD kodlari menyusi.
- **Admin panel (`/admin`)** – kino qo'shish (video/fayl, nom, tavsif, avtomatik yoki qo'lda kod), tahrirlash va o'chirish.
- **Foydalanuvchilar hisobi** – har bir foydalanuvchi `1, 2, 3...` tartib raqami bilan `users` jadvaliga saqlanadi va yangi foydalanuvchi qo'shilganda adminga xabar yuboriladi.

## Ishga tushirish

1. Supabase ishlatilsa, [supabase_setup.sql](file:///c:/Users/user/Desktop/bot%20imtihon/supabase_setup.sql) faylini Supabase SQL Editor da ishga tushiring (`movies` jadvali qo'shiladi, mavjud `users` jadvali saqlanib qoladi ).
2. Botni ishga tushiring:

```bash
python main.py
```
