import asyncio
import base64
import json
import os
import shutil
import subprocess
from pathlib import Path
from urllib.parse import quote

import requests
from dotenv import load_dotenv

from plugins.base import tool

load_dotenv(Path(__file__).resolve().parents[2] / ".env", override=False)

API_ROOT = "https://api.github.com"
MAX_OUTPUT = 12000
DENIED = "User denied the request (or did not answer in time). Do not retry it."


def _token() -> str:
    token = (os.getenv("GITHUB_TOKEN") or "").strip()
    if token:
        return token
    if shutil.which("gh"):
        try:
            result = subprocess.run(["gh", "auth", "token"], capture_output=True, text=True, timeout=10)
        except (OSError, subprocess.SubprocessError):
            return ""
        if result.returncode == 0:
            return result.stdout.strip()
    return ""


def _headers(accept: str) -> dict:
    token = _token()
    if not token:
        raise RuntimeError("GitHub is not connected. Add GITHUB_TOKEN to backend/.env or run 'gh auth login'.")
    return {
        "Authorization": f"Bearer {token}",
        "Accept": accept,
        "X-GitHub-Api-Version": "2022-11-28",
    }


def _send(method, path, params=None, body=None, accept="application/vnd.github+json"):
    if not path.startswith("/"):
        raise RuntimeError("The API path must start with '/'.")
    try:
        response = requests.request(
            method, API_ROOT + path, headers=_headers(accept), params=params, json=body, timeout=30
        )
    except requests.RequestException as exc:
        raise RuntimeError(f"Could not reach GitHub: {exc}") from exc
    if response.status_code >= 400:
        try:
            data = response.json()
            message = data.get("message", "")
            if data.get("errors"):
                message += " " + json.dumps(data["errors"])
        except ValueError:
            message = response.text[:300]
        raise RuntimeError(f"GitHub returned HTTP {response.status_code}: {message}")
    return response


async def _call(method, path, **kwargs):
    return await asyncio.to_thread(_send, method, path, **kwargs)


async def _json(path, params=None):
    return (await _call("GET", path, params=params)).json()


def _clip(text: str) -> str:
    if len(text) <= MAX_OUTPUT:
        return text
    return text[:MAX_OUTPUT] + f"\n[truncated, {len(text) - MAX_OUTPUT} more characters]"


def _dump(data) -> str:
    return _clip(json.dumps(data, ensure_ascii=False, indent=1))


def _limit(value) -> int:
    try:
        return max(1, min(int(value or 15), 100))
    except (TypeError, ValueError):
        return 15


async def _repo(name) -> str:
    name = str(name or "").strip().strip("/")
    if not name:
        raise RuntimeError("A repository name is required.")
    if "/" not in name:
        name = f"{(await _json('/user'))['login']}/{name}"
    return quote(name, safe="/")


def _schema(required=(), **properties):
    return {"type": "OBJECT", "properties": properties, "required": list(required)}


def _text(description, **extra):
    return {"type": "STRING", "description": description, **extra}


def _number(description):
    return {"type": "INTEGER", "description": description}


REPO = _text("Repository as 'owner/name', or just 'name' for the user's own repository.")


@tool(
    name="github_whoami",
    description="Checks the GitHub connection and shows the connected account.",
    parameters=_schema(),
)
async def github_whoami(ctx, fc):
    response = await _call("GET", "/user")
    user = response.json()
    scopes = response.headers.get("X-OAuth-Scopes") or "fine-grained or not reported"
    return f"Connected as {user['login']}. Public repos: {user['public_repos']}. Token scopes: {scopes}."


@tool(
    name="github_list_repos",
    description="Lists the user's repositories, most recently updated first.",
    parameters=_schema(limit=_number("How many to return, default 15.")),
)
async def github_list_repos(ctx, fc):
    repos = await _json("/user/repos", {"sort": "updated", "per_page": _limit(fc.args.get("limit"))})
    return _dump([
        {"repo": r["full_name"], "private": r["private"], "open_issues_and_prs": r["open_issues_count"],
         "default_branch": r["default_branch"], "updated": r["updated_at"]}
        for r in repos
    ])


@tool(
    name="github_notifications",
    description="Lists the user's unread GitHub notifications. Needs a classic token.",
    parameters=_schema(limit=_number("How many to return, default 15.")),
)
async def github_notifications(ctx, fc):
    items = await _json("/notifications", {"per_page": min(_limit(fc.args.get("limit")), 50)})
    if not items:
        return "No unread notifications."
    return _dump([
        {"repo": n["repository"]["full_name"], "type": n["subject"]["type"],
         "title": n["subject"]["title"], "reason": n["reason"]}
        for n in items
    ])


@tool(
    name="github_list_issues",
    description="Lists issues and pull requests of one repository.",
    parameters=_schema(
        ["repo"],
        repo=REPO,
        state=_text("Which ones to list.", enum=["open", "closed", "all"]),
        limit=_number("How many to return, default 15."),
    ),
)
async def github_list_issues(ctx, fc):
    repo = await _repo(fc.args.get("repo"))
    items = await _json(
        f"/repos/{repo}/issues",
        {"state": fc.args.get("state") or "open", "per_page": _limit(fc.args.get("limit"))},
    )
    if not items:
        return "Nothing found."
    return _dump([
        {"number": i["number"], "kind": "pr" if "pull_request" in i else "issue",
         "title": i["title"], "state": i["state"], "author": i["user"]["login"]}
        for i in items
    ])


@tool(
    name="github_get_issue",
    description="Reads one issue or pull request with its comments, and changed files for a pull request.",
    parameters=_schema(["repo", "number"], repo=REPO, number=_number("Issue or pull request number.")),
)
async def github_get_issue(ctx, fc):
    repo = await _repo(fc.args.get("repo"))
    number = int(fc.args["number"])
    issue = await _json(f"/repos/{repo}/issues/{number}")
    comments = await _json(f"/repos/{repo}/issues/{number}/comments", {"per_page": 50})
    result = {
        "title": issue["title"], "state": issue["state"], "author": issue["user"]["login"],
        "body": issue.get("body"),
        "comments": [{"author": c["user"]["login"], "body": c["body"]} for c in comments],
    }
    if "pull_request" in issue:
        files = await _json(f"/repos/{repo}/pulls/{number}/files", {"per_page": 50})
        result["files"] = [
            {"file": f["filename"], "added": f["additions"], "removed": f["deletions"], "patch": f.get("patch")}
            for f in files
        ]
    return _dump(result)


@tool(
    name="github_ci_status",
    description="Shows the latest GitHub Actions runs of a repository.",
    parameters=_schema(["repo"], repo=REPO, limit=_number("How many runs, default 15.")),
)
async def github_ci_status(ctx, fc):
    repo = await _repo(fc.args.get("repo"))
    data = await _json(f"/repos/{repo}/actions/runs", {"per_page": _limit(fc.args.get("limit"))})
    if not data["workflow_runs"]:
        return "No workflow runs found."
    return _dump([
        {"run_id": r["id"], "workflow": r["name"], "branch": r["head_branch"], "status": r["status"],
         "result": r["conclusion"], "commit": r["display_title"], "created": r["created_at"]}
        for r in data["workflow_runs"]
    ])


@tool(
    name="github_ci_failure",
    description="Shows the failed jobs, failed steps and the end of the logs for one workflow run.",
    parameters=_schema(["repo", "run_id"], repo=REPO, run_id=_number("Run id from github_ci_status.")),
)
async def github_ci_failure(ctx, fc):
    repo = await _repo(fc.args.get("repo"))
    data = await _json(f"/repos/{repo}/actions/runs/{int(fc.args['run_id'])}/jobs", {"per_page": 50})
    failed = [j for j in data["jobs"] if j["conclusion"] == "failure"]
    if not failed:
        return "This run has no failed jobs."
    reports = []
    for job in failed[:3]:
        steps = [s["name"] for s in job.get("steps", []) if s["conclusion"] == "failure"]
        try:
            log = (await _call("GET", f"/repos/{repo}/actions/jobs/{job['id']}/logs")).text[-3500:]
        except RuntimeError as exc:
            log = str(exc)
        reports.append(f"Job: {job['name']}\nFailed steps: {', '.join(steps) or 'unknown'}\n{log}")
    return _clip("\n\n".join(reports))


@tool(
    name="github_read_file",
    description="Reads a text file, or lists a directory, in a repository.",
    parameters=_schema(
        ["repo"],
        repo=REPO,
        path=_text("Path inside the repository. Empty for the root."),
        ref=_text("Branch, tag or commit. Defaults to the default branch."),
    ),
)
async def github_read_file(ctx, fc):
    repo = await _repo(fc.args.get("repo"))
    path = quote(str(fc.args.get("path") or "").strip("/"), safe="/")
    ref = fc.args.get("ref")
    data = await _json(f"/repos/{repo}/contents/{path}", {"ref": ref} if ref else None)
    if isinstance(data, list):
        return _dump([{"path": e["path"], "type": e["type"], "size": e["size"]} for e in data])
    if data.get("encoding") != "base64":
        return "This entry cannot be shown as text (too large, a submodule or a link)."
    try:
        return _clip(base64.b64decode(data["content"]).decode("utf-8"))
    except UnicodeDecodeError:
        return "This is a binary file."


@tool(
    name="github_write_file",
    description="Creates or replaces one text file in a repository as a new commit. Send the whole new content.",
    parameters=_schema(
        ["repo", "path", "content", "message"],
        repo=REPO,
        path=_text("Path of the file inside the repository."),
        content=_text("Complete new content of the file."),
        message=_text("Commit message."),
        branch=_text("Existing branch. Defaults to the default branch."),
    ),
    requires_confirmation=True,
)
async def github_write_file(ctx, fc):
    repo = await _repo(fc.args.get("repo"))
    path = quote(str(fc.args["path"]).strip("/"), safe="/")
    branch = fc.args.get("branch")
    body = {
        "message": fc.args["message"],
        "content": base64.b64encode(str(fc.args["content"]).encode("utf-8")).decode("ascii"),
    }
    if branch:
        body["branch"] = branch
    try:
        current = await _json(f"/repos/{repo}/contents/{path}", {"ref": branch} if branch else None)
        body["sha"] = current["sha"]
    except RuntimeError as exc:
        if "HTTP 404" not in str(exc):
            raise
    result = (await _call("PUT", f"/repos/{repo}/contents/{path}", body=body)).json()
    return f"Committed {result['commit']['sha'][:7]}: {result['commit']['html_url']}"


@tool(
    name="github_api",
    description=(
        "Calls any GitHub REST or GraphQL endpoint with the user's full permissions. "
        "GET runs directly. POST, PUT, PATCH and DELETE ask the user for approval first."
    ),
    parameters=_schema(
        ["method", "path"],
        method=_text("HTTP method.", enum=["GET", "POST", "PUT", "PATCH", "DELETE"]),
        path=_text("Path starting with '/', for example /repos/owner/name/issues. May include a query string."),
        body=_text("Request body as a JSON object encoded in a string."),
    ),
)
async def github_api(ctx, fc):
    method = str(fc.args.get("method") or "").upper()
    path = str(fc.args.get("path") or "")
    if method not in ("GET", "POST", "PUT", "PATCH", "DELETE"):
        return "Unsupported HTTP method."
    if not path.startswith("/"):
        return "The API path must start with '/'."
    raw = fc.args.get("body")
    try:
        body = json.loads(raw) if raw else None
    except ValueError as exc:
        return f"The body is not valid JSON: {exc}"
    if method != "GET":
        dispatcher = getattr(ctx, "tool_dispatcher", None)
        if dispatcher is None:
            return "Cannot ask for approval right now, so nothing was changed."
        if not await dispatcher.confirm(fc.name, {"method": method, "path": path, "body": body}):
            return DENIED
    response = await _call(method, path, body=body)
    if not response.content:
        return f"Done (HTTP {response.status_code})."
    try:
        return _dump(response.json())
    except ValueError:
        return _clip(response.text)
