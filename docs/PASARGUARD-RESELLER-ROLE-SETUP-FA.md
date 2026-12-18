# راه‌اندازی حساب مستقل نمایندگی در PasarGuard 5.6

## مدل نهایی

یک نصب مرکزی PasarGuard داریم؛ اما هر نماینده یک Admin مستقل با Role محدودشده و Group اختصاصی خودش دارد. این مدل نیازمند نصب جداگانه پنل برای هر نماینده نیست.

## تنظیمات Role برای هر نماینده

در بخش Admin Roles پنل:

1. یک Role نمایندگی با دسترسی حداقلی بسازید.
2. برای مجوزهای مرتبط با User، Scope را روی **Own** بگذارید؛ از **All** استفاده نکنید.
3. دسترسی به Settings، Nodes، Cores، Roles و عملیات Owner را غیرفعال نگه دارید، مگر نیاز مشخصی وجود داشته باشد.
4. محدودیت تعداد User، حجم، Template و قابلیت‌های مجاز را تنظیم کنید.
5. Allowed Groups و Allowed Templates را فقط به منابع همان نماینده محدود کنید.
6. Admin نماینده را با همین Role بسازید و فقط Group اختصاصی او را به آن مجاز کنید.
7. با ورود آزمایشی همان Admin بررسی کنید که هیچ کاربر یا Group متعلق به نماینده دیگر قابل مشاهده یا تغییر نباشد.

## ساخت کاربران از ربات نمایندگی\n\nGANGNET از SDK نسخه `2.5.0` استفاده می‌کند که برای API پنل `5.6.0` منتشر شده است. عملیات ساخت کاربر با اعتبار همان Admin نماینده انجام می‌شود، نه با اعتبار Owner مرکزی. متد `create_user_in_all_groups` فقط زمانی قابل استفاده است که Role آن Admin به Groupهای همان نماینده محدود شده باشد. هزینه هر گیگابایت از قیمت ثبت‌شده همان Tenant محاسبه و در تراکنش کیف پول ثبت می‌شود.\n\n## اتصال حساب به GANGNET

پس از ساخت Admin و Role و Group در پنل مادر:

- یک Tenant در GANGNET ساخته شده باشد و وضعیت آن `provisioning` باشد.
- شناسه عددی Admin، شناسه Role، شناسه Group، نام کاربری و رمز همان Admin را به endpoint اتصال PasarGuard ارسال کنید:
  `PUT /api/v1/master/tenants/{tenant_id}/pasarguard-admin`
- رمز در Backend با Fernet رمزنگاری می‌شود و در پاسخ API برگردانده نمی‌شود.
- فقط پس از اتصال این سه شناسه، Tenant فعال می‌شود و ربات نمایندگی می‌تواند وارد API GANGNET شود.

## نکته امنیتی

Endpoint اتصال، اطلاعاتی را که اپراتور مادر وارد می‌کند ثبت می‌کند؛ خودش هنوز Admin و Role و Group را در PasarGuard ایجاد یا صحت Scope را از API پنل بررسی نمی‌کند. قبل از فعال‌سازی، Role را با حساب واقعی نماینده آزمایش کنید. اتوماسیون کامل ساخت Admin/Role/Group و آزمون خودکار Scope مرحله بعدی اتصال PasarGuard است.

## مستندات مرجع

- PasarGuard Admin Roles: https://docs.pasarguard.org/en/panel/admin_roles/
- PasarGuard Groups: https://docs.pasarguard.org/en/panel/groups/
- PasarGuard API SDK compatibility: SDK 2.5.0 targets Panel 5.6.0.
