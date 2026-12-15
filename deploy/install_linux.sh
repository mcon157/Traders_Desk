#!/usr/bin/env bash
# Install the desk as a systemd user service on a Linux desktop.
#   bash deploy/install_linux.sh
# What it does: creates .venv, installs the package with data extras, runs the tests, installs
# the user service, and enables "linger" so the service keeps running when you are logged out.
# It does not change power settings or anything outside your home directory (except linger,
# which may ask for your password).
set -euo pipefail

REPO="$(cd "$(dirname "$0")/.." && pwd)"
cd "$REPO"

echo "==> repo: $REPO"
command -v python3 >/dev/null || { echo "python3 not found"; exit 1; }

if [ ! -d .venv ]; then
  python3 -m venv .venv
fi
.venv/bin/pip install --upgrade pip >/dev/null
.venv/bin/pip install -e ".[data,dev]"

echo "==> tests"
.venv/bin/pytest -q

if [ ! -f .env ]; then
  cp .env.example .env
  echo "==> created .env from .env.example (add NTFY_TOPIC for phone alerts)"
fi

UNIT_DIR="$HOME/.config/systemd/user"
mkdir -p "$UNIT_DIR"
sed "s#__REPO__#$REPO#g" deploy/traders-desk.service > "$UNIT_DIR/traders-desk.service"
systemctl --user daemon-reload
systemctl --user enable --now traders-desk.service

if ! loginctl show-user "$USER" -p Linger 2>/dev/null | grep -q "Linger=yes"; then
  echo "==> enabling linger so the desk runs while you are logged out"
  loginctl enable-linger "$USER" || sudo loginctl enable-linger "$USER"
fi

echo
echo "Installed. Check it with:"
echo "  systemctl --user status traders-desk"
echo "  journalctl --user -u traders-desk -f"
echo "  .venv/bin/desk status"
echo "Stop new entries any time:  .venv/bin/desk halt   (resume: .venv/bin/desk resume)"
echo "Mode is $(grep -E '^mode:' config/desk.yaml | awk '{print $2}') (config/desk.yaml)."
