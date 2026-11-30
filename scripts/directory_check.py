#!/usr/bin/env python3
"""Offline checker for directory/registries.json (standard library only).

    python3 scripts/directory_check.py [FILE]
    python3 scripts/directory_check.py FILE --changed-since OLD_FILE   # print URLs of added/changed entries

Exit 0 when valid, 1 with one problem per line otherwise.
"""
import json
import re
import sys
from datetime import date
from urllib.parse import urlsplit

RESERVED = frozenset(
    "mosio gfonts local official admin root system registry registries support".split()
)
NS_RE = re.compile(r"^@[a-z0-9][a-z0-9-]{0,31}$")
DATE_RE = re.compile(r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$")
ENTRY_KEYS = {"url", "homepage", "author", "description", "license", "added", "revoked"}
REVOKED_KEYS = {"reason", "date"}
LIMITS = {"author": 100, "description": 300, "license": 60}
# Licences the directory refuses outright (NC / ND). The full allow-list check is done by `mosio registry validate`.
BAD_LICENSE = re.compile(r"(^|[-_ ])(NC|ND)([-_ ]|$)", re.I)


def valid_date(s):
    if not isinstance(s, str) or not DATE_RE.match(s):
        return False
    try:
        date.fromisoformat(s)
    except ValueError:
        return False
    return True


def https_url(u, allow_query=False):
    if not isinstance(u, str) or any(c.isspace() for c in u):
        return False
    p = urlsplit(u)
    if p.scheme != "https" or not p.hostname or p.username or p.password:
        return False
    if p.fragment or (p.query and not allow_query):
        return False
    return True


def norm_url(u):
    return u.rstrip("/").lower()


def check(doc):
    """Return a list of problem strings."""
    out = []
    if not isinstance(doc, dict):
        return ["top level must be a JSON object"]
    extra = set(doc) - {"$schema", "registries"}
    if extra:
        out.append(f"unknown top-level keys: {sorted(extra)}")
    regs = doc.get("registries")
    if not isinstance(regs, dict):
        return out + ['"registries" must be an object'] 
    seen = {}
    for ns, e in regs.items():
        at = f"registries.{ns}"
        if not NS_RE.match(ns):
            out.append(f"{at}: namespace must be @ then lowercase letters, digits and dashes (max 32 chars after @)")
        elif ns[1:] in RESERVED:
            out.append(f"{at}: namespace is reserved")
        if not isinstance(e, dict):
            out.append(f"{at}: entry must be an object")
            continue
        keys = set(e)
        for k in sorted(ENTRY_KEYS - keys):
            out.append(f"{at}: missing {k!r}")
        for k in sorted(keys - ENTRY_KEYS):
            out.append(f"{at}: unknown key {k!r}")
        if "url" in e:
            if not https_url(e["url"]):
                out.append(f"{at}.url: must be an https URL without query or fragment")
            else:
                key = norm_url(e["url"])
                if key in seen:
                    out.append(f"{at}.url: same URL as {seen[key]}")
                seen[key] = ns
        if "homepage" in e and not https_url(e["homepage"], allow_query=True):
            out.append(f"{at}.homepage: must be an https URL")
        for k, n in LIMITS.items():
            if k in e and (not isinstance(e[k], str) or not e[k].strip() or len(e[k]) > n):
                out.append(f"{at}.{k}: must be a non-empty string of at most {n} characters")
        if isinstance(e.get("license"), str) and BAD_LICENSE.search(e["license"]):
            out.append(f"{at}.license: NC and ND licences are not accepted")
        if "added" in e and not valid_date(e["added"]):
            out.append(f"{at}.added: must be a real date, YYYY-MM-DD")
        if "revoked" in e:
            r = e["revoked"]
            if r is None:
                pass
            elif not isinstance(r, dict):
                out.append(f"{at}.revoked: must be null or an object with reason and date")
            else:
                for k in sorted(REVOKED_KEYS - set(r)):
                    out.append(f"{at}.revoked: missing {k!r}")
                for k in sorted(set(r) - REVOKED_KEYS):
                    out.append(f"{at}.revoked: unknown key {k!r}")
                if "reason" in r and (not isinstance(r["reason"], str) or not r["reason"].strip() or len(r["reason"]) > 500):
                    out.append(f"{at}.revoked.reason: must be a non-empty string of at most 500 characters")
                if "date" in r and not valid_date(r["date"]):
                    out.append(f"{at}.revoked.date: must be a real date, YYYY-MM-DD")
    return out


def load(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def changed(new, old):
    """Namespaces (non-revoked) whose entry is new or different from `old`, as (ns, url) pairs."""
    old_regs = (old or {}).get("registries", {})
    res = []
    for ns, e in sorted(new.get("registries", {}).items()):
        if e.get("revoked") is None and old_regs.get(ns) != e:
            res.append((ns, e["url"]))
    return res


def main(argv):
    args = argv[1:]
    old_path = None
    if "--changed-since" in args:
        i = args.index("--changed-since")
        old_path = args[i + 1]
        del args[i : i + 2]
    path = args[0] if args else "directory/registries.json"
    try:
        doc = load(path)
    except (OSError, ValueError) as e:
        print(f"{path}: cannot read: {e}", file=sys.stderr)
        return 1
    problems = check(doc)
    if problems:
        for p in problems:
            print(f"{path}: {p}", file=sys.stderr)
        return 1
    if old_path:
        try:
            old = load(old_path)
        except (OSError, ValueError):
            old = {}
        for ns, url in changed(doc, old):
            print(f"{ns}\t{url}")
    else:
        print(f"{path}: ok ({len(doc['registries'])} registries)")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
