"""CLI entrypoint for Pod.ai Non-Eligible Opportunities Email Notifier."""

from __future__ import annotations

import argparse
import logging
import sys
from datetime import datetime, timezone

from pod_notifier.config import Settings, load_settings, validate_email_settings
from pod_notifier.emailer import send_email
from pod_notifier.fetcher import (
    SessionExpiredError,
    fetch_not_eligible_opportunities,
    run_interactive_login,
)
from pod_notifier.formatter import (
    build_alert_email,
    build_session_expired_email,
    build_test_email,
)
from pod_notifier.state import (
    find_new_opportunities,
    load_state_store,
    mark_seen,
    save_state_store,
)


def configure_logging(settings: Settings, verbose: bool = False) -> None:
    """Configure file logging (and console logging when stdout exists)."""
    settings.log_file.parent.mkdir(parents=True, exist_ok=True)
    level = logging.DEBUG if verbose else logging.INFO
    handlers: list[logging.Handler] = [logging.FileHandler(settings.log_file, encoding="utf-8")]
    if sys.stdout is not None:
        handlers.append(logging.StreamHandler(sys.stdout))
    logging.basicConfig(
        level=level,
        format="%(asctime)s [%(levelname)s] %(message)s",
        handlers=handlers,
    )


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def handle_login(settings: Settings) -> int:
    """Open interactive browser sign-in and confirm Non-Eligible feed loads."""
    print(f"Opening {settings.pod_portal_url} in {settings.browser_channel or 'browser'}...")
    print("Sign into your MIT-ADT Pod.ai account (check 'Remember me').")
    print("The window will close automatically once the Non-Eligible feed loads.")
    ok = run_interactive_login(settings)
    if ok:
        print("Login verified and saved in browser_profile/.")
        return 0
    print("Login was cancelled or timed out before the Opportunities feed loaded.", file=sys.stderr)
    return 1


def handle_test_email(settings: Settings) -> int:
    """Send a test email to confirm SMTP configuration."""
    validate_email_settings(settings)
    subject, text_body, html_body = build_test_email(settings.pod_portal_url)
    send_email(settings, subject, text_body, html_body)
    print(f"Test email sent successfully to {', '.join(settings.email_to)}.")
    return 0


def handle_check(
    settings: Settings,
    *,
    init_only: bool = False,
    dry_run: bool = False,
    send_latest: bool = False,
    headed: bool = False,
) -> int:
    """Fetch Non-Eligible opportunities, diff against state, and email new items."""
    logger = logging.getLogger(__name__)
    state = load_state_store(settings)
    now_iso = _utc_now_iso()

    if not dry_run and not init_only and (send_latest or state.get("initialized")):
        validate_email_settings(settings)

    try:
        items = fetch_not_eligible_opportunities(settings, headless=not headed)
    except SessionExpiredError as exc:
        logger.warning("%s", exc)
        if not dry_run and not state.get("sessionAlertSent"):
            try:
                subject, text_body, html_body = build_session_expired_email(settings.pod_portal_url)
                send_email(settings, subject, text_body, html_body)
                state["sessionAlertSent"] = True
                state["lastCheckedAt"] = now_iso
                save_state_store(settings, state)
                logger.info("Sent session-expired notification email.")
            except Exception as email_exc:
                logger.error("Could not send session-expired email: %s", email_exc)
        return 2

    logger.info("Fetched %d Non-Eligible opportunity items from page 1.", len(items))

    if send_latest:
        if not items:
            print("No Non-Eligible opportunities returned to preview.")
            return 0
        latest = [items[0]]
        subject, text_body, html_body = build_alert_email(
            latest, settings.opportunities_base_url, settings.pod_portal_url
        )
        if dry_run:
            print(f"[DRY RUN] Would send: {subject}\n\n{text_body}")
            return 0
        send_email(settings, subject, text_body, html_body)
        print(f"Sample alert sent for: {subject}")
        return 0

    if init_only or not state.get("initialized"):
        mark_seen(state, items, now_iso)
        if dry_run:
            print(f"[DRY RUN] Would initialize baseline with {len(items)} existing items.")
            return 0
        save_state_store(settings, state)
        logger.info("Initialized baseline with %d existing Non-Eligible items (no alert sent).", len(items))
        return 0

    new_items = find_new_opportunities(items, state)
    if not new_items:
        state["sessionAlertSent"] = False
        state["lastCheckedAt"] = now_iso
        if not dry_run:
            save_state_store(settings, state)
        logger.info("No new Non-Eligible opportunities found.")
        return 0

    subject, text_body, html_body = build_alert_email(
        new_items, settings.opportunities_base_url, settings.pod_portal_url
    )
    if dry_run:
        print(f"[DRY RUN] Would send email:\nSubject: {subject}\n\n{text_body}")
        return 0

    send_email(settings, subject, text_body, html_body)
    mark_seen(state, new_items, now_iso)
    save_state_store(settings, state)
    logger.info("Sent email alert for %d new Non-Eligible opportunity(ies).", len(new_items))
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Email notifier for new 'Non Eligible' opportunities on MIT-ADT Pod.ai."
    )
    parser.add_argument("--login", action="store_true", help="Open browser to sign in and save session.")
    parser.add_argument("--test-email", action="store_true", help="Send a test email to verify SMTP.")
    parser.add_argument(
        "--init",
        action="store_true",
        help="Save current Non-Eligible items as seen without sending an email.",
    )
    parser.add_argument(
        "--send-latest",
        action="store_true",
        help="Send a sample alert email for the newest Non-Eligible opportunity.",
    )
    parser.add_argument("--dry-run", action="store_true", help="Preview actions without sending email or saving state.")
    parser.add_argument("--headed", action="store_true", help="Show browser window during check.")
    parser.add_argument("--verbose", action="store_true", help="Enable debug logging.")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    settings = load_settings()
    configure_logging(settings, verbose=args.verbose)

    try:
        if args.login:
            return handle_login(settings)
        if args.test_email:
            return handle_test_email(settings)
        return handle_check(
            settings,
            init_only=args.init,
            dry_run=args.dry_run,
            send_latest=args.send_latest,
            headed=args.headed,
        )
    except Exception as exc:
        logging.getLogger(__name__).exception("Notifier failed: %s", exc)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
