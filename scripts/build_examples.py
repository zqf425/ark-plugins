"""Rebuild or verify the bundled apps. Run only on a trusted checkout."""
import argparse
from pathlib import Path
import re
import shutil
import subprocess
from tempfile import TemporaryDirectory
import zipfile

from package import package, ROOT


def put(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")


def brief(examples, stage):
    guide = (examples / "README.md").read_text(encoding="utf-8")
    for name in ("plugin.json", "ui/index.html", "prompts/summarize.md"):
        found = re.search(r"^### \x60" + re.escape(name) + r"\x60\s+\x60{3}\w+\n(.*?)^\x60{3}$",
                          guide, re.MULTILINE | re.DOTALL)
        if not found:
            raise ValueError(f"brief-lab sample not found: {name}")
        put(stage / name, found[1])
    return stage


def build_vpn(source, stage, offline):
    for name in ("plugin.json", "package.json", "package-lock.json", "build.mjs", "src", "prompts"):
        item = source / name
        for path in (item.rglob("*") if item.is_dir() else [item]):
            if path.is_file():
                put(stage / path.relative_to(source), path.read_text(encoding="utf-8"))
    npm = shutil.which("npm.cmd") or shutil.which("npm")
    if not npm:
        raise RuntimeError("npm is required to build free-vpn")
    flags = ["--include=dev", "--include=optional"]
    if offline:
        flags.append("--offline")
    subprocess.run([npm, "ci", "--ignore-scripts", "--no-audit", "--no-fund", *flags], cwd=stage, check=True)
    subprocess.run([npm, "run", "build"], cwd=stage, check=True)
    return stage / "dist"


def verify(rebuilt, release):
    # Different zlib versions may encode the same files differently.
    with zipfile.ZipFile(rebuilt / "package.zip") as a, zipfile.ZipFile(release / "package.zip") as b:
        if sorted(a.namelist()) != sorted(b.namelist()):
            raise ValueError(f"{release.name}: package contents differ")
        for name in a.namelist():
            if a.read(name) != b.read(name):
                raise ValueError(f"{release.name}: released {name} differs from source build")
    if (rebuilt / "plugin.json").read_bytes() != (release / "plugin.json").read_bytes():
        raise ValueError(f"{release.name}: published manifest differs from source build")
    print(f"Verified {release.name}")


def build(args, tmp):
    plugins = ROOT / "plugins"
    if args.ark:
        # Preserve the original command for comparing a historical ark checkout.
        examples = args.ark.resolve(strict=True) / "examples/plugins"
        draft = brief(examples, tmp / "draft")
        news = examples / "news"
        vpn = examples / "free-vpn"
    else:
        draft = plugins / "brief-lab/source"
        news = plugins / "news/source"
        vpn = plugins / "free-vpn/source"
    sources = {"brief-lab": draft, "news": news, "free-vpn": build_vpn(vpn, tmp / "vpn", args.offline)}
    # The Code workflow is maintained in this repository only.
    sources["ai-flow"] = plugins / "ai-flow/source"
    for slug, source in sources.items():
        release = plugins / slug
        if args.check:
            package(source, tmp / slug)
            verify(tmp / slug, release)
        else:
            package(source, release)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ark", nargs="?", type=Path, help="optional external ark checkout instead of local sources")
    parser.add_argument("--offline", action="store_true", help="use an existing npm cache")
    parser.add_argument("--check", action="store_true", help="compare published files without overwriting them")
    with TemporaryDirectory(dir=ROOT, prefix=".build-") as tmp:
        build(parser.parse_args(), Path(tmp))
