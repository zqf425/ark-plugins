"""Rebuild the three reference packages from a trusted local ark checkout."""
import argparse
from pathlib import Path
import re
import shutil
import subprocess
from tempfile import TemporaryDirectory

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
    package(stage, ROOT / "plugins/brief-lab")


def build_vpn(examples, stage, offline):
    source = examples / "free-vpn"
    for name in ("plugin.json", "package.json", "package-lock.json", "build.mjs", "src", "prompts"):
        item = source / name
        for path in (item.rglob("*") if item.is_dir() else [item]):
            if path.is_file():
                put(stage / path.relative_to(source), path.read_text(encoding="utf-8"))
    npm = shutil.which("npm.cmd") or shutil.which("npm")
    if not npm:
        raise RuntimeError("npm is required to build free-vpn")
    flags = ["--offline"] if offline else []
    subprocess.run([npm, "ci", "--ignore-scripts", "--no-audit", "--no-fund", *flags], cwd=stage, check=True)
    subprocess.run([npm, "run", "build"], cwd=stage, check=True)
    package(stage / "dist", ROOT / "plugins/free-vpn")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ark", type=Path, help="trusted ark source directory")
    parser.add_argument("--offline", action="store_true", help="use an existing npm cache")
    args = parser.parse_args()
    examples = args.ark.resolve(strict=True) / "examples/plugins"
    with TemporaryDirectory(dir=ROOT, prefix=".build-") as tmp:
        brief(examples, Path(tmp) / "brief-lab")
        package(examples / "news", ROOT / "plugins/news")
        build_vpn(examples, Path(tmp) / "free-vpn", args.offline)
