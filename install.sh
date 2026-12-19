#!/usr/bin/env bash
set -Eeuo pipefail
umask 077

ROOT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
BACKEND_DIR="$ROOT_DIR/backend"
ENV_FILE="$BACKEND_DIR/.env"
ENV_BACKUP=""
FRESH_INSTALL=0

fail() { printf '\n[خطا] %s\n' "$1" >&2; exit 1; }
log() { printf '\n[GANGNET] %s\n' "$1"; }
cleanup() {
  local status=$?
  trap - EXIT
  if [[ $status -ne 0 && -n "$ENV_BACKUP" && -f "$ENV_BACKUP" ]]; then
    cp -p -- "$ENV_BACKUP" "$ENV_FILE"
    printf '\nتنظیمات قبلی بازیابی شد.\n' >&2
  fi
  if [[ $status -eq 0 && -n "$ENV_BACKUP" ]]; then rm -f -- "$ENV_BACKUP"; fi
  exit "$status"
}
trap cleanup EXIT

[[ "$EUID" -eq 0 ]] || fail "نصب باید با دسترسی root اجرا شود: sudo bash install.sh"
[[ -f "$BACKEND_DIR/docker-compose.yml" && -f "$BACKEND_DIR/Dockerfile" ]] || fail "ساختار Backend پیدا نشد."
[[ -r /etc/os-release ]] || fail "تشخیص سیستم‌عامل ممکن نیست."
. /etc/os-release
[[ "${ID:-}" == "ubuntu" ]] || fail "این نصب‌کننده فعلاً فقط Ubuntu را پشتیبانی می‌کند."
case "${VERSION_ID:-}" in 22.04|24.04|26.04) ;; *) fail "نسخه‌های پشتیبانی‌شده Ubuntu: 22.04، 24.04 و 26.04 هستند." ;; esac

install_prerequisites() {
  command -v apt-get >/dev/null 2>&1 || fail "apt-get در دسترس نیست."
  local need_docker=0 need_compose=0
  command -v docker >/dev/null 2>&1 || need_docker=1
  docker compose version >/dev/null 2>&1 || need_compose=1
  if [[ "$need_docker" -eq 1 || "$need_compose" -eq 1 ]] || ! command -v openssl >/dev/null 2>&1 || ! command -v python3 >/dev/null 2>&1 || ! command -v curl >/dev/null 2>&1; then
    log "آماده‌سازی پیش‌نیازهای Ubuntu"
    export DEBIAN_FRONTEND=noninteractive
    apt-get update
    local packages=(ca-certificates curl openssl python3)
    if [[ "$need_docker" -eq 1 ]]; then packages+=(docker.io); fi
    if [[ "$need_compose" -eq 1 ]]; then
      if apt-cache show docker-compose-v2 >/dev/null 2>&1; then packages+=(docker-compose-v2)
      elif apt-cache show docker-compose-plugin >/dev/null 2>&1; then packages+=(docker-compose-plugin)
      else fail "بسته Docker Compose v2 در مخازن Ubuntu پیدا نشد."; fi
    fi
    apt-get install -y "${packages[@]}"
  fi
  command -v docker >/dev/null 2>&1 || fail "Docker نصب نشد."
  docker compose version >/dev/null 2>&1 || fail "Docker Compose v2 نصب نشد."
  systemctl enable --now docker
}
install_prerequisites
cd "$BACKEND_DIR"

normalize_pg_url() {
  PG_URL_INPUT="$1" python3 - <<'PY'
import os, sys
from urllib.parse import urlsplit, urlunsplit
value = os.environ["PG_URL_INPUT"].strip().rstrip("/")
try:
    p = urlsplit(value)
    if p.scheme != "https" or not p.hostname or p.username or p.password or p.query or p.fragment or p.path not in ("", "/"):
        raise ValueError
    print(urlunsplit((p.scheme, p.netloc, "", "", "")))
except Exception:
    print("آدرس باید HTTPS و ریشه پنل باشد؛ مسیر /dashboard/#/ مجاز نیست.", file=sys.stderr)
    sys.exit(2)
PY
}

write_env_values() {
  ENV_FILE="$ENV_FILE" python3 - "$1" <<'PY'
import json, os, sys
from pathlib import Path
path = Path(os.environ["ENV_FILE"])
updates = json.loads(sys.argv[1])
lines = path.read_text().splitlines() if path.exists() else []
out, seen = [], set()
for line in lines:
    key = line.split("=", 1)[0].strip() if "=" in line and not line.lstrip().startswith("#") else None
    if key in updates:
        out.append(f"{key}={json.dumps(str(updates[key]))}")
        seen.add(key)
    else:
        out.append(line)
for key, value in updates.items():
    if key not in seen:
        out.append(f"{key}={json.dumps(str(value))}")
path.write_text("\n".join(out).rstrip() + "\n")
path.chmod(0o600)
PY
}
validate_admin_ids() {
  ADMIN_IDS_INPUT="$1" python3 - <<'PY'
import os, re, sys
ids = [v.strip() for v in os.environ["ADMIN_IDS_INPUT"].split(",") if v.strip()]
if not ids or len(ids) != len(set(ids)) or any(not re.fullmatch(r"\d{5,15}", v) for v in ids):
    print("حداقل یک شناسه عددی معتبر و بدون تکرار لازم است.", file=sys.stderr)
    sys.exit(1)
PY
}

printf '\n============================================\n'
printf '       GANGNET CORE | نصب‌کننده رسمی\n'
printf '============================================\n'
printf 'سرویس‌ها: PostgreSQL، API، داشبورد و ربات\n'

if [[ -f "$ENV_FILE" ]]; then
  log "نصب قبلی شناسایی شد؛ تنظیمات و دیتابیس حفظ می‌شوند."
  read -r -p "اتصال PasarGuard را تغییر می‌دهید؟ [y/N]: " UPDATE_PG
  if [[ "$UPDATE_PG" =~ ^[Yy]$ ]]; then
    read -r -p "آدرس پایه PasarGuard [https://sub.gangnet.ir]: " PG_BASE_URL
    PG_BASE_URL="$(normalize_pg_url "${PG_BASE_URL:-https://sub.gangnet.ir}")" || fail "آدرس PasarGuard معتبر نیست."
    read -r -s -p "PasarGuard API Key: " PG_API_KEY; printf '\n'
    [[ -n "$PG_API_KEY" ]] || fail "API Key نمی‌تواند خالی باشد."
    ENV_BACKUP="$ENV_FILE.backup.$(date +%Y%m%d%H%M%S)"
    cp -p -- "$ENV_FILE" "$ENV_BACKUP"
    UPDATE_JSON="$(PG_BASE_URL="$PG_BASE_URL" PG_API_KEY="$PG_API_KEY" python3 - <<'PY'
import json, os
print(json.dumps({"PASARGUARD_BASE_URL":os.environ["PG_BASE_URL"],"PASARGUARD_API_KEY":os.environ["PG_API_KEY"]}))
PY
)"
    write_env_values "$UPDATE_JSON"
    unset PG_API_KEY
  fi
else
  FRESH_INSTALL=1
  log "نصب تازه؛ دریافت تنظیمات اولیه"
  read -r -p "آدرس پایه PasarGuard [https://sub.gangnet.ir]: " PG_BASE_URL
  PG_BASE_URL="$(normalize_pg_url "${PG_BASE_URL:-https://sub.gangnet.ir}")" || fail "آدرس PasarGuard معتبر نیست."
  read -r -s -p "PasarGuard API Key: " PG_API_KEY; printf '\n'
  [[ -n "$PG_API_KEY" ]] || fail "API Key الزامی است."
  read -r -p "نام کاربری مدیر اصلی [admin]: " MASTER_USERNAME
  MASTER_USERNAME="${MASTER_USERNAME:-admin}"
  read -r -s -p "رمز مدیر اصلی (حداقل 12 نویسه): " MASTER_PASSWORD; printf '\n'
  [[ ${#MASTER_PASSWORD} -ge 12 ]] || fail "رمز مدیر باید حداقل 12 نویسه داشته باشد."
  read -r -s -p "تکرار رمز مدیر: " MASTER_PASSWORD_CONFIRM; printf '\n'
  [[ "$MASTER_PASSWORD" == "$MASTER_PASSWORD_CONFIRM" ]] || fail "رمزهای واردشده یکسان نیستند."
  read -r -s -p "توکن ربات مادر تلگرام: " MASTER_BOT_TOKEN; printf '\n'
  [[ "$MASTER_BOT_TOKEN" =~ ^[0-9]{5,15}:[A-Za-z0-9_-]{20,}$ ]] || fail "فرمت توکن ربات معتبر نیست."
  read -r -p "شناسه عددی تلگرام مدیران (با کاما جدا کنید): " MASTER_TELEGRAM_ADMIN_IDS
  validate_admin_ids "$MASTER_TELEGRAM_ADMIN_IDS" || fail "شناسه مدیران معتبر نیست."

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
 "MASTER_BOT_TOKEN":os.environ["MASTER_BOT_TOKEN"], "MASTER_TELEGRAM_ADMIN_IDS":os.environ["MASTER_TELEGRAM_ADMIN_IDS"],
 "FERNET_KEY":os.environ["FERNET_KEY"], "PASARGUARD_BASE_URL":os.environ["PG_BASE_URL"],
 "PASARGUARD_API_KEY":os.environ["PG_API_KEY"], "PASARGUARD_TIMEOUT_SECONDS":"15"
}
p=Path(os.environ["ENV_FILE"])
p.write_text("\n".join(f"{k}={json.dumps(v)}" for k,v in values.items())+"\n")
p.chmod(0o600)
PY
  unset PG_API_KEY MASTER_BOT_TOKEN MASTER_PASSWORD_CONFIRM
fi

if [[ "$FRESH_INSTALL" -eq 0 ]]; then
  CURRENT_BOT="$(ENV_FILE="$ENV_FILE" python3 - <<'PY'
from pathlib import Path
import os
for line in Path(os.environ["ENV_FILE"]).read_text().splitlines():
    if line.startswith("MASTER_BOT_TOKEN="):
        print(line.split("=",1)[1].strip().strip('"')); break
PY
)"
  if [[ ! "$CURRENT_BOT" =~ ^[0-9]{5,15}:[A-Za-z0-9_-]{20,}$ ]]; then
    read -r -s -p "توکن ربات مادر تلگرام: " MASTER_BOT_TOKEN; printf '\n'
    [[ "$MASTER_BOT_TOKEN" =~ ^[0-9]{5,15}:[A-Za-z0-9_-]{20,}$ ]] || fail "توکن ربات معتبر نیست."
    write_env_values "$(MASTER_BOT_TOKEN="$MASTER_BOT_TOKEN" python3 -c 'import json,os; print(json.dumps({"MASTER_BOT_TOKEN":os.environ["MASTER_BOT_TOKEN"]}))')"
    unset MASTER_BOT_TOKEN
  fi
  CURRENT_IDS="$(ENV_FILE="$ENV_FILE" python3 - <<'PY'
from pathlib import Path
import os
for line in Path(os.environ["ENV_FILE"]).read_text().splitlines():
    if line.startswith("MASTER_TELEGRAM_ADMIN_IDS="):
        print(line.split("=",1)[1].strip().strip('"')); break
PY
)"
  if [[ -z "$CURRENT_IDS" || "$CURRENT_IDS" == '""' ]]; then
    read -r -p "شناسه عددی تلگرام مدیران (با کاما جدا کنید): " MASTER_TELEGRAM_ADMIN_IDS
    validate_admin_ids "$MASTER_TELEGRAM_ADMIN_IDS" || fail "شناسه مدیران معتبر نیست."
    write_env_values "$(MASTER_TELEGRAM_ADMIN_IDS="$MASTER_TELEGRAM_ADMIN_IDS" python3 -c 'import json,os; print(json.dumps({"MASTER_TELEGRAM_ADMIN_IDS":os.environ["MASTER_TELEGRAM_ADMIN_IDS"]}))')"
  fi
fi

chmod 600 "$ENV_FILE"
log "ساخت ایمیج Backend"
docker compose build api

if [[ "$FRESH_INSTALL" -eq 1 ]]; then
  log "تولید هش رمز مدیر"
  MASTER_HASH="$(printf '%s' "$MASTER_PASSWORD" | docker compose run --rm -T --no-deps api python -c 'import sys; from pwdlib import PasswordHash; print(PasswordHash.recommended().hash(sys.stdin.read()))')"
  unset MASTER_PASSWORD
  write_env_values "$(MASTER_HASH="$MASTER_HASH" python3 -c 'import json,os; print(json.dumps({"MASTER_PASSWORD_HASH":os.environ["MASTER_HASH"]}))')"
fi

log "بررسی اتصال و سطح دسترسی API در PasarGuard"
docker compose run --rm --no-deps api python -m app.tools.verify_pasarguard

log "راه‌اندازی PostgreSQL، API، داشبورد و ربات"
docker compose up -d --build

log "انتظار برای سلامت API"
API_READY=0
for _ in $(seq 1 30); do
  if curl --fail --silent http://127.0.0.1:8000/health >/dev/null 2>&1; then API_READY=1; break; fi
  sleep 4
done
if [[ "$API_READY" -ne 1 ]]; then
  docker compose ps
  fail "API آماده نشد. تنظیمات حفظ شده‌اند؛ گزارش را با docker compose logs --tail=100 api بررسی کنید."
fi

printf '\n============================================\n'
printf '       نصب GANGNET CORE تکمیل شد\n'
printf '============================================\n'
docker compose ps
printf '\nداشبورد محلی: http://127.0.0.1:8080\n'
printf 'API محلی:      http://127.0.0.1:8000\n'
printf '\nبرای دسترسی اینترنتی، Reverse Proxy و TLS باید جداگانه تنظیم شوند.\n'
printf 'فایل محرمانه تنظیمات: %s\n' "$ENV_FILE"
printf 'کلیدها و توکن‌ها را در چت یا Git ارسال نکنید.\n'
