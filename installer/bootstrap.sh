#!/usr/bin/env bash
set -Eeuo pipefail
umask 077

REPO="gangnetir/GANGNET-CORE"
REF="main"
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
printf '       GANGNET CORE | نصب‌کننده رسمی\n'
printf '============================================\n'
printf '[GANGNET] دریافت بسته از GitHub...\n'
PUBLIC_URL="https://api.github.com/repos/$REPO/tarball/$REF"
if ! curl --fail --location --silent --show-error --retry 2 \
  -H "Accept: application/vnd.github+json" "$PUBLIC_URL" -o "$ARCHIVE"; then
  printf '[GANGNET] دریافت عمومی ناموفق بود؛ برای مخزن خصوصی احراز هویت لازم است.\n'
  printf 'فقط مالک یا مدیر فنی مورداعتماد باید توکن Contents: Read-only وارد کند.\n'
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
        if member.issym() or member.islnk() or not (member.isfile() or member.isdir()):
            raise SystemExit("نوع فایل غیرمجاز در آرشیو شناسایی شد.")
PY

mkdir -m 755 -p "$INSTALL_DIR"
tar -xzf "$ARCHIVE" --strip-components=1 -C "$INSTALL_DIR"
[[ -f "$INSTALL_DIR/install.sh" && -f "$INSTALL_DIR/backend/docker-compose.yml" ]] || fail "ساختار بسته دریافتی معتبر نیست."
bash -n "$INSTALL_DIR/install.sh" || fail "بررسی نحوی نصب‌کننده ناموفق بود."

printf '[GANGNET] اجرای نصب‌کننده اصلی...\n'
cd "$INSTALL_DIR"
bash "$INSTALL_DIR/install.sh"
