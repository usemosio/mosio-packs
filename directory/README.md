# Community registry directory

A list of third-party Mosio registries, added by pull request. A registry is a set of static files on your own https host: recipes, guides, scenes and fonts, addressed as `@namespace/name`. Listing yours here makes it findable, and lets the engine resolve `@namespace` without any local setup.

The list is `directory/registries.json`, checked by [`schema.json`](schema.json) and by CI. The merged item index is built from it every day.

## List your registry

1. **Build it.** Keep the source in git, then `mosio registry build` writes `registry.json` and one `<name>.json` per item. See the registry guide in the engine docs ("Publish your own registry").
2. **Host it on https.** Any static host works (GitHub Pages, Cloudflare Pages, an object store). The folder must hold `registry.json` and the item files.
3. **Validate it.** `mosio registry validate https://your.host/r --json` must exit 0.
4. **Open a pull request** that adds one entry to `directory/registries.json`:

```json
{
  "$schema": "https://raw.githubusercontent.com/usemosio/mosio-packs/main/directory/schema.json",
  "registries": {
    "@sekolahku": {
      "url": "https://sekolahku.example/r",
      "homepage": "https://sekolahku.example",
      "author": "Sekolahku",
      "description": "Short lessons in Indonesian.",
      "license": "CC-BY-4.0",
      "added": "2026-01-15",
      "revoked": null
    }
  }
}
```

| Field | Meaning |
|---|---|
| key | Your namespace. Must match `name` in your `registry.json` (without the `@`) |
| `url` | The https folder with `registry.json`. Works as-is as a value in `~/.mosio/registries.json` |
| `homepage` | A public page about the registry |
| `author` | Who is responsible for it |
| `description` | One or two sentences (up to 300 characters) |
| `license` | SPDX id of the registry's default licence |
| `added` | Date of the pull request, `YYYY-MM-DD` |
| `revoked` | `null`, or `{ "reason": "...", "date": "YYYY-MM-DD" }` |

Add one registry per pull request, and keep the keys in alphabetical order.

## Rules

- The namespace is unique, lowercase, `@` followed by letters, digits and dashes (up to 32 characters). `@mosio`, `@gfonts`, `@local`, `@official` and `@admin` are reserved, and so are `@root`, `@system`, `@registry`, `@registries` and `@support`.
- `url` and `homepage` are https. No query string, no credentials, no two entries with the same URL.
- Licences are OSI-approved, CC0, CC-BY or CC-BY-SA; fonts may also use OFL-1.1. Non-commercial (NC) and no-derivatives (ND) licences are rejected. Every item names its licence and its author.
- Items are data only: text, JSON, HTML scenes and font files. Nothing in an item is executed by the engine, and scenes may not load anything over the network.
- Keep the registry reachable. A registry that stays unreadable can be revoked.

## What CI does

- On every pull request touching `directory/`: runs `scripts/directory_check.py` (shape, reserved names, namespace format, https, duplicate URLs, dates, `revoked`), then `mosio registry validate` on each added or changed registry.
- Daily: validates every listed registry and builds `out/r/index.json`, the merge of all items (namespace, name, type, title, description, author, licence, URL of the item JSON, registry homepage) with `out/r/registries.json`. `@mosio` items are not in it. A registry that cannot be read is skipped, so one broken host never blocks the rest.

Run the checks locally with Python 3 (standard library only):

```sh
python3 -I scripts/directory_check.py
python3 -I -m unittest discover -s tests
```

## Revocation

A registry that breaks the rules (licence, harmful or deceptive content, impersonation, abandoned) is revoked by a pull request that sets `revoked` to `{ "reason": "...", "date": "YYYY-MM-DD" }`. The entry stays in the file: clients read the list, see the revocation and refuse the namespace. The index builder skips revoked registries. A registry can be reinstated by a pull request that sets `revoked` back to `null`.

To ask for a revocation, or to flag a single item, use the **Report a registry or item** issue form: namespace, item, reason and evidence.
