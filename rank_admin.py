"""Encrypted ranking credentials and per-key request accounting."""
import hashlib
import os
import re
import secrets
import time
from contextlib import closing
from urllib.error import HTTPError
from urllib.parse import urlencode

from cryptography.fernet import Fernet, InvalidToken

import providers

PUBLIC_ERROR = "Ranking is temporarily unavailable. Please try again later."
RETRYABLE_KEY_STATUS = {401, 403, 429}


class AdminError(ValueError):
    pass


def schema(db):
    db.execute("""CREATE TABLE IF NOT EXISTS ranking_keys (
        slot INTEGER PRIMARY KEY CHECK(slot BETWEEN 1 AND 3), fingerprint TEXT UNIQUE,
        encrypted BLOB NOT NULL)""")
    db.execute("""CREATE TABLE IF NOT EXISTS ranking_usage (
        fingerprint TEXT PRIMARY KEY, attempts INTEGER NOT NULL DEFAULT 0,
        failures INTEGER NOT NULL DEFAULT 0, status TEXT NOT NULL DEFAULT 'Ready',
        cooldown INTEGER NOT NULL DEFAULT 0)""")


def authorized(header):
    expected = os.environ.get("RANK_ADMIN_TOKEN", "")
    return len(expected) >= 32 and secrets.compare_digest(header.encode(), ("Bearer " + expected).encode())


def cipher():
    try:
        return Fernet(os.environ.get("RANK_KEY_ENCRYPTION", "").encode())
    except ValueError as exc:
        raise AdminError("Set a valid RANK_KEY_ENCRYPTION value on the server to manage keys.") from exc


def fingerprint(secret):
    return hashlib.sha256(secret.encode()).hexdigest()


def configured_keys(db):
    entries = {row[0]: (row[1], row[2], "panel") for row in db.execute(
        "SELECT slot,fingerprint,encrypted FROM ranking_keys ORDER BY slot")}
    initial = os.environ.get("SERPAPI_KEY", "").strip()
    if initial and 1 not in entries and all(item[0] != fingerprint(initial) for item in entries.values()):
        entries[1] = (fingerprint(initial), initial, "environment")
    return dict(sorted(entries.items()))


def reveal(item):
    if item[2] == "environment":
        return item[1]
    try:
        return cipher().decrypt(item[1]).decode()
    except InvalidToken as exc:
        raise AdminError("This key cannot be decrypted. Restore the previous encryption value or replace the key.") from exc


def snapshot(db):
    slots = []
    for slot, item in configured_keys(db).items():
        row = db.execute("SELECT attempts,failures,status,cooldown FROM ranking_usage WHERE fingerprint=?", (item[0],)).fetchone()
        attempts, failures, status, cooldown = row or (0, 0, "Ready", 0)
        slots.append(dict(slot=slot, source=item[2], attempts=attempts, failures=failures,
                          status=status, cooldownUntil=cooldown))
    try:
        cipher()
        can_store = True
    except AdminError:
        can_store = False
    return dict(slots=slots, canStore=can_store)


def edit(db, action, slot, value=None):
    if action == "save":
        if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9_-]{24,160}", value.strip()):
            raise AdminError("Paste a valid SerpApi key.")
        value = value.strip()
        key_id = fingerprint(value)
        encrypted = cipher().encrypt(value.encode())
        db.execute("BEGIN IMMEDIATE")
        if any(existing != slot and item[0] == key_id for existing, item in configured_keys(db).items()):
            raise AdminError("That key is already configured in another slot.")
        db.execute("INSERT INTO ranking_keys VALUES(?,?,?) ON CONFLICT(slot) DO UPDATE SET fingerprint=excluded.fingerprint, encrypted=excluded.encrypted",
                   (slot, key_id, encrypted))
        return
    item = configured_keys(db).get(slot)
    if not item:
        raise AdminError("This slot has no key.")
    if action == "remove" and item[2] == "panel":
        db.execute("DELETE FROM ranking_keys WHERE slot=? AND fingerprint=?", (slot, item[0]))
    elif action == "reset":
        db.execute("UPDATE ranking_usage SET attempts=0,failures=0 WHERE fingerprint=?", (item[0],))
    elif action == "retry":
        db.execute("UPDATE ranking_usage SET cooldown=0,status='Ready' WHERE fingerprint=?", (item[0],))
    else:
        raise AdminError("This action is unavailable for the selected key.")


def quota(item):
    try:
        data = providers.request("https://serpapi.com/account.json?" + urlencode({"api_key": reveal(item)}), timeout=6)
        if data.get("error") or type(data.get("total_searches_left")) is not int:
            raise AdminError("The account quota could not be read.")
        fields = ("total_searches_left", "searches_per_month", "this_month_usage", "plan_renewal_date")
        return {field: data.get(field) for field in fields if type(data.get(field)) is int
                or (field == "plan_renewal_date" and isinstance(data.get(field), str)
                    and re.fullmatch(r"\d{4}-\d{2}-\d{2}", data[field]))}
    except (OSError, TypeError, AttributeError, ValueError) as exc:
        raise AdminError("The account quota could not be read. Check whether the key is active.") from exc


def record(database, key_id, status, cooldown=0):
    failure = int(status != "Ready")
    with closing(database()) as db, db:
        db.execute("""INSERT INTO ranking_usage VALUES(?,1,?,?,?)
            ON CONFLICT(fingerprint) DO UPDATE SET attempts=attempts+1, failures=failures+excluded.failures,
            status=CASE WHEN cooldown>excluded.cooldown AND excluded.failures=0 THEN status ELSE excluded.status END,
            cooldown=max(cooldown,excluded.cooldown)""", (key_id, failure, status, cooldown))


def search_page(database, params):
    with closing(database()) as db, db:
        entries = configured_keys(db)
        paused = {row[0] for row in db.execute("SELECT fingerprint FROM ranking_usage WHERE cooldown>?", (time.time(),))}
    for item in entries.values():
        if item[0] in paused:
            continue
        try:
            secret = reveal(item)
        except AdminError:
            continue
        try:
            query = urlencode(dict(params, api_key=secret))
            data = providers.request("https://serpapi.com/search.json?" + query, timeout=8)
        except HTTPError as exc:
            fallback = exc.code in RETRYABLE_KEY_STATUS
            record(database, item[0], f"HTTP {exc.code}", int(time.time()) + 900 if fallback else 0)
            exc.close()
            if fallback:
                continue
            raise AdminError(PUBLIC_ERROR) from None
        except (OSError, ValueError):
            record(database, item[0], "Request failed")
            raise AdminError(PUBLIC_ERROR) from None
        if not isinstance(data, dict) or data.get("error") or data.get("search_metadata", {}).get("status") != "Success":
            record(database, item[0], "Search failed")
            raise AdminError(PUBLIC_ERROR)
        record(database, item[0], "Ready")
        return data
    raise AdminError(PUBLIC_ERROR)
