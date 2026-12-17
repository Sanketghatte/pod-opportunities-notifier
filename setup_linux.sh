#!/usr/bin/env bash
set -euo pipefail

PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$PROJECT_DIR"

echo "=== MIT-ADT Pod.ai Non-Eligible Email Notifier (Linux VPS Setup) ==="

python3 -m venv .venv
.venv/bin/pip install --upgrade pip
.venv/bin/pip install -r requirements.txt
.venv/bin/playwright install chromium
.venv/bin/playwright install-deps chromium

if [ ! -f .env ]; then
  read -rp "Sender Gmail address: " SMTP_USER
  read -rsp "16-char Gmail App Password: " SMTP_PASSWORD
  echo ""
  read -rp "Recipient email [default: $SMTP_USER]: " EMAIL_TO
  EMAIL_TO="${EMAIL_TO:-$SMTP_USER}"
  read -rp "Pod.ai login email: " POD_EMAIL
  read -rsp "Pod.ai password: " POD_PASSWORD
  echo ""
  read -rp "Check interval in minutes [default: 10]: " INTERVAL
  INTERVAL="${INTERVAL:-10}"

  cat > .env <<EOF
POD_PORTAL_URL=https://mitadt.pod.ai/d/OokXlQ/opportunities/?eligibilityType=2
BROWSER_CHANNEL=
SMTP_HOST=smtp.gmail.com
SMTP_PORT=465
SMTP_USER=$SMTP_USER
SMTP_PASSWORD=$SMTP_PASSWORD
EMAIL_TO=$EMAIL_TO
POD_EMAIL=$POD_EMAIL
POD_PASSWORD=$POD_PASSWORD
CHECK_INTERVAL_MINUTES=$INTERVAL
EOF
  chmod 600 .env
fi

.venv/bin/python monitor.py --test-email
.venv/bin/python monitor.py --init

CRON_INTERVAL="$(grep -E '^CHECK_INTERVAL_MINUTES=' .env | cut -d= -f2 || echo 10)"
CRON_INTERVAL="${CRON_INTERVAL:-10}"
CRON_LINE="*/$CRON_INTERVAL * * * * cd $PROJECT_DIR && $PROJECT_DIR/.venv/bin/python monitor.py >> $PROJECT_DIR/logs/cron.log 2>&1"

mkdir -p "$PROJECT_DIR/logs"
(crontab -l 2>/dev/null | grep -v -F "$PROJECT_DIR/monitor.py"; echo "$CRON_LINE") | crontab -
echo "Installed cron job running every $CRON_INTERVAL minute(s). Setup complete!"
