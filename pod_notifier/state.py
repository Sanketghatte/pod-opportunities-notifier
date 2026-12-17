"""Persistent state management (local JSON or Private GitHub Gist)."""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

from pod_notifier.config import Settings


def empty_state() -> dict[str, Any]:
    """Return a fresh default state dictionary."""
    return {
        "initialized": False,
        "seen": {},
        "sessionAlertSent": False,
        "lastCheckedAt": None,
    }


def _normalize_state(data: Any) -> dict[str, Any]:
    """Validate parsed JSON into the canonical state schema."""
    if not isinstance(data, dict):
        return empty_state()

    state = empty_state()
    state["initialized"] = bool(data.get("initialized", False))
    seen = data.get("seen")
    if isinstance(seen, dict):
        state["seen"] = seen
    state["sessionAlertSent"] = bool(data.get("sessionAlertSent", False))
    state["lastCheckedAt"] = data.get("lastCheckedAt")
    return state


def load_state(path: Path) -> dict[str, Any]:
    """Load persisted state JSON from disk, falling back to an empty state."""
    if not path.exists():
        return empty_state()

    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return empty_state()

    return _normalize_state(data)


def save_state(path: Path, state: dict[str, Any]) -> None:
    """Atomically persist state JSON to disk."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_suffix(".tmp")
    tmp_path.write_text(json.dumps(state, indent=2, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp_path, path)


def _gist_request(method: str, settings: Settings, payload: dict[str, Any] | None = None) -> dict[str, Any]:
    """Make an authenticated GitHub Gist API request."""
    url = f"https://api.github.com/gists/{settings.gist_id}"
    headers = {
        "Authorization": f"Bearer {settings.gist_token}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "pod-opportunities-notifier",
    }
    data_bytes = None
    if payload is not None:
        data_bytes = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        headers["Content-Type"] = "application/json"

    req = urllib.request.Request(url, data=data_bytes, headers=headers, method=method)
    with urllib.request.urlopen(req, timeout=20) as resp:
        return json.loads(resp.read().decode("utf-8"))


def load_state_store(settings: Settings) -> dict[str, Any]:
    """Load state from Private GitHub Gist if configured, otherwise local file."""
    if settings.gist_id and settings.gist_token:
        gist = _gist_request("GET", settings)
        files = gist.get("files") or {}
        file_entry = files.get(settings.gist_filename)
        if not isinstance(file_entry, dict) or not file_entry.get("content"):
            return empty_state()
        try:
            return _normalize_state(json.loads(file_entry["content"]))
        except json.JSONDecodeError:
            return empty_state()

    return load_state(settings.state_file)


def save_state_store(settings: Settings, state: dict[str, Any]) -> None:
    """Persist state to Private GitHub Gist if configured, otherwise local file."""
    if settings.gist_id and settings.gist_token:
        payload = {
            "files": {
                settings.gist_filename: {
                    "content": json.dumps(state, indent=2, ensure_ascii=False)
                }
            }
        }
        _gist_request("PATCH", settings, payload=payload)
        return

    save_state(settings.state_file, state)


def opportunity_id(item: dict[str, Any]) -> str:
    """Return the canonical stable identifier for an opportunity item."""
    raw = item.get("objectToken") or item.get("token") or ""
    return str(raw).strip()


def find_new_opportunities(items: list[dict[str, Any]], state: dict[str, Any]) -> list[dict[str, Any]]:
    """Return unseen opportunities in API order without duplicates."""
    seen: dict[str, Any] = state.get("seen", {})
    batch_ids: set[str] = set()
    new_items: list[dict[str, Any]] = []

    for item in items:
        item_id = opportunity_id(item)
        if not item_id or item_id in seen or item_id in batch_ids:
            continue
        batch_ids.add(item_id)
        new_items.append(item)

    return new_items


def mark_seen(state: dict[str, Any], items: list[dict[str, Any]], checked_at_iso: str) -> None:
    """Record opportunities as seen and update check metadata."""
    seen: dict[str, Any] = state.setdefault("seen", {})
    for item in items:
        item_id = opportunity_id(item)
        if not item_id or item_id in seen:
            continue
        seen[item_id] = {
            "companyName": item.get("companyName") or "",
            "title": item.get("title") or "",
            "createdAt": item.get("createdAt") or "",
            "firstSeenAt": checked_at_iso,
        }

    state["initialized"] = True
    state["sessionAlertSent"] = False
    state["lastCheckedAt"] = checked_at_iso
