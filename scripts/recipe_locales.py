"""Indonesian titles and descriptions for the official recipes, kept in one file and merged into the registry index.

    python3 -I scripts/recipe_locales.py write   copy registry/locales/id.json into registry/mosio/registry.json
                                                as each recipe's `locales.id` ({title, description})
    python3 -I scripts/recipe_locales.py check   fail unless every recipe has Indonesian copy within the limits, the
                                                index matches the file, tags are gallery tags, and every recipe
                                                item still matches its sha256

Only the index changes: the recipe files (`<name>.json`) hold no title or description, so their bytes, versions and
hashes stay as they are. Readers that do not know `locales` ignore it; the English fields stay the main ones.
"""

import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
INDEX = ROOT / "registry/mosio/registry.json"
LOCALE = ROOT / "registry/locales/id.json"

TITLE_MAX = 26
DESCRIPTION_MAX = 170
# the gallery's filters (Cloud's recipe_search TAGS, the dashboard's and the chat card's RECIPE_TAGS)
TAGS = {"trending", "promo", "produk", "konten", "cerita", "edukasi", "data", "berita", "tipografi", "teknologi", "ilustrasi", "retro"}


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def dump(path, obj):
    raw = path.read_text(encoding="utf-8")
    path.write_text(json.dumps(obj, indent=2, ensure_ascii=False) + ("\n" if raw.endswith("\n") else ""), encoding="utf-8")


def item_sha(files):
    h = hashlib.sha256()
    for f in sorted(files, key=lambda f: f["path"].encode()):
        h.update(f["path"].encode() + b"\0" + f["content"].encode() + b"\0")
    return h.hexdigest()


def recipes(index):
    return [i for i in index["items"] if i.get("type") == "mosio:recipe"]


def merged(index, copy):
    """The index with each recipe's `locales.id` set from `copy` (and dropped where `copy` has none)."""
    out = json.loads(json.dumps(index))
    for i in recipes(out):
        c = copy.get(i["name"])
        if c:
            i["locales"] = {"id": {"title": c["title"], "description": c["description"]}}
        else:
            i.pop("locales", None)
    return out


def problems(index, copy, verify_items=True):
    out = []
    names = [i["name"] for i in recipes(index)]
    for n in names:
        if n not in copy:
            out.append(f"{n}: no Indonesian copy")
    for n in copy:
        if n not in names:
            out.append(f"{n}: Indonesian copy for a recipe the index does not have")
    for n, c in copy.items():
        title, desc = c.get("title", ""), c.get("description", "")
        if not title or len(title) > TITLE_MAX:
            out.append(f"{n}: Indonesian title {len(title)} characters (1 to {TITLE_MAX})")
        if not desc or len(desc) > DESCRIPTION_MAX:
            out.append(f"{n}: Indonesian description {len(desc)} characters (1 to {DESCRIPTION_MAX})")
    for i in recipes(index):
        if len(i["description"]) > DESCRIPTION_MAX:
            out.append(f"{i['name']}: English description {len(i['description'])} characters (at most {DESCRIPTION_MAX})")
        stray = [t for t in i["tags"] if t not in TAGS]
        if stray:
            out.append(f"{i['name']}: tags outside the gallery set: {stray}")
    if merged(index, copy) != index:
        out.append("registry.json is not in step with registry/locales/id.json: run `write`")
    if verify_items:
        for n in names:
            d = load(INDEX.parent / f"{n}.json")
            if item_sha(d["files"]) != d.get("sha256"):
                out.append(f"{n}: item sha256 does not match its files")
    return out


def main(argv):
    if len(argv) != 2 or argv[1] not in ("write", "check"):
        print(__doc__)
        return 2
    index, copy = load(INDEX), load(LOCALE)
    if argv[1] == "write":
        dump(INDEX, merged(index, copy))
        index = load(INDEX)
    found = problems(index, copy)
    for p in found:
        print(p)
    print(f"{len(recipes(index))} recipes, {len(copy)} with Indonesian copy, {len(found)} problems")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
