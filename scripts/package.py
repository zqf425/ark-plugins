"""Build a deterministic ZIP from an already built, trusted ark UI application."""
import argparse
import io
import json
from pathlib import Path
import re
import zipfile

from validate import code_files

ROOT = Path(__file__).resolve().parents[1]


def package(source, destination):
    manifest = json.loads((source / "plugin.json").read_text(encoding="utf-8"))
    paths = {"plugin.json"}
    if "code" in manifest or "code.session" in manifest.get("permissions", []):
        paths.update(code_files(manifest))
    paths.update(page["bundle"] for page in manifest["ui"]["pages"])
    paths.update(action["prompt"] for action in manifest.get("agent", {}).get("actions", []))
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", allowZip64=False) as archive:
        for name in sorted(paths):
            if not re.fullmatch(r"[a-zA-Z0-9._-]+(?:/[a-zA-Z0-9._-]+)*", name):
                raise ValueError(f"invalid resource name {name!r}")
            path = source
            for component in name.split("/"):
                path /= component
                if component in {".", ".."} or path.is_symlink():
                    raise ValueError(f"invalid component in {name!r}")
            if not path.resolve().is_relative_to(source.resolve()):
                raise ValueError("resource escapes source")
            data = path.read_text(encoding="utf-8").encode("utf-8")
            if name == "plugin.json":
                manifest_bytes = data
            info = zipfile.ZipInfo(name, (2020, 1, 1, 0, 0, 0))
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            archive.writestr(info, data, compress_type=zipfile.ZIP_DEFLATED, compresslevel=9)
    destination.mkdir(exist_ok=True, parents=True)
    (destination / "package.zip").write_bytes(buffer.getvalue())
    (destination / "plugin.json").write_bytes(manifest_bytes)
    print(f"{manifest['id']} {manifest['version']}: {len(paths)} files, {len(buffer.getvalue())} bytes")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("slug", type=str)
    parser.add_argument("source", type=Path)
    args = parser.parse_args()
    if not re.fullmatch("[a-z0-9]+(-[a-z0-9]+)*", args.slug):
        parser.error("use a lowercase slug")
    package(args.source, ROOT / "plugins" / args.slug)
