# معماری هدف GANGNET CORE

## مسیر درخواست
ربات نماینده / پنل نماینده
→ API مرکزی GANGNET
→ احراز هویت و استخراج tenant معتبر
→ کنترل مجوز و محدودیت منابع
→ سفارش و دفترکل کیف پول
→ صف عملیات provisioning
→ PasarGuard Adapter
→ PasarGuard مرکزی

## مرزهای امنیتی
- ربات نماینده هرگز به PasarGuard متصل نمی‌شود.
- کلیدها و رمزهای مدیریتی فقط در سرویس مرکزی نگهداری می‌شوند.
- tenant از هویت احراز‌شده استخراج می‌شود؛ مقدار tenant ارسالی کلاینت مرجع مجوز نیست.
- هر رکورد متعلق به tenant باید در سطح سرویس و دیتابیس محدود شود.
- عملیات مالی با دفترکل append-only، تراکنش دیتابیس و idempotency اجرا می‌شود.
- عملیات provisioning با شناسه درخواست یکتا و الگوی outbox قابل بازیابی می‌شود.

## اجزای پیشنهادی
- `backend/app/main.py`: راه‌اندازی FastAPI
- `backend/app/core/`: تنظیمات، امنیت و احراز هویت
- `backend/app/tenancy/`: tenant context و policy
- `backend/app/modules/wallet/`: کیف پول و ledger
- `backend/app/modules/orders/`: سفارش و محصولات
- `backend/app/integrations/pasarguard/`: Adapter پنل
- `bot/`: ربات‌های نماینده با دسترسی محدود به API مرکزی
- `frontend/`: پنل مدیریت مرکزی و پنل نماینده

این سند معماری هدف است؛ تا زمان پیاده‌سازی و تست، نباید آن را قابلیت موجود فرض کرد.
