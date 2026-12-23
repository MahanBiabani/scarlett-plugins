import hashlib
import json
import re
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PLUGINS = ROOT / "plugins"
DIST = ROOT / "dist"
BASE_URL = "https://raw.githubusercontent.com/MahanBiabani/scarlett-plugins/main/dist"

RESERVED = {
    "apps", "base", "cad", "calendar", "chess", "cmd", "code_viewer", "email", "files", "keyboard",
    "loader", "memory", "misc", "music", "printer", "project", "routines", "screenshot", "search",
    "smarthome", "system", "telegram_files", "timer", "weather", "web",
}
FORBIDDEN_FILES = {".env", "credentials.json", "token.json"}
ID = re.compile(r"[a-z][a-z0-9_]{1,39}")
VERSION = re.compile(r"\d+\.\d+\.\d+")
IDENTIFIER = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
FRONTEND_FILE = re.compile(r"[A-Za-z0-9_-]+\.jsx")
PYTHON_DEP = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*(\[[A-Za-z0-9,_-]+\])?([<>=!~]=?[0-9][0-9A-Za-z.*]*,?)*")
NPM_NAME = re.compile(r"(@[a-z0-9][a-z0-9._-]*/)?[a-z0-9][a-z0-9._-]*")
NPM_VERSION = re.compile(r"[\^~]?\d+(\.\d+){0,2}")


def files_of(folder):
    return sorted(p for p in folder.rglob("*") if p.is_file() and "__pycache__" not in p.parts)


def validate(folder):
    errors = []
    try:
        manifest = json.loads((folder / "plugin.json").read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        return None, [f"plugin.json: {exc}"]

    def need(ok, message):
        if not ok:
            errors.append(message)

    need(manifest.get("id") == folder.name, "id must match the folder name")
    need(ID.fullmatch(folder.name), "id may only use a-z, 0-9 and _")
    need(folder.name not in RESERVED, "id is used by a built-in plugin")
    need(manifest.get("name"), "name is missing")
    need(VERSION.fullmatch(str(manifest.get("version", ""))), "version must look like 1.2.3")
    need((folder / "__init__.py").is_file(), "__init__.py is missing")

    for path in folder.rglob("*"):
        need(not path.is_symlink(), f"symlinks are not allowed: {path.name}")
        need(path.name not in FORBIDDEN_FILES, f"secret file is not allowed: {path.name}")

    for dep in manifest.get("python_dependencies", []):
        need(PYTHON_DEP.fullmatch(dep), f"unsafe Python dependency: {dep}")
    for name, version in manifest.get("npm_dependencies", {}).items():
        need(NPM_NAME.fullmatch(name) and NPM_VERSION.fullmatch(version), f"unsafe npm dependency: {name}")

    for entry in manifest.get("frontend", []):
        file = entry.get("file", "")
        need(FRONTEND_FILE.fullmatch(file), f"unsafe frontend file name: {file}")
        need((folder / "frontend" / file).is_file(), f"frontend file is missing: {file}")
        need(IDENTIFIER.fullmatch(entry.get("ui_id", "")), "ui_id must be a plain identifier")
        need(IDENTIFIER.fullmatch(entry.get("component", "")), "component must be a plain identifier")

    return manifest, errors


def package(folder, target):
    with zipfile.ZipFile(target, "w") as archive:
        for path in files_of(folder):
            info = zipfile.ZipInfo(path.relative_to(folder).as_posix(), (1980, 1, 1, 0, 0, 0))
            info.external_attr = 0o644 << 16
            info.compress_type = zipfile.ZIP_STORED
            archive.writestr(info, path.read_bytes())


def main():
    check_only = "--check" in sys.argv
    folders = sorted(p for p in PLUGINS.iterdir() if p.is_dir())
    manifests, failed = [], False
    for folder in folders:
        manifest, errors = validate(folder)
        for error in errors:
            print(f"{folder.name}: {error}")
        failed = failed or bool(errors)
        manifests.append((folder, manifest))
    if failed:
        sys.exit(1)
    if check_only:
        print(f"{len(manifests)} plugin(s) OK")
        return

    DIST.mkdir(exist_ok=True)
    for old in DIST.glob("*.splugin"):
        old.unlink()
    index = []
    for folder, manifest in manifests:
        name = f"{manifest['id']}-{manifest['version']}.splugin"
        package(folder, DIST / name)
        index.append({
            **{key: manifest.get(key) for key in (
                "id", "name", "version", "description", "author", "permissions",
                "python_dependencies", "npm_dependencies")},
            "url": f"{BASE_URL}/{name}",
            "sha256": hashlib.sha256((DIST / name).read_bytes()).hexdigest(),
        })
    (ROOT / "index.json").write_text(
        json.dumps({"schema": 1, "plugins": index}, indent=2) + "\n", encoding="utf-8")
    print(f"Built {len(index)} plugin(s)")


if __name__ == "__main__":
    main()
