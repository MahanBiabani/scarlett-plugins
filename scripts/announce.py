import json
import os
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
STATE = ROOT / "announced.json"


def message(plugin):
    lines = [
        f"**{plugin['name']}** v{plugin['version']}",
        plugin.get("description") or "",
        f"Author: {plugin.get('author') or 'unknown'}",
        f"Permissions: {', '.join(plugin.get('permissions') or []) or 'none'}",
        f"Python deps: {', '.join(plugin.get('python_dependencies') or []) or 'none'}",
        f"npm deps: {', '.join(plugin.get('npm_dependencies') or {}) or 'none'}",
        f"Download: <{plugin['url']}>",
        f"SHA-256: `{plugin['sha256']}`",
    ]
    return "\n".join(lines)[:2000]


def post(webhook, content):
    request = urllib.request.Request(
        webhook,
        data=json.dumps({"content": content, "allowed_mentions": {"parse": []}}).encode("utf-8"),
        headers={"Content-Type": "application/json", "User-Agent": "scarlett-plugins/1.0"},
    )
    try:
        with urllib.request.urlopen(request, timeout=30):
            pass
    except urllib.error.HTTPError as exc:
        sys.exit(f"Discord returned {exc.code}: {exc.read().decode(errors='replace')}")

def main():
    webhook = os.environ.get("DISCORD_WEBHOOK_URL", "").strip()
    if not webhook:
        sys.exit("DISCORD_WEBHOOK_URL is not set")
    plugins = json.loads((ROOT / "index.json").read_text(encoding="utf-8"))["plugins"]
    done = json.loads(STATE.read_text(encoding="utf-8")) if STATE.exists() else []
    for plugin in plugins:
        key = f"{plugin['id']}@{plugin['version']}"
        if key in done:
            continue
        post(webhook, message(plugin))
        done.append(key)
        STATE.write_text(json.dumps(done, indent=2) + "\n", encoding="utf-8")
        print(f"Announced {key}")
        time.sleep(2)


if __name__ == "__main__":
    main()
