"""Push bot state to Supabase so the database poller (pg_cron) knows: current IG token,
which reels are ours/handled, and when queued reels become due."""
import json, os, pathlib
import requests
import bot

ROOT = pathlib.Path(__file__).resolve().parent
if not (bot.SB_URL and bot.SB_KEY):
    raise SystemExit("no Supabase configured")
rest = f"{bot.SB_URL}/rest/v1"
h = bot.sb_headers({"Content-Type": "application/json", "Prefer": "resolution=merge-duplicates"})
token = os.environ.get("IG_TOKEN_NEW") or os.environ.get("IG_TOKEN", "")
pend = bot.load_json(ROOT / "state" / "pending.json", [])
rows = [{"key": "ig_token", "value": token},
        {"key": "pending_after", "value": min((p["after"] for p in pend), default="")}]
r = requests.post(f"{rest}/bot_config", headers=h, json=rows, timeout=60)
print("config", r.status_code, r.text[:200])
ids = {s["posted_id"] for s in bot.load_state()} | set(bot.load_json(ROOT / "state" / "processed.json", []))
r = requests.post(f"{rest}/bot_seen", headers=bot.sb_headers({"Content-Type": "application/json",
                  "Prefer": "resolution=ignore-duplicates"}), json=[{"id": i} for i in ids], timeout=60)
print("seen", r.status_code, len(ids), r.text[:200])
