# MIT-ADT Pod.ai Non-Eligible Email Notifier

Automatically monitors the **Non Eligible** opportunities feed (`https://mitadt.pod.ai/d/OokXlQ/opportunities/?eligibilityType=2`) and sends an email alert whenever a new company appears there.

---

## Option 1: 100% Free Cloud Hosting — GitHub Actions (No Card, Runs When Laptop Is Off)

Included workflow: `.github/workflows/check_opportunities.yml`

### Best Unlimited Setup (Public Repo + Private Gist = No Minute Cap, $0)
Public repositories get **unlimited** standard Linux GitHub Actions minutes with zero credit card, while your secrets and `seen_opportunities.json` stay completely private:
1. Create a **Private Gist** at https://gist.github.com named `seen_opportunities.json` with content `{}`. Copy the Gist ID from the URL (`https://gist.github.com/<user>/<GIST_ID>`).
2. Create a GitHub Personal Access Token (fine-grained or classic with `gist` scope) at https://github.com/settings/tokens.
3. Push this folder (without `.env` — `.gitignore` already excludes it) to a new **public** GitHub repo.
4. In the repo's **Settings → Secrets and variables → Actions**, add:
   - `SMTP_USER` — your Gmail address
   - `SMTP_PASSWORD` — your 16-character Gmail App Password (from https://myaccount.google.com/apppasswords)
   - `EMAIL_TO` — recipient email
   - `POD_EMAIL` — your MIT-ADT Pod.ai login email
   - `POD_PASSWORD` — your MIT-ADT Pod.ai password
   - `GIST_ID` — your Private Gist ID
   - `GIST_TOKEN` — your GitHub token with `gist` permission
5. Go to **Actions → Pod.ai Non-Eligible Notifier → Run workflow**:
   - Run once with `mode: test-email` to confirm email delivery.
   - Run once with `mode: init` to save existing companies as seen.
   - After that, the cron job checks automatically every 15 minutes 24/7!

> **Alternative (Private Repo without Gist):** Private GitHub repos include 2,000 free Linux minutes/month. Change `cron: '*/15 * * * *'` to `cron: '*/30 * * * *'` in `.github/workflows/check_opportunities.yml` (~1,440 min/month), and omit `GIST_ID`/`GIST_TOKEN` so state is committed directly to the private repo.

---

## Option 2: Free Always-On Linux VPS (Oracle Cloud Always Free / GCP `e2-micro`)

If you want a 24/7 Linux server with zero cron delays or 60-day GitHub inactivity checks:
- **Oracle Cloud Always Free:** Up to 2 ARM OCPUs + 12 GB RAM (or 2 AMD Micro VMs, 1 GB RAM), 200 GB storage, 10 TB/month egress — $0 forever (card verification required; ARM availability varies by region).
- **Google Cloud Always Free (`e2-micro`):** 1 `e2-micro` VM (1 GB RAM) in eligible US regions (`us-central1`, `us-east1`, `us-west1`) — $0 for full monthly hours (card required; check external IPv4 billing rules).

On an Ubuntu/Debian VPS, run:
```bash
chmod +x setup_linux.sh
./setup_linux.sh
```

*(Note: **PythonAnywhere free tier** blocks outbound requests to `mitadt.pod.ai`/`api.pod.ai` via its whitelist, and **Render free tier** has no free cron jobs or background workers.)*

---

## Option 3: Local Windows PC (Runs Whenever Laptop Is On)

1. Generate a 16-character Gmail App Password at https://myaccount.google.com/apppasswords.
2. Double-click **`setup.bat`** (or run `.\setup.bat` in PowerShell / Command Prompt). It configures `.env` locally, sends a `--test-email`, opens Microsoft Edge once for your Pod.ai sign-in (`--login`), saves baseline items (`--init`), and optionally registers the silent Windows Scheduled Task (`PodNonEligibleNotifier`).

## Manual Commands

```powershell
# Interactive Pod.ai sign-in (saves session in browser_profile/)
.\.venv\Scripts\python.exe monitor.py --login

# Verify email delivery
.\.venv\Scripts\python.exe monitor.py --test-email

# Preview a real alert using the latest Non-Eligible item
.\.venv\Scripts\python.exe monitor.py --send-latest

# Run one check without sending emails or updating state
.\.venv\Scripts\python.exe monitor.py --dry-run

# Run a normal check
.\.venv\Scripts\python.exe monitor.py

# Install or remove the Windows Scheduled Task
powershell -ExecutionPolicy Bypass -File .\install_task.ps1 -IntervalMinutes 15
powershell -ExecutionPolicy Bypass -File .\install_task.ps1 -Uninstall
```
