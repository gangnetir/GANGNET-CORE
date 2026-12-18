#!/usr/bin/env bash
set -Eeuo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BACKEND_DIR="$ROOT_DIR/backend"
cd "$BACKEND_DIR"

fail() { printf '\n[خطا] %s\n' "$1" >&2; exit 1; }
ENV_BACKUP=""
restore_env_on_failure() {
  status=$?
  if [[ $status -ne 0 && -n "$ENV_BACKUP" && -f "$ENV_BACKUP" ]]; then
    cp -p "$ENV_BACKUP" "$ENV_FILE"
    printf '\nتنظیمات قبلی به‌دلیل شکست نصب بازیابی شد.\n' >&2
  fi
  exit "$status"
}
trap restore_env_on_failure EXIT
normalize_pg_url() {
  PG_URL_INPUT="$1" python3 - <<'PY'
import os, sys
from urllib.parse import urlsplit, urlunsplit
value = os.environ["PG_URL_INPUT"].strip().rstrip("/")
try:
    parsed = urlsplit(value)
    if not parsed.hostname or parsed.username or parsed.password or parsed.query or parsed.fragment:
        raise ValueError
    if parsed.scheme != "https":
        raise ValueError
    if parsed.path not in {"", "/"}:
        raise ValueError
    print(urlunsplit((parsed.scheme, parsed.netloc, "", "", "")))
except Exception:
    print("آدرس باید ریشه پنل با HTTPS باشد؛ HTTP و مسیرهایی مثل /dashboard/#/ مجاز نیستند.", file=sys.stderr)
    sys.exit(2)
PY
}
command -v docker >/dev/null 2>&1 || fail "Docker نصب نیست. ابتدا Docker Engine و افزونه Docker Compose را نصب کنید."
docker compose version >/dev/null 2>&1 || fail "Docker Compose در دسترس نیست."
command -v openssl >/dev/null 2>&1 || fail "openssl نصب نیست."
command -v python3 >/dev/null 2>&1 || fail "python3 نصب نیست."

printf '\n========================================\n'
printf '       GANGNET CORE — نصب‌کننده رسمی\n'
printf '========================================\n'
printf 'کلید API فقط به‌صورت مخفی دریافت می‌شود و در خروجی ترمینال چاپ نخواهد شد.\n'

ENV_FILE="$BACKEND_DIR/.env"
FRESH_INSTALL=0
if [[ -f "$ENV_FILE" ]]; then
  printf '\nفایل تنظیمات موجود است. اطلاعات دیتابیس و سایر تنظیمات حفظ می‌شوند.\n'
  read -r -p 'اتصال PasarGuard را به‌روزرسانی می‌کنید؟ [y/N]: ' UPDATE_PG
  if [[ "$UPDATE_PG" =~ ^[Yy]$ ]]; then
    read -r -p 'آدرس پایه پنل (مثال https://sub.gangnet.ir): ' PG_BASE_URL
    read -r -s -p 'PasarGuard API Key: ' PG_API_KEY; printf '\n'
    [[ -n "$PG_BASE_URL" && -n "$PG_API_KEY" ]] || fail "آدرس و API Key الزامی هستند."
    PG_BASE_URL="$(normalize_pg_url "$PG_BASE_URL")" || fail "آدرس پایه PasarGuard معتبر نیست."
    ENV_BACKUP="$ENV_FILE.backup.$(date +%Y%m%d%H%M%S)"
    cp -p "$ENV_FILE" "$ENV_BACKUP"
    PG_BASE_URL="$PG_BASE_URL" PG_API_KEY="$PG_API_KEY" ENV_FILE="$ENV_FILE" python3 - <<'PY'
import json, os
from pathlib import Path
p = Path(os.environ["ENV_FILE"])
updates = {"PASARGUARD_BASE_URL": os.environ["PG_BASE_URL"].rstrip("/"), "PASARGUARD_API_KEY": os.environ["PG_API_KEY"]}
lines = p.read_text().splitlines() if p.exists() else []
seen = set()
out = []
for line in lines:
    key = line.split("=", 1)[0].strip() if "=" in line and not line.lstrip().startswith("#") else None
    if key in updates:
        out.append(f"{key}={json.dumps(updates[key])}")
        seen.add(key)
    else:
        out.append(line)
for key, value in updates.items():
    if key not in seen:
        out.append(f"{key}={json.dumps(value)}")
p.write_text("\n".join(out).rstrip() + "\n")
p.chmod(0o600)
PY
    unset PG_API_KEY
  else
    printf 'اتصال فعلی PasarGuard حفظ می‌شود.\n'
  fi
else
  FRESH_INSTALL=1
  printf '\n--- تنظیم اتصال مرکزی PasarGuard ---\n'
  read -r -p 'آدرس پایه پنل [https://sub.gangnet.ir]: ' PG_BASE_URL
  PG_BASE_URL="${PG_BASE_URL:-https://sub.gangnet.ir}"
  PG_BASE_URL="$(normalize_pg_url "$PG_BASE_URL")" || fail "آدرس پایه PasarGuard معتبر نیست."
  read -r -s -p 'PasarGuard API Key: ' PG_API_KEY; printf '\n'
  [[ -n "$PG_API_KEY" ]] || fail "API Key نمی‌تواند خالی باشد."

  printf '\n--- ساخت حساب مدیر اصلی ---\n'
  read -r -p 'نام کاربری مدیر [admin]: ' MASTER_USERNAME
  MASTER_USERNAME="${MASTER_USERNAME:-admin}"
  read -r -s -p 'رمز عبور مدیر اصلی (حداقل 12 نویسه): ' MASTER_PASSWORD; printf '\n'
  [[ ${#MASTER_PASSWORD} -ge 12 ]] || fail "رمز مدیر باید حداقل 12 نویسه داشته باشد."
  read -r -s -p 'تکرار رمز عبور: ' MASTER_PASSWORD_CONFIRM; printf '\n'
  [[ "$MASTER_PASSWORD" == "$MASTER_PASSWORD_CONFIRM" ]] || fail "رمزهای عبور یکسان نیستند."
  read -r -s -p 'توکن ربات مادر تلگرام: ' MASTER_BOT_TOKEN; printf '\n'
  [[ "$MASTER_BOT_TOKEN" =~ ^[0-9]{5,15}:[A-Za-z0-9_-]{20,}$ ]] || fail "فرمت توکن ربات مادر معتبر نیست."
  read -r -p 'شناسه عددی تلگرام مدیران مجاز (با کاما جدا کنید): ' MASTER_TELEGRAM_ADMIN_IDS
  MASTER_TELEGRAM_ADMIN_IDS="$MASTER_TELEGRAM_ADMIN_IDS" python3 - <<'PY'
import os, re, sys
ids = [x.strip() for x in os.environ["MASTER_TELEGRAM_ADMIN_IDS"].split(",") if x.strip()]
if not ids or any(not re.fullmatch(r"\d{5,15}", x) for x in ids):
    print("حداقل یک Telegram User ID عددی معتبر لازم است.", file=sys.stderr)
    sys.exit(1)
PY

  SECRET_KEY="$(openssl rand -hex 32)"
  POSTGRES_PASSWORD="$(openssl rand -hex 32)"
  FERNET_KEY="$(openssl rand -base64 32 | tr '+/' '-_')"
  PG_BASE_URL="$PG_BASE_URL" PG_API_KEY="$PG_API_KEY" MASTER_USERNAME="$MASTER_USERNAME" MASTER_BOT_TOKEN="$MASTER_BOT_TOKEN" MASTER_TELEGRAM_ADMIN_IDS="$MASTER_TELEGRAM_ADMIN_IDS" SECRET_KEY="$SECRET_KEY" POSTGRES_PASSWORD="$POSTGRES_PASSWORD" FERNET_KEY="$FERNET_KEY" ENV_FILE="$ENV_FILE" python3 - <<'PY'
import json, os
from pathlib import Path
values = {
 "APP_NAME":"GANGNET CORE", "ENVIRONMENT":"production", "API_PREFIX":"/api/v1",
 "SECRET_KEY":os.environ["SECRET_KEY"], "POSTGRES_PASSWORD":os.environ["POSTGRES_PASSWORD"],
 "MASTER_USERNAME":os.environ["MASTER_USERNAME"], "MASTER_PASSWORD_HASH":"",
 "MASTER_BOT_TOKEN":os.environ["MASTER_BOT_TOKEN"], "MASTER_TELEGRAM_ADMIN_IDS":os.environ["MASTER_TELEGRAM_ADMIN_IDS"], "FERNET_KEY":os.environ["FERNET_KEY"],
 "PASARGUARD_BASE_URL":os.environ["PG_BASE_URL"].rstrip("/"),
 "PASARGUARD_API_KEY":os.environ["PG_API_KEY"], "PASARGUARD_TIMEOUT_SECONDS":"15"
}
p = Path(os.environ["ENV_FILE"])
p.write_text("\n".join(f"{k}={json.dumps(v)}" for k,v in values.items()) + "\n")
p.chmod(0o600)
PY
  unset PG_API_KEY MASTER_BOT_TOKEN MASTER_PASSWORD_CONFIRM
fi

if ! grep -Eq '^MASTER_BOT_TOKEN="?([0-9]{5,15}):[A-Za-z0-9_-]{20,}"?$' "$ENV_FILE"; then
  read -r -s -p 'توکن ربات مادر تلگرام: ' MASTER_BOT_TOKEN; printf '\n'
  [[ "$MASTER_BOT_TOKEN" =~ ^[0-9]{5,15}:[A-Za-z0-9_-]{20,}$ ]] || fail "فرمت توکن ربات مادر معتبر نیست."
  MASTER_BOT_TOKEN="$MASTER_BOT_TOKEN" ENV_FILE="$ENV_FILE" python3 - <<'PY'
import json, os
from pathlib import Path
p = Path(os.environ["ENV_FILE"])
lines = p.read_text().splitlines()
key = "MASTER_BOT_TOKEN"
value = key + "=" + json.dumps(os.environ["MASTER_BOT_TOKEN"])
for index, line in enumerate(lines):
    if line.startswith(key + "="):
        lines[index] = value
        break
else:
    lines.append(value)
p.write_text("\n".join(lines) + "\n")
p.chmod(0o600)
PY
fi

if ! grep -Eq '^MASTER_TELEGRAM_ADMIN_IDS="?([0-9]{5,15})(,[[:space:]]*[0-9]{5,15})*"?$' "$ENV_FILE"; then
  printf '\n--- محدودسازی دسترسی ربات مادر ---\n'
  read -r -p 'شناسه عددی تلگرام مدیران مجاز (با کاما جدا کنید): ' MASTER_TELEGRAM_ADMIN_IDS
  MASTER_TELEGRAM_ADMIN_IDS="$MASTER_TELEGRAM_ADMIN_IDS" python3 - <<'PY'
import os, re, sys
ids = [x.strip() for x in os.environ["MASTER_TELEGRAM_ADMIN_IDS"].split(",") if x.strip()]
if not ids or any(not re.fullmatch(r"\d{5,15}", x) for x in ids):
    print("حداقل یک Telegram User ID عددی معتبر لازم است.", file=sys.stderr)
    sys.exit(1)
PY
  MASTER_TELEGRAM_ADMIN_IDS="$MASTER_TELEGRAM_ADMIN_IDS" ENV_FILE="$ENV_FILE" python3 - <<'PY'
import json, os
from pathlib import Path
p = Path(os.environ["ENV_FILE"])
lines = p.read_text().splitlines()
key = "MASTER_TELEGRAM_ADMIN_IDS"
value = key + "=" + json.dumps(os.environ["MASTER_TELEGRAM_ADMIN_IDS"])
for index, line in enumerate(lines):
    if line.startswith(key + "="):
        lines[index] = value
        break
else:
    lines.append(value)
p.write_text("\n".join(lines) + "\n")
p.chmod(0o600)
PY
fi
docker compose build api

if [[ "$FRESH_INSTALL" == "1" ]]; then
  printf '\n[2/4] تولید هش امن رمز مدیر...\n'
  MASTER_HASH="$(printf '%s' "$MASTER_PASSWORD" | docker compose run --rm -T --no-deps api python -c 'import sys; from pwdlib import PasswordHash; print(PasswordHash.recommended().hash(sys.stdin.read()))')"
  unset MASTER_PASSWORD
  MASTER_HASH="$MASTER_HASH" ENV_FILE="$ENV_FILE" python3 - <<'PY'
import json, os
from pathlib import Path
p = Path(os.environ["ENV_FILE"])
lines = p.read_text().splitlines()
key = "MASTER_PASSWORD_HASH"
value = json.dumps(os.environ["MASTER_HASH"])
for i, line in enumerate(lines):
    if line.startswith(key + "="):
        lines[i] = key + "=" + value
        break
else:
    lines.append(key + "=" + value)
p.write_text("\n".join(lines) + "\n")
p.chmod(0o600)
PY
else
  printf '\n[2/4] تنظیمات قبلی مدیر و دیتابیس حفظ شد.\n'
fi

printf '\n[3/4] آزمایش اتصال API به PasarGuard (بدون نمایش کلید)...\n'
docker compose run --rm --no-deps api python -m app.tools.verify_pasarguard

printf '\n[4/4] راه‌اندازی سرویس‌ها...\n'
docker compose up -d --build

if [[ -n "$ENV_BACKUP" ]]; then
  rm -f "$ENV_BACKUP"
  ENV_BACKUP=""
fi

printf '\n[موفق] GANGNET CORE اجرا شد.\n'
printf 'وضعیت سرویس‌ها:\n'
docker compose ps
printf '\nداشبورد روی http://127.0.0.1:8080 در دسترس است؛ برای دسترسی عمومی، Reverse Proxy و TLS را تنظیم کنید.\n'
printf 'فایل backend/.env محرمانه است؛ آن را ارسال نکنید و در Git قرار ندهید.\n'
 "$ENV_FILE"; then
  printf '\n--- محدودسازی دسترسی ربات مادر ---\n'
  read -r -p 'شناسه عددی تلگرام مدیران مجاز (با کاما جدا کنید): ' MASTER_TELEGRAM_ADMIN_IDS
  MASTER_TELEGRAM_ADMIN_IDS="$MASTER_TELEGRAM_ADMIN_IDS" python3 - <<'PY'
import os, re, sys
ids = [x.strip() for x in os.environ["MASTER_TELEGRAM_ADMIN_IDS"].split(",") if x.strip()]
if not ids or any(not re.fullmatch(r"\\d{5,15}", x) for x in ids):
    print("حداقل یک Telegram User ID عددی معتبر لازم است.", file=sys.stderr)
    sys.exit(1)
PY
  MASTER_TELEGRAM_ADMIN_IDS="$MASTER_TELEGRAM_ADMIN_IDS" ENV_FILE="$ENV_FILE" python3 - <<'PY'
import json, os
from pathlib import Path
p = Path(os.environ["ENV_FILE"])
lines = p.read_text().splitlines()
lines.append("MASTER_TELEGRAM_ADMIN_IDS=" + json.dumps(os.environ["MASTER_TELEGRAM_ADMIN_IDS"]))
p.write_text("\\n".join(lines) + "\\n")
p.chmod(0o600)
PY
fi

printf '\n[1/4] ساخت ایمیج بک‌اند...\n'
docker compose build api

if [[ "$FRESH_INSTALL" == "1" ]]; then
  printf '\n[2/4] تولید هش امن رمز مدیر...\n'
  MASTER_HASH="$(printf '%s' "$MASTER_PASSWORD" | docker compose run --rm -T --no-deps api python -c 'import sys; from pwdlib import PasswordHash; print(PasswordHash.recommended().hash(sys.stdin.read()))')"
  unset MASTER_PASSWORD
  MASTER_HASH="$MASTER_HASH" ENV_FILE="$ENV_FILE" python3 - <<'PY'
import json, os
from pathlib import Path
p = Path(os.environ["ENV_FILE"])
lines = p.read_text().splitlines()
key = "MASTER_PASSWORD_HASH"
value = json.dumps(os.environ["MASTER_HASH"])
for i, line in enumerate(lines):
    if line.startswith(key + "="):
        lines[i] = key + "=" + value
        break
else:
    lines.append(key + "=" + value)
p.write_text("\n".join(lines) + "\n")
p.chmod(0o600)
PY
else
  printf '\n[2/4] تنظیمات قبلی مدیر و دیتابیس حفظ شد.\n'
fi

printf '\n[3/4] آزمایش اتصال API به PasarGuard (بدون نمایش کلید)...\n'
docker compose run --rm --no-deps api python -m app.tools.verify_pasarguard

printf '\n[4/4] راه‌اندازی سرویس‌ها...\n'
docker compose up -d --build

if [[ -n "$ENV_BACKUP" ]]; then
  rm -f "$ENV_BACKUP"
  ENV_BACKUP=""
fi

printf '\n[موفق] GANGNET CORE اجرا شد.\n'
printf 'وضعیت سرویس‌ها:\n'
docker compose ps
printf '\nداشبورد روی http://127.0.0.1:8080 در دسترس است؛ برای دسترسی عمومی، Reverse Proxy و TLS را تنظیم کنید.\n'
printf 'فایل backend/.env محرمانه است؛ آن را ارسال نکنید و در Git قرار ندهید.\n'
 "$ENV_FILE"; then
  read -r -s -p 'توکن ربات مادر تلگرام: ' MASTER_BOT_TOKEN; printf '\n'
  [[ "$MASTER_BOT_TOKEN" =~ ^[0-9]{5,15}:[A-Za-z0-9_-]{20,}$ ]] || fail "فرمت توکن ربات مادر معتبر نیست."
  MASTER_BOT_TOKEN="$MASTER_BOT_TOKEN" ENV_FILE="$ENV_FILE" python3 - <<'PY'
import json, os
from pathlib import Path
p = Path(os.environ["ENV_FILE"])
lines = p.read_text().splitlines()
key = "MASTER_BOT_TOKEN"
value = key + "=" + json.dumps(os.environ["MASTER_BOT_TOKEN"])
for index, line in enumerate(lines):
    if line.startswith(key + "="):
        lines[index] = value
        break
else:
    lines.append(value)
p.write_text("\n".join(lines) + "\n")
p.chmod(0o600)
PY
fi

if ! grep -Eq '^MASTER_TELEGRAM_ADMIN_IDS="?([0-9]{5,15})(,[[:space:]]*[0-9]{5,15})*"?$' "$ENV_FILE"; then
  printf '\n--- محدودسازی دسترسی ربات مادر ---\n'
  read -r -p 'شناسه عددی تلگرام مدیران مجاز (با کاما جدا کنید): ' MASTER_TELEGRAM_ADMIN_IDS
  MASTER_TELEGRAM_ADMIN_IDS="$MASTER_TELEGRAM_ADMIN_IDS" python3 - <<'PY'
import os, re, sys
ids = [x.strip() for x in os.environ["MASTER_TELEGRAM_ADMIN_IDS"].split(",") if x.strip()]
if not ids or any(not re.fullmatch(r"\d{5,15}", x) for x in ids):
    print("حداقل یک Telegram User ID عددی معتبر لازم است.", file=sys.stderr)
    sys.exit(1)
PY
  MASTER_TELEGRAM_ADMIN_IDS="$MASTER_TELEGRAM_ADMIN_IDS" ENV_FILE="$ENV_FILE" python3 - <<'PY'
import json, os
from pathlib import Path
p = Path(os.environ["ENV_FILE"])
lines = p.read_text().splitlines()
key = "MASTER_TELEGRAM_ADMIN_IDS"
value = key + "=" + json.dumps(os.environ["MASTER_TELEGRAM_ADMIN_IDS"])
for index, line in enumerate(lines):
    if line.startswith(key + "="):
        lines[index] = value
        break
else:
    lines.append(value)
p.write_text("\n".join(lines) + "\n")
p.chmod(0o600)
PY
fi
docker compose build api

if [[ "$FRESH_INSTALL" == "1" ]]; then
  printf '\n[2/4] تولید هش امن رمز مدیر...\n'
  MASTER_HASH="$(printf '%s' "$MASTER_PASSWORD" | docker compose run --rm -T --no-deps api python -c 'import sys; from pwdlib import PasswordHash; print(PasswordHash.recommended().hash(sys.stdin.read()))')"
  unset MASTER_PASSWORD
  MASTER_HASH="$MASTER_HASH" ENV_FILE="$ENV_FILE" python3 - <<'PY'
import json, os
from pathlib import Path
p = Path(os.environ["ENV_FILE"])
lines = p.read_text().splitlines()
key = "MASTER_PASSWORD_HASH"
value = json.dumps(os.environ["MASTER_HASH"])
for i, line in enumerate(lines):
    if line.startswith(key + "="):
        lines[i] = key + "=" + value
        break
else:
    lines.append(key + "=" + value)
p.write_text("\n".join(lines) + "\n")
p.chmod(0o600)
PY
else
  printf '\n[2/4] تنظیمات قبلی مدیر و دیتابیس حفظ شد.\n'
fi

printf '\n[3/4] آزمایش اتصال API به PasarGuard (بدون نمایش کلید)...\n'
docker compose run --rm --no-deps api python -m app.tools.verify_pasarguard

printf '\n[4/4] راه‌اندازی سرویس‌ها...\n'
docker compose up -d --build

if [[ -n "$ENV_BACKUP" ]]; then
  rm -f "$ENV_BACKUP"
  ENV_BACKUP=""
fi

printf '\n[موفق] GANGNET CORE اجرا شد.\n'
printf 'وضعیت سرویس‌ها:\n'
docker compose ps
printf '\nداشبورد روی http://127.0.0.1:8080 در دسترس است؛ برای دسترسی عمومی، Reverse Proxy و TLS را تنظیم کنید.\n'
printf 'فایل backend/.env محرمانه است؛ آن را ارسال نکنید و در Git قرار ندهید.\n'
 "$ENV_FILE"; then
  printf '\n--- محدودسازی دسترسی ربات مادر ---\n'
  read -r -p 'شناسه عددی تلگرام مدیران مجاز (با کاما جدا کنید): ' MASTER_TELEGRAM_ADMIN_IDS
  MASTER_TELEGRAM_ADMIN_IDS="$MASTER_TELEGRAM_ADMIN_IDS" python3 - <<'PY'
import os, re, sys
ids = [x.strip() for x in os.environ["MASTER_TELEGRAM_ADMIN_IDS"].split(",") if x.strip()]
if not ids or any(not re.fullmatch(r"\\d{5,15}", x) for x in ids):
    print("حداقل یک Telegram User ID عددی معتبر لازم است.", file=sys.stderr)
    sys.exit(1)
PY
  MASTER_TELEGRAM_ADMIN_IDS="$MASTER_TELEGRAM_ADMIN_IDS" ENV_FILE="$ENV_FILE" python3 - <<'PY'
import json, os
from pathlib import Path
p = Path(os.environ["ENV_FILE"])
lines = p.read_text().splitlines()
lines.append("MASTER_TELEGRAM_ADMIN_IDS=" + json.dumps(os.environ["MASTER_TELEGRAM_ADMIN_IDS"]))
p.write_text("\\n".join(lines) + "\\n")
p.chmod(0o600)
PY
fi

printf '\n[1/4] ساخت ایمیج بک‌اند...\n'
docker compose build api

if [[ "$FRESH_INSTALL" == "1" ]]; then
  printf '\n[2/4] تولید هش امن رمز مدیر...\n'
  MASTER_HASH="$(printf '%s' "$MASTER_PASSWORD" | docker compose run --rm -T --no-deps api python -c 'import sys; from pwdlib import PasswordHash; print(PasswordHash.recommended().hash(sys.stdin.read()))')"
  unset MASTER_PASSWORD
  MASTER_HASH="$MASTER_HASH" ENV_FILE="$ENV_FILE" python3 - <<'PY'
import json, os
from pathlib import Path
p = Path(os.environ["ENV_FILE"])
lines = p.read_text().splitlines()
key = "MASTER_PASSWORD_HASH"
value = json.dumps(os.environ["MASTER_HASH"])
for i, line in enumerate(lines):
    if line.startswith(key + "="):
        lines[i] = key + "=" + value
        break
else:
    lines.append(key + "=" + value)
p.write_text("\n".join(lines) + "\n")
p.chmod(0o600)
PY
else
  printf '\n[2/4] تنظیمات قبلی مدیر و دیتابیس حفظ شد.\n'
fi

printf '\n[3/4] آزمایش اتصال API به PasarGuard (بدون نمایش کلید)...\n'
docker compose run --rm --no-deps api python -m app.tools.verify_pasarguard

printf '\n[4/4] راه‌اندازی سرویس‌ها...\n'
docker compose up -d --build

if [[ -n "$ENV_BACKUP" ]]; then
  rm -f "$ENV_BACKUP"
  ENV_BACKUP=""
fi

printf '\n[موفق] GANGNET CORE اجرا شد.\n'
printf 'وضعیت سرویس‌ها:\n'
docker compose ps
printf '\nداشبورد روی http://127.0.0.1:8080 در دسترس است؛ برای دسترسی عمومی، Reverse Proxy و TLS را تنظیم کنید.\n'
printf 'فایل backend/.env محرمانه است؛ آن را ارسال نکنید و در Git قرار ندهید.\n'
