import json
import os
import sys
import time
import urllib.error
import urllib.parse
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


def post(webhook, plugin, thread_id):
    body = {"content": message(plugin), "allowed_mentions": {"parse": []}}
    query = {"wait": "true"}
    if thread_id:
        query["thread_id"] = thread_id
    else:
        body["thread_name"] = plugin["name"][:100]
    request = urllib.request.Request(
        f"{webhook}?{urllib.parse.urlencode(query)}",
        data=json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json", "User-Agent": "scarlett-plugins/1.0"},
    )
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            return json.load(response)["channel_id"]
    except urllib.error.HTTPError as exc:
        sys.exit(f"Discord returned {exc.code}: {exc.read().decode(errors='replace')}")


def main():
    webhook = os.environ.get("DISCORD_WEBHOOK_URL", "").strip()
    if not webhook:
        sys.exit("DISCORD_WEBHOOK_URL is not set")
    plugins = json.loads((ROOT / "index.json").read_text(encoding="utf-8"))["plugins"]
    state = json.loads(STATE.read_text(encoding="utf-8")) if STATE.exists() else {}
    for plugin in plugins:
        known = state.get(plugin["id"], {})
        if known.get("version") == plugin["version"]:
            continue
        thread_id = post(webhook, plugin, known.get("thread"))
        state[plugin["id"]] = {"version": plugin["version"], "thread": thread_id}
        STATE.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
        print(f"Announced {plugin['id']} {plugin['version']}")
        time.sleep(2)


if __name__ == "__main__":
    main()
