#!/usr/bin/env python3
"""Build the merged community index from directory/registries.json (standard library only).

    python3 scripts/directory_index.py [--directory FILE] [--out DIR] [--strict]

Writes DIR/r/index.json (every item of every non-revoked registry) and copies DIR/r/registries.json.
@mosio and @gfonts are not included: the platform serves them. A registry that cannot be read is skipped and
reported on stderr; with --strict that is an error (exit 1).
"""
import ipaddress
import json
import os
import re
import shutil
import socket
import sys
import urllib.error
import urllib.parse
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import directory_check  # noqa: E402

TIMEOUT = 15
MAX_BYTES = 5 * 1024 * 1024
MAX_REDIRECTS = 3
MAX_ITEMS = 5000
NAME_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,63}$")
UA = "mosio-packs-directory/1"


class FetchError(Exception):
    pass


class _HttpsOnly(urllib.request.HTTPRedirectHandler):
    max_redirections = MAX_REDIRECTS

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        target = urllib.parse.urljoin(req.full_url, newurl)
        check_address(target)
        return super().redirect_request(req, fp, code, msg, headers, target)


def check_address(url):
    """https only, and the host must not resolve to a private, loopback or link-local address."""
    p = urllib.parse.urlsplit(url)
    if p.scheme != "https" or not p.hostname:
        raise FetchError(f"{url}: only https is allowed")
    try:
        infos = socket.getaddrinfo(p.hostname, p.port or 443, type=socket.SOCK_STREAM)
    except OSError as e:
        raise FetchError(f"{url}: cannot resolve host: {e}") from e
    for info in infos:
        ip = ipaddress.ip_address(info[4][0])
        if not ip.is_global:
            raise FetchError(f"{url}: host resolves to a non-public address")


def fetch(url, allow_file=False):
    """Return the bytes at `url`. https only (file:// only when allow_file, for tests)."""
    if url.startswith("file://"):
        if not allow_file:
            raise FetchError(f"{url}: only https is allowed")
        with open(urllib.request.url2pathname(urllib.parse.urlsplit(url).path), "rb") as f:
            data = f.read(MAX_BYTES + 1)
    else:
        check_address(url)
        opener = urllib.request.build_opener(_HttpsOnly)
        req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json"})
        try:
            with opener.open(req, timeout=TIMEOUT) as r:
                data = r.read(MAX_BYTES + 1)
        except (urllib.error.URLError, OSError, ValueError) as e:
            raise FetchError(f"{url}: {e}") from e
    if len(data) > MAX_BYTES:
        raise FetchError(f"{url}: larger than {MAX_BYTES} bytes")
    return data


def read_registry(ns, entry, allow_file=False):
    """Fetch and parse one registry.json. Returns (base_url, document)."""
    base = entry["url"].rstrip("/") + "/"
    try:
        doc = json.loads(fetch(base + "registry.json", allow_file))
    except ValueError as e:
        raise FetchError(f"{base}registry.json: not valid JSON: {e}") from e
    if not isinstance(doc, dict) or not isinstance(doc.get("items"), list):
        raise FetchError(f"{base}registry.json: no items list")
    if doc.get("name") != ns[1:]:
        raise FetchError(f"{base}registry.json: name is {doc.get('name')!r}, expected {ns[1:]!r}")
    if len(doc["items"]) > MAX_ITEMS:
        raise FetchError(f"{base}registry.json: more than {MAX_ITEMS} items")
    return base, doc


def _text(v, default=""):
    return v if isinstance(v, str) else default


def index_items(ns, entry, base, doc):
    out = []
    for it in doc["items"]:
        if not isinstance(it, dict) or not NAME_RE.match(_text(it.get("name"))):
            continue
        name = it["name"]
        row = {
            "namespace": ns,
            "name": name,
            "type": _text(it.get("type")),
            "title": _text(it.get("title"), name),
            "description": _text(it.get("description")),
            "author": _text(it.get("author")) or entry["author"],
            "license": _text(it.get("license")) or entry["license"],
            "url": f"{base}{name}.json",
            "homepage": _text(doc.get("homepage")) or entry["homepage"],
        }
        if isinstance(it.get("version"), str):
            row["version"] = it["version"]
        if isinstance(it.get("tags"), list):
            row["tags"] = [t for t in it["tags"] if isinstance(t, str)]
        out.append(row)
    return out


def build(directory, out_dir, allow_file=False, only=None):
    """Write out_dir/r/index.json and registries.json. Returns (item_count, failures)."""
    with open(directory, encoding="utf-8") as f:
        raw = f.read()
    doc = json.loads(raw)
    problems = directory_check.check(doc)
    if problems:
        raise SystemExit("directory is invalid:\n" + "\n".join(problems))
    items, failures = [], []
    for ns, entry in sorted(doc["registries"].items()):
        if entry["revoked"] is not None or (only and ns not in only):
            continue
        try:
            base, reg = read_registry(ns, entry, allow_file)
            items.extend(index_items(ns, entry, base, reg))
        except (FetchError, OSError) as e:
            failures.append((ns, str(e)))
    items.sort(key=lambda r: (r["namespace"], r["name"]))
    dest = os.path.join(out_dir, "r")
    os.makedirs(dest, exist_ok=True)
    with open(os.path.join(dest, "index.json"), "w", encoding="utf-8") as f:
        json.dump({"count": len(items), "items": items}, f, indent=2, sort_keys=True, ensure_ascii=False)
        f.write("\n")
    shutil.copyfile(directory, os.path.join(dest, "registries.json"))
    return len(items), failures


def main(argv):
    args = argv[1:]
    opts = {"--directory": "directory/registries.json", "--out": "out"}
    strict = "--strict" in args
    args = [a for a in args if a != "--strict"]
    while args:
        if args[0] not in opts or len(args) < 2:
            print(__doc__, file=sys.stderr)
            return 2
        opts[args[0]] = args[1]
        args = args[2:]
    n, failures = build(opts["--directory"], opts["--out"])
    for ns, msg in failures:
        print(f"::warning::{ns} skipped: {msg}" if os.environ.get("GITHUB_ACTIONS") else f"{ns} skipped: {msg}", file=sys.stderr)
    print(f"index: {n} items, {len(failures)} registries skipped -> {opts['--out']}/r/index.json")
    return 1 if (strict and failures) else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
