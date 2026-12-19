#!/usr/bin/env bash
set -Eeuo pipefail
umask 077

REPO="gangnetir/GANGNET-CORE"
REF="develop"
INSTALL_DIR="/opt/gangnet-core"
TMP_DIR="/opt/gangnet-core.download.$$"
ARCHIVE="$TMP_DIR/source.tar.gz"

fail() { printf '\n[GANGNET] خطا: %s\n' "$1" >&2; exit 1; }
trap 'rm -rf -- "$TMP_DIR"' EXIT

[[ "$EUID" -eq 0 ]] || fail "برای نصب، دستور را با sudo اجرا کنید."
command -v curl >/dev/null 2>&1 || fail "curl نصب نیست."
command -v tar >/dev/null 2>&1 || fail "tar نصب نیست."
command -v python3 >/dev/null 2>&1 || fail "python3 نصب نیست."
[[ ! -e "$INSTALL_DIR" ]] || fail "$INSTALL_DIR از قبل وجود دارد؛ برای جلوگیری از بازنویسی نصب متوقف شد."

mkdir -m 700 -p "$TMP_DIR"
printf '\n============================================\n'
printf '       GANGNET CORE | دریافت نسخه خصوصی\n'
printf '============================================\n'
printf 'فقط مالک مخزن یا مدیر فنی مورداعتماد باید این Bootstrap را اجرا کند.\n'
printf 'این توکن امکان دریافت سورس خصوصی را می‌دهد؛ آن را به نمایندگان یا مشتریان ندهید.\n'
printf 'یک Fine-grained token با دسترسی Contents: Read-only همین مخزن لازم است.\n'
printf 'توکن فقط برای دریافت سورس استفاده می‌شود و در فایل تنظیمات ذخیره نخواهد شد.\n'
read -r -s -p "GitHub read-only token: " GH_TOKEN < /dev/tty
printf '\n'
[[ -n "$GH_TOKEN" ]] || fail "توکن خالی است."

printf '[GANGNET] دریافت بسته از GitHub...\n'
PUBLIC_URL="https://api.github.com/repos/$REPO/tarball/$REF"
if ! curl --fail --location --silent --show-error --retry 2 \
  -H "Accept: application/vnd.github+json" "$PUBLIC_URL" -o "$ARCHIVE"; then
  printf '[GANGNET] مخزن عمومی در دسترس نیست؛ دریافت خصوصی فعال می‌شود.\n'
  read -r -s -p "GitHub read-only token: " GH_TOKEN < /dev/tty
  printf '\n'
  [[ -n "$GH_TOKEN" ]] || fail "توکن خالی است."
  if ! printf 'header = "Accept: application/vnd.github+json"\nheader = "Authorization: Bearer %s"\nurl = "%s"\n' "$GH_TOKEN" "$PUBLIC_URL" |
    curl --config - --fail --location --silent --show-error --retry 2 --output "$ARCHIVE"; then
    unset GH_TOKEN
    fail "دریافت بسته انجام نشد؛ وضعیت مخزن و مجوز Contents: Read-only را بررسی کنید."
  fi
  unset GH_TOKEN
fi

python3 - "$ARCHIVE" <<'PY'
import sys, tarfile
with tarfile.open(sys.argv[1], "r:gz") as archive:
    members = archive.getmembers()
    if not members:
        raise SystemExit("بسته GitHub خالی است.")
    for member in members:
        parts = member.name.split("/")
        if member.name.startswith("/") or ".." in parts:
            raise SystemExit("مسیر ناامن در آرشیو شناسایی شد.")
PY

mkdir -m 755 -p "$INSTALL_DIR"
tar -xzf "$ARCHIVE" --strip-components=1 -C "$INSTALL_DIR"
[[ -f "$INSTALL_DIR/install.sh" && -f "$INSTALL_DIR/backend/docker-compose.yml" ]] || fail "ساختار بسته دریافتی معتبر نیست."
bash -n "$INSTALL_DIR/install.sh" || fail "بررسی نحوی نصب‌کننده ناموفق بود."

printf '[GANGNET] اجرای نصب‌کننده اصلی...\n'
cd "$INSTALL_DIR"
bash "$INSTALL_DIR/install.sh"
