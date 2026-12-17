"""Formatting helpers for Pod.ai Non-Eligible opportunity alert emails."""

from __future__ import annotations

import html
from datetime import datetime, timedelta, timezone
from typing import Any

IST = timezone(timedelta(hours=5, minutes=30), name="IST")

POSITION_TYPE_LABELS = {
    1: "Full Time",
    2: "Internship + Full-Time",
    3: "Internship",
}


def format_indian_number(value: int | float) -> str:
    """Format a number using Indian digit grouping (e.g. 400000 -> 4,00,000)."""
    sign = "-" if value < 0 else ""
    abs_val = abs(value)
    if float(abs_val).is_integer():
        int_part = str(int(abs_val))
        frac_part = ""
    else:
        raw = f"{abs_val:.2f}".rstrip("0").rstrip(".")
        int_part, _, frac_part = raw.partition(".")
        frac_part = f".{frac_part}"

    if len(int_part) <= 3:
        grouped = int_part
    else:
        last_three = int_part[-3:]
        rest = int_part[:-3]
        pairs: list[str] = []
        while len(rest) > 2:
            pairs.append(rest[-2:])
            rest = rest[:-2]
        if rest:
            pairs.append(rest)
        grouped = ",".join(reversed(pairs)) + "," + last_three

    return f"{sign}{grouped}{frac_part}"


def format_inr_range(low: int | float | None, high: int | float | None) -> str | None:
    """Format a single INR figure or range, returning None if both are absent."""
    if low is None and high is None:
        return None
    if low is not None and high is not None and low != high:
        return f"INR {format_indian_number(low)} - INR {format_indian_number(high)}"
    single = low if low is not None else high
    assert single is not None
    return f"INR {format_indian_number(single)}"


def format_ist_datetime(raw: str | None) -> str | None:
    """Convert an ISO timestamp (assumed UTC when naive) to readable IST text."""
    if not raw:
        return None
    try:
        parsed = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError:
        return raw

    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    ist_dt = parsed.astimezone(IST)
    return ist_dt.strftime("%d %b, %Y - %I:%M %p IST")


def _format_duration(duration: dict[str, Any] | None) -> str | None:
    """Format `{days, weeks, months}` duration object if any part is non-zero."""
    if not isinstance(duration, dict):
        return None
    parts: list[str] = []
    for unit in ("months", "weeks", "days"):
        amount = duration.get(unit)
        if isinstance(amount, (int, float)) and amount > 0:
            label = unit[:-1] if amount == 1 else unit
            parts.append(f"{int(amount)} {label}")
    return ", ".join(parts) if parts else None


def summarize_position(position: dict[str, Any]) -> dict[str, str]:
    """Return structured display fields for a single position object."""
    pos_type = position.get("type")
    type_label = POSITION_TYPE_LABELS.get(pos_type, "Opportunity")
    role_title = str(position.get("title") or "").strip()

    comp_parts: list[str] = []
    if pos_type == 3:
        if position.get("showStipendToStudents") is not False:
            stipend_low = position.get("stipend") if position.get("stipend") is not None else position.get("package")
            stipend_high = (
                position.get("stipendMax") if position.get("stipendMax") is not None else position.get("packageMax")
            )
            stipend_text = format_inr_range(stipend_low, stipend_high)
            if stipend_text:
                comp_parts.append(f"Stipend: {stipend_text}")
    else:
        if position.get("showCtcToStudents") is not False:
            ctc_text = format_inr_range(position.get("package"), position.get("packageMax"))
            if ctc_text:
                comp_parts.append(f"CTC: {ctc_text}")
        if position.get("showStipendToStudents") is not False:
            stipend_text = format_inr_range(position.get("stipend"), position.get("stipendMax"))
            if stipend_text:
                comp_parts.append(f"Stipend: {stipend_text}")

    duration_text = _format_duration(position.get("duration"))
    if duration_text:
        comp_parts.append(f"Duration: {duration_text}")

    return {
        "role": role_title,
        "type": type_label,
        "details": " | ".join(comp_parts),
    }


def opportunity_url(item: dict[str, Any], base_opportunities_url: str) -> str:
    """Build the direct portal link for an opportunity card."""
    token = str(item.get("objectToken") or item.get("token") or "").strip()
    if not token:
        return base_opportunities_url
    return f"{base_opportunities_url.rstrip('/')}/{token}/"


def _primary_role(item: dict[str, Any]) -> str:
    positions = item.get("positions")
    if isinstance(positions, list) and positions:
        role = str(positions[0].get("title") or "").strip()
        if role:
            return role
    return str(item.get("title") or "New Opportunity").strip()


def build_alert_email(
    items: list[dict[str, Any]],
    base_opportunities_url: str,
    portal_url: str,
) -> tuple[str, str, str]:
    """Build `(subject, plain_text, html)` for new Non-Eligible opportunities."""
    if len(items) == 1:
        company = str(items[0].get("companyName") or "Unknown Company").strip()
        role = _primary_role(items[0])
        subject = f"[Pod.ai Not Eligible] {company} - {role}"
    else:
        companies = [str(item.get("companyName") or "Company").strip() for item in items[:3]]
        suffix = "..." if len(items) > 3 else ""
        subject = f"[Pod.ai Not Eligible] {len(items)} new opportunities ({', '.join(companies)}{suffix})"

    text_blocks: list[str] = [
        f"{len(items)} new company opportunity(ies) appeared in your Pod.ai Non Eligible section:",
        "",
    ]
    html_cards: list[str] = []

    for item in items:
        company = str(item.get("companyName") or "Unknown Company").strip()
        drive_title = str(item.get("title") or "").strip()
        industry = str(item.get("industry") or "").strip()
        locations = [str(loc).strip() for loc in (item.get("locations") or []) if str(loc).strip()]
        location_text = ", ".join(locations) if locations else "Not specified"
        posted_ist = format_ist_datetime(item.get("createdAt"))
        deadline_ist = format_ist_datetime(item.get("eventCloseDateTime"))
        detail_link = opportunity_url(item, base_opportunities_url)

        raw_positions = item.get("positions") if isinstance(item.get("positions"), list) else []
        summarized_positions = [summarize_position(pos) for pos in raw_positions if isinstance(pos, dict)]

        # Plain text block
        text_lines = [f"Company: {company}"]
        if drive_title:
            text_lines.append(f"Drive: {drive_title}")
        for pos in summarized_positions:
            role_line = f"- {pos['role'] or 'Role'} ({pos['type']})"
            if pos["details"]:
                role_line += f" — {pos['details']}"
            text_lines.append(role_line)
        if industry:
            text_lines.append(f"Industry: {industry}")
        text_lines.append(f"Location: {location_text}")
        if posted_ist:
            text_lines.append(f"Posted: {posted_ist}")
        if deadline_ist:
            text_lines.append(f"Registration Closes: {deadline_ist}")
        text_lines.append(f"Link: {detail_link}")
        text_lines.append("-" * 48)
        text_blocks.extend(text_lines)

        # HTML card
        pos_html = "".join(
            "<div style='margin:6px 0;padding:8px 10px;background:#f8fafc;border-radius:6px;'>"
            f"<strong>{html.escape(pos['role'] or 'Role')}</strong> "
            f"<span style='color:#475569;font-size:13px;'>({html.escape(pos['type'])})</span>"
            + (
                f"<div style='color:#334155;font-size:13px;margin-top:2px;'>{html.escape(pos['details'])}</div>"
                if pos["details"]
                else ""
            )
            + "</div>"
            for pos in summarized_positions
        )

        meta_rows: list[str] = []
        if industry:
            meta_rows.append(f"<strong>Industry:</strong> {html.escape(industry)}")
        meta_rows.append(f"<strong>Location:</strong> {html.escape(location_text)}")
        if posted_ist:
            meta_rows.append(f"<strong>Posted:</strong> {html.escape(posted_ist)}")
        if deadline_ist:
            meta_rows.append(f"<strong>Registration Closes:</strong> {html.escape(deadline_ist)}")

        html_cards.append(
            "<div style='border:1px solid #e2e8f0;border-radius:10px;padding:16px;margin-bottom:14px;background:#ffffff;'>"
            "<div style='display:inline-block;padding:2px 8px;border-radius:999px;background:#fef2f2;color:#b91c1c;"
            "font-size:11px;font-weight:600;margin-bottom:8px;'>Not Eligible</div>"
            f"<h2 style='margin:0 0 4px 0;font-size:18px;color:#0f172a;'>{html.escape(company)}</h2>"
            + (
                f"<div style='color:#475569;font-size:14px;margin-bottom:8px;'>{html.escape(drive_title)}</div>"
                if drive_title
                else ""
            )
            + pos_html
            + "<div style='margin-top:10px;color:#334155;font-size:13px;line-height:1.6;'>"
            + "<br>".join(meta_rows)
            + "</div>"
            + f"<div style='margin-top:12px;'><a href='{html.escape(detail_link)}' "
            "style='display:inline-block;padding:8px 14px;background:#2563eb;color:#ffffff;"
            "text-decoration:none;border-radius:6px;font-size:13px;font-weight:600;'>View Details on Pod.ai</a></div>"
            "</div>"
        )

    text_blocks.append(f"All Non Eligible opportunities: {portal_url}")
    plain_text = "\n".join(text_blocks)

    html_body = (
        "<!DOCTYPE html><html><body style='font-family:Segoe UI,Arial,sans-serif;background:#f1f5f9;padding:20px;margin:0;'>"
        "<div style='max-width:640px;margin:0 auto;'>"
        f"<h1 style='font-size:20px;color:#0f172a;margin:0 0 6px 0;'>New Non-Eligible Pod.ai Opportunities ({len(items)})</h1>"
        "<p style='color:#475569;font-size:14px;margin:0 0 16px 0;'>"
        "The following new companies appeared under your <strong>Non Eligible</strong> section on MIT-ADT Pod.ai."
        "</p>"
        + "".join(html_cards)
        + f"<p style='font-size:12px;color:#64748b;'>Open list: <a href='{html.escape(portal_url)}'>{html.escape(portal_url)}</a></p>"
        "</div></body></html>"
    )
    return subject, plain_text, html_body


def build_session_expired_email(portal_url: str) -> tuple[str, str, str]:
    """Build `(subject, plain_text, html)` notifying the user that re-login is needed."""
    subject = "[Pod.ai Notifier] Action needed: your Pod.ai login session expired"
    text_body = (
        "Your saved Pod.ai session expired, so the Non-Eligible job notifier could not check for new companies.\n\n"
        "Run `python monitor.py --login` (or setup_env.ps1) on your PC to sign in again, "
        "or optionally add POD_EMAIL and POD_PASSWORD to .env for automatic sign-in.\n\n"
        f"Portal URL: {portal_url}\n"
    )
    html_body = (
        "<!DOCTYPE html><html><body style='font-family:Segoe UI,Arial,sans-serif;padding:20px;color:#0f172a;'>"
        "<h2>Pod.ai Login Session Expired</h2>"
        "<p>Your saved browser session expired, so the Non-Eligible job notifier paused checking.</p>"
        "<p>Run <code>python monitor.py --login</code> on your PC to sign back in "
        "(or optionally configure <code>POD_EMAIL</code> and <code>POD_PASSWORD</code> in <code>.env</code>).</p>"
        f"<p><a href='{html.escape(portal_url)}'>{html.escape(portal_url)}</a></p>"
        "</body></html>"
    )
    return subject, text_body, html_body


def build_test_email(portal_url: str) -> tuple[str, str, str]:
    """Build `(subject, plain_text, html)` to verify SMTP delivery."""
    subject = "[Pod.ai Notifier] Test email — configuration works!"
    text_body = (
        "Your Pod.ai Non-Eligible email notifier can successfully send emails.\n\n"
        f"Monitored URL: {portal_url}\n"
    )
    html_body = (
        "<!DOCTYPE html><html><body style='font-family:Segoe UI,Arial,sans-serif;padding:20px;color:#0f172a;'>"
        "<h2>Pod.ai Notifier Test Email</h2>"
        "<p>Your SMTP email settings are working! You will receive an email whenever a new company appears in the "
        "<strong>Non Eligible</strong> section.</p>"
        f"<p>Monitored URL: <a href='{html.escape(portal_url)}'>{html.escape(portal_url)}</a></p>"
        "</body></html>"
    )
    return subject, text_body, html_body
