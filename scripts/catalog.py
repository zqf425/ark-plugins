"""Validate all listings and optionally refresh the ark plugin index."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import sys
import zipfile
import zlib
import struct

# -I ignores PYTHONPATH and the current directory, including pull request files.
SCRIPTS = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPTS))
from validate import MIB, SLUG, archive, assets, check, label, obj, png, read, regular, text, version


def listing(directory, registry, *, baseline=False):
    slug = directory.name
    check(re.fullmatch(SLUG, slug), "invalid plugin directory name")
    regular(directory, directory=True)
    names = {p.name for p in directory.iterdir()}
    check(names <= {"listing.json", "plugin.json", "package.zip", "README.md",
                    "CHANGELOG.md", "icon.png", "screenshots", "source"}, "unexpected files in listing")
    meta = obj(read(directory / "listing.json"))
    check(set(meta) == {"name", "author", "category", "tags", "description", "min_ark_version"},
          "invalid listing fields")
    version(meta["min_ark_version"])
    label(meta["author"])
    label(meta["name"])
    label(meta["category"], 32)
    label(meta["description"], 256)
    tags = meta["tags"]
    check(isinstance(tags, list) and len(set(tags)) == len(tags) <= 12, "invalid tags")
    for tag in tags:
        label(tag, 32)
    manifest_bytes = read(directory / "plugin.json")
    manifest = obj(manifest_bytes)
    check(manifest["id"] not in registry, "duplicate plugin id")
    registry.add(manifest["id"])
    paths = assets(manifest, registry)
    if "code" in manifest:
        check(version(meta["min_ark_version"]) >= version("0.4.9"), "Code sessions require ark 0.4.9 or later")
    data = read(directory / "package.zip", 16*MIB)
    source = directory / "source"
    # A trusted comparison checkout can predate the addition of source trees.
    if baseline and "source" not in names:
        source = None
    else:
        check("source" in names, "missing source directory")
        regular(source, directory=True)
        check(read(source / "plugin.json") == manifest_bytes, "source manifest differs from listing")
    archive(data, manifest_bytes, paths, source)
    result = dict(id=manifest["id"], name=meta.pop("name"), version=manifest["version"],
                  **meta, directory="plugins/" + slug)
    if "icon.png" in names:
        png(directory / "icon.png", icon=True)
        result["icon"] = "icon.png"
    result["readme"] = "README.md"
    if "CHANGELOG.md" in names:
        text(read(directory / "CHANGELOG.md"))
        result["changelog"] = "CHANGELOG.md"
    images = []
    if "screenshots" in names:
        folder = directory / "screenshots"
        regular(folder, directory=True)
        for path in sorted(folder.iterdir()):
            check(re.fullmatch(SLUG + r"\.png", path.name) and len(images) < 8, "invalid screenshot list")
            png(path)
            images.append("screenshots/" + path.name)
    body = text(read(directory / "README.md"))
    for image in re.findall(r"!\[[^\]\n]*\]\(([^)\n]*)\)", body):
        check(image in images or image == result.get("icon"), "README image is not a local asset")
    result.update(screenshots=images, package="package.zip", sha256=hashlib.sha256(data).hexdigest(),
                  permissions=manifest.get("permissions", []))
    return result


def source_revision(root, override=None):
    revision = override
    if revision is None:
        index = root / "catalog.json"
        check(index.exists(), "no catalog yet; pass --revision with the source commit")
        revision = obj(read(index, 2*MIB)).get("revision")
    check(isinstance(revision, str) and re.fullmatch(r"[0-9a-f]{40}", revision),
          "revision must be the 40 lowercase hex characters of the source commit")
    return revision


def generate(root, revision=None, *, baseline=False):
    revision = source_revision(root, revision)
    folder = root / "plugins"
    regular(folder, directory=True)
    registry, rows = set(), []
    for directory in sorted(folder.iterdir()):
        check(len(rows) < 1000, "catalog exceeds 1000 plugins")
        try:
            rows.append(listing(directory, registry, baseline=baseline))
        except (ValueError, KeyError, TypeError, OSError, AttributeError,
                struct.error, zlib.error, zipfile.BadZipFile) as error:
            raise ValueError(f"{directory.name!r}: {error}") from error
    check(rows, "empty catalog")
    rows.sort(key=lambda row: row["id"])
    return {"schema_version": 1, "revision": revision, "plugins": rows}


def compare(current, previous):
    by_id = {row["id"]: row for row in previous["plugins"]}
    by_dir = {row["directory"]: row["id"] for row in previous["plugins"]}
    for row in current["plugins"]:
        pid = row["id"]
        check(by_dir.get(row["directory"], pid) == pid, "existing directory changed plugin id")
        if pid in by_id:
            old = by_id[pid]
            check(old["directory"] == row["directory"], "plugin directory must remain stable")
            if old["sha256"] != row["sha256"]:
                check(version(row["version"]) > version(old["version"]),
                      f"{pid}: changed package requires a higher version")


def encode(catalog):
    return (json.dumps(catalog, ensure_ascii=False, indent=2) + "\n").encode("utf-8")


def run(root, base=None, write=False, revision=None):
    regular(root, directory=True)
    index = root / "catalog.json"
    current = generate(root, revision)
    expected = encode(current)
    check(len(expected) <= 2*MIB, "catalog exceeds 2 MiB")
    if base is not None:
        previous = generate(base, baseline=True)
        # Only the publish workflow may advance the commit. The candidate
        # checkout must not select a different source tree from the PR.
        check(current["revision"] == previous["revision"], "PR cannot change the catalog revision")
        compare(current, previous)
    if write:
        # Never write through a symlink left in the repository.
        if index.exists() or index.is_symlink():
            regular(index)
        index.write_bytes(expected)
    else:
        found = read(index, 2*MIB)
        # A submitted catalog may be up to date or left untouched for main.
        unchanged = base is not None and found == read(base / "catalog.json", 2*MIB)
        check(found == expected or unchanged, "catalog.json differs from generated index")
    print(f"Validated {len(current['plugins'])} plugins.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=SCRIPTS.parent)
    parser.add_argument("--base", type=Path, help="compare with a trusted base checkout")
    parser.add_argument("--write", action="store_true", help="write catalog.json after validation")
    parser.add_argument("--revision", help="source commit (40 lowercase hexadecimal characters)")
    args = parser.parse_args()
    try:
        run(args.root, args.base, args.write, args.revision)
    except (ValueError, OSError) as exc:
        sys.exit(f"Catalog validation failed: {exc}")
