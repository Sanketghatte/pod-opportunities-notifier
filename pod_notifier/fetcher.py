"""Playwright browser session & API response capture for Pod.ai."""

from __future__ import annotations

import logging
import time
from typing import Any

from playwright.sync_api import Error as PlaywrightError
from playwright.sync_api import Page, Response, sync_playwright

from pod_notifier.config import Settings

logger = logging.getLogger(__name__)

OPPORTUNITIES_API_PATH = "/v4/api/students/opportunities/"


class SessionExpiredError(RuntimeError):
    """Raised when the saved Pod.ai session is missing or expired."""


def _is_not_eligible_response(response: Response) -> bool:
    """Return True if response is the Non-Eligible opportunities API payload."""
    return (
        response.status == 200
        and OPPORTUNITIES_API_PATH in response.url
        and "not_eligible=true" in response.url
    )


def _launch_persistent_context(playwright: Any, settings: Settings, headless: bool) -> Any:
    """Launch Edge/Chrome/Chromium with the persistent local user profile."""
    settings.profile_dir.mkdir(parents=True, exist_ok=True)
    kwargs: dict[str, Any] = {
        "headless": headless,
        "viewport": {"width": 1280, "height": 800},
        "user_agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
            "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
        ),
        "args": ["--disable-blink-features=AutomationControlled"],
    }
    if settings.browser_channel:
        kwargs["channel"] = settings.browser_channel
    return playwright.chromium.launch_persistent_context(str(settings.profile_dir), **kwargs)


def _is_on_login_page(page: Page) -> bool:
    """Detect whether Pod.ai has redirected to the login screen."""
    if "?next=" in page.url:
        return True
    try:
        return page.get_by_text("Log in to the Account", exact=False).first.is_visible(timeout=300)
    except PlaywrightError:
        return False


def _dismiss_cookie_banner(page: Page) -> None:
    """Dismiss Pod.ai cookie consent banner if it obscures login controls."""
    for label in ("Necessary cookies only", "Accept all cookies"):
        try:
            btn = page.get_by_role("button", name=label)
            if btn.is_visible(timeout=400):
                btn.click()
                return
        except PlaywrightError:
            pass


def _attempt_auto_login(page: Page, settings: Settings) -> None:
    """Fill and submit the Pod.ai login drawer using optional credentials."""
    logger.info("Attempting automatic sign-in with POD_EMAIL...")
    try:
        page.wait_for_load_state("networkidle", timeout=10000)
    except PlaywrightError:
        pass

    logger.info("Login page state: url=%s title=%s", page.url, page.title())
    _dismiss_cookie_banner(page)

    email_input = page.locator(
        'input[type="email"], input[name*="email" i], input[placeholder*="Email" i], input[id*="email" i]'
    ).first
    login_trigger = page.get_by_text("Log in to the Account", exact=False).first

    wait_deadline = time.monotonic() + 15.0
    while time.monotonic() < wait_deadline:
        try:
            if email_input.is_visible(timeout=200):
                break
        except PlaywrightError:
            pass
        try:
            if login_trigger.is_visible(timeout=200):
                _dismiss_cookie_banner(page)
                login_trigger.click()
                email_input.wait_for(state="visible", timeout=5000)
                break
        except PlaywrightError:
            pass
        page.wait_for_timeout(300)

    if not email_input.is_visible(timeout=500):
        body_snippet = ""
        try:
            body_snippet = " ".join(page.locator("body").inner_text(timeout=2000).split())[:400]
        except PlaywrightError:
            pass
        raise RuntimeError(
            f"Could not find Pod.ai login form on {page.url} (title={page.title()!r}, body={body_snippet!r})"
        )

    email_input.fill(settings.pod_email)
    password_input = page.locator(
        'input[type="password"], input[name*="password" i], input[placeholder*="Password" i]'
    ).first
    password_input.fill(settings.pod_password)

    remember_checkbox = page.get_by_label("Remember me", exact=False)
    try:
        if remember_checkbox.is_visible(timeout=500) and not remember_checkbox.is_checked():
            remember_checkbox.check()
    except PlaywrightError:
        pass

    submit_btn = page.locator('button:has-text("Log in"), input[type="submit"]').filter(
        has_not_text="Account"
    ).first
    if submit_btn.is_visible(timeout=1000):
        submit_btn.click()
    else:
        password_input.press("Enter")

    # Wait for login request & redirect off the login page before main loop checks URL
    login_wait_deadline = time.monotonic() + 15.0
    while time.monotonic() < login_wait_deadline:
        if "?next=" not in page.url and not _is_on_login_page(page):
            logger.info("Redirected after login to: %s", page.url)
            return
        page.wait_for_timeout(300)

    error_banner = page.locator('[role="alert"], .error, .errorlist, [class*="error" i]').first
    error_text = ""
    try:
        if error_banner.is_visible(timeout=300):
            error_text = " ".join(error_banner.inner_text(timeout=500).split())
    except PlaywrightError:
        pass
    raise SessionExpiredError(
        f"Pod.ai login did not redirect (still on {page.url}"
        + (f"; message={error_text!r}" if error_text else "")
        + "). Verify POD_EMAIL / POD_PASSWORD."
    )


def _extract_results(payload: Any) -> list[dict[str, Any]]:
    """Validate and return the `results` list from the API JSON payload."""
    if not isinstance(payload, dict) or not isinstance(payload.get("results"), list):
        raise RuntimeError("Unexpected API JSON format from Pod.ai opportunities endpoint.")
    return [item for item in payload["results"] if isinstance(item, dict)]


def run_interactive_login(settings: Settings, max_wait_seconds: int = 300) -> bool:
    """Open a visible browser window so the user can sign into Pod.ai once."""
    matched_responses: list[Response] = []

    with sync_playwright() as pw:
        context = _launch_persistent_context(pw, settings, headless=False)
        try:
            page = context.pages[0] if context.pages else context.new_page()
            page.on(
                "response",
                lambda resp: matched_responses.append(resp) if _is_not_eligible_response(resp) else None,
            )
            page.goto(settings.pod_portal_url, wait_until="domcontentloaded", timeout=settings.timeout_ms)

            deadline = time.monotonic() + max_wait_seconds
            while time.monotonic() < deadline:
                if matched_responses:
                    matched_responses[-1].finished()
                    page.wait_for_timeout(1500)
                    return True
                try:
                    page.wait_for_timeout(400)
                except PlaywrightError:
                    return False

            return False
        finally:
            try:
                context.close()
            except PlaywrightError:
                pass


def fetch_not_eligible_opportunities(settings: Settings, headless: bool = True) -> list[dict[str, Any]]:
    """Fetch the latest Non-Eligible opportunities using the saved browser session."""
    matched_responses: list[Response] = []
    seen_other_opportunities_api = False

    with sync_playwright() as pw:
        context = _launch_persistent_context(pw, settings, headless=headless)
        try:
            page = context.pages[0] if context.pages else context.new_page()

            def on_response(resp: Response) -> None:
                nonlocal seen_other_opportunities_api
                if _is_not_eligible_response(resp):
                    matched_responses.append(resp)
                elif resp.status == 200 and OPPORTUNITIES_API_PATH in resp.url:
                    seen_other_opportunities_api = True

            page.on("response", on_response)
            page.goto(settings.pod_portal_url, wait_until="domcontentloaded", timeout=settings.timeout_ms)

            attempted_login = False
            checked_non_eligible_fallback = False
            deadline = time.monotonic() + (settings.timeout_ms / 1000.0)

            while time.monotonic() < deadline:
                if matched_responses:
                    resp = matched_responses[-1]
                    resp.finished()
                    return _extract_results(resp.json())

                if _is_on_login_page(page):
                    # Allow brief redirect grace period before declaring session expired
                    page.wait_for_timeout(1000)
                    if matched_responses:
                        resp = matched_responses[-1]
                        resp.finished()
                        return _extract_results(resp.json())

                    if _is_on_login_page(page):
                        if settings.pod_email and settings.pod_password and not attempted_login:
                            attempted_login = True
                            _attempt_auto_login(page, settings)
                            deadline = time.monotonic() + (settings.timeout_ms / 1000.0)
                            continue
                        raise SessionExpiredError(
                            "Pod.ai session is missing or expired. Run `python monitor.py --login` to sign in."
                        )

                if seen_other_opportunities_api and not checked_non_eligible_fallback and "/opportunities/" in page.url:
                    # Fallback in case redirect after login dropped `?eligibilityType=2`
                    checked_non_eligible_fallback = True
                    try:
                        if "eligibilityType=2" not in page.url:
                            page.goto(settings.pod_portal_url, wait_until="domcontentloaded", timeout=settings.timeout_ms)
                        else:
                            non_elig_checkbox = page.get_by_label("Non Eligible", exact=False)
                            if non_elig_checkbox.is_visible(timeout=500) and not non_elig_checkbox.is_checked():
                                non_elig_checkbox.check()
                    except PlaywrightError:
                        pass

                page.wait_for_timeout(250)

            raise TimeoutError(
                f"Timed out after {settings.timeout_ms}ms waiting for Non-Eligible opportunities API response."
            )
        finally:
            try:
                context.close()
            except PlaywrightError:
                pass
