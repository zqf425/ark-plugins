"""Read release artifacts as bounded data. This module never runs plugin code."""
import io
import json
import re
import stat
import struct
import zipfile
import zlib

KIB = 1024
MIB = KIB * KIB
SLUG = r"[a-z0-9-]{1,64}"
DEVICE = re.compile(r"(?:con|prn|aux|nul|com[0-9]|lpt[0-9])", re.ASCII | re.IGNORECASE)
RESERVED = {".disabled", ".ark-package-files.json", ".ark-packages", ".ark-previews",
            "provision-state.json", "provision-state.json.tmp",
            "memories", "memories.index", "memories.index.tmp"}
PERMISSIONS = {"agent.run", "network.readPublicSources", "storage.private", "files.export",
               "clipboard.write", "code.session"}
CODE_ROLES = ("spec", "context", "design", "implement", "review", "fix")
RESERVED_RUNS = {"ssh", "gnupg", "aws", "azure", "kube", "docker", "config", "local", "cache", "cargo",
                 "rustup", "npm", "svn", "hg", "idea", "vscode", "codex", "claude", "cursor", "agents", "worktrees"}


def check(condition, reason):
    if not condition:
        raise ValueError(reason)


def regular(path, directory=False):
    info = path.lstat()
    expected = stat.S_ISDIR if directory else stat.S_ISREG
    check(expected(info.st_mode) and not getattr(info, "st_reparse_tag", 0), f"invalid file type: {path}")
    return info


def read(path, limit=256*KIB):
    size = regular(path).st_size
    check(0 < size <= limit, f"file missing content or too large: {path}")
    with path.open("rb") as handle:
        data = handle.read(limit + 1)
    check(len(data) == size, f"file changed during validation: {path}")
    return data


def text(data):
    value = data.decode("utf-8")
    check(value.strip() and not value.startswith("\ufeff") and "\x00" not in value, "expected UTF-8 without BOM")
    return value


def unique_object(pairs):
    value = dict(pairs)
    check(len(value) == len(pairs), "duplicate JSON field")
    return value


def obj(data):
    value = json.loads(text(data), object_pairs_hook=unique_object)
    check(isinstance(value, dict), "JSON object required")
    return value


def version(value):
    match = re.fullmatch(r"(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)(?:-([A-Za-z0-9.-]+))?", value, re.ASCII)
    check(match and len(value) <= 64, "invalid version")
    major, minor, patch, pre = match.groups()
    numbers = tuple(map(int, (major, minor, patch)))
    check(max(numbers) < 2**64, "version outside range")
    tail = []
    if pre is not None:
        for part in pre.split("."):
            check(part and (not part.isdigit() or str(int(part)) == part), "invalid prerelease")
            tail.append((0, int(part)) if part.isdigit() else (1, part))
    return (*numbers, pre is None, tail)


def label(value, limit=80):
    check(isinstance(value, str) and value == value.strip() and 0 < len(value) <= limit
          and value.isprintable(), f"invalid text (maximum {limit} characters)")
    return value


def path_name(value, suffix):
    check(isinstance(value, str) and len(value) <= 256 and value.endswith(suffix),
          f"expected a {suffix} asset")
    parts = value.split("/")
    check(len(parts) <= 24 and parts[0].lower() not in RESERVED, "reserved or too deep resource path")
    for part in parts:
        check(re.fullmatch(r"[A-Za-z0-9_-][A-Za-z0-9_.-]*", part) and not part.endswith(".")
              and len(part) <= 255 and not DEVICE.fullmatch(part.split(".")[0]),
              f"invalid resource path {value!r}")


def local_id(value):
    check(re.fullmatch(r"[a-zA-Z0-9_.-]{1,160}", value) and ".." not in value and value != ".",
          "invalid local id")


def code_files(manifest):
    """Return only the declared, host-bounded Code resources, never arbitrary input paths."""
    code = manifest.get("code")
    check(isinstance(code, dict) and set(code) == {"skill", "roles", "max_fixes", "run_directory"},
          "missing or unexpected Code session fields")
    check(manifest.get("permissions") == ["code.session"] and "agent" not in manifest
          and len(manifest["ui"]["pages"]) == 1, "Code sessions need an exclusive page and permission")
    check(type(code["max_fixes"]) is int and 0 <= code["max_fixes"] <= 3,
          "Code sessions allow at most three fix attempts")
    skill = code["skill"]
    check(isinstance(skill, str), "invalid Code skill")
    match = re.fullmatch(r"skills/([a-z0-9][a-z0-9_-]{0,63})/SKILL\.md", skill)
    check(match, "invalid Code skill path")
    slug = match[1]
    folder = code["run_directory"]
    run = isinstance(folder, str) and re.fullmatch(r"\.([a-z0-9][a-z0-9_-]{0,63})/runs", folder)
    check(run and not run[1].startswith(("git", "ark", "env"))
          and run[1] not in RESERVED_RUNS, "invalid Code run directory")
    roles = {key: f"skills/{slug}/agents/{key}.md" for key in CODE_ROLES}
    check(code["roles"] == roles, "Code role files must match the skill and stage")
    paths = {path: 8*KIB for path in (skill, *roles.values())}
    for path in paths:
        path_name(path, ".md")
    return paths


def assets(manifest, registry):
    allowed = {"id", "version", "kind", "capabilities", "permissions", "ui", "agent", "code"}
    check(manifest.keys() <= allowed, "unreviewed manifest section")
    pid = manifest["id"]
    check(re.fullmatch(r"[a-z0-9_-][a-z0-9._-]{0,127}", pid)
          and ".." not in pid and not pid.endswith(".") and not DEVICE.fullmatch(pid.split(".")[0])
          and not pid.startswith("ark.builtin.") and pid != "ark.memory.core", "invalid plugin id")
    check(manifest["kind"] == "ui_page" and manifest["capabilities"] == ["ui_page"],
          "only UI applications are accepted")
    version(manifest["version"])
    permissions = manifest.get("permissions", [])
    check(isinstance(permissions, list) and len(set(permissions)) == len(permissions)
          and set(permissions) <= PERMISSIONS, "unknown or duplicate permissions")
    pages = manifest["ui"]["pages"]
    check(set(manifest["ui"]) == {"pages"} and isinstance(pages, list)
          and 1 <= len(pages) <= 8, "expected 1 to 8 pages")
    paths = {"plugin.json": 256*KIB}
    if "code" in manifest or "code.session" in permissions:
        paths.update(code_files(manifest))
    html_bytes = []
    for page in pages:
        check(page.keys() <= {"id", "route", "title", "title_en", "placement", "icon", "bundle", "required_caps"},
              "unknown page field")
        check(page["id"].startswith(pid + ".") and page["route"].startswith("/apps/"), "invalid page namespace")
        local_id(page["id"])
        local_id(page["route"][6:])
        label(page["title"])
        if "title_en" in page:
            label(page["title_en"])
        check(page.get("placement", "primary_nav") in {"primary_nav", "secondary_nav", "settings", "hidden"},
              "invalid page placement")
        for key in ("id", "route"):
            check(page[key] not in registry, "duplicate page id or route")
            registry.add(page[key])
        path_name(page["bundle"], ".html")
        paths[page["bundle"]] = 2*MIB
        html_bytes.append(page["bundle"])
    if "agent" in manifest:
        actions = manifest["agent"]["actions"]
        check("agent.run" in permissions and set(manifest["agent"]) == {"actions"} and
              isinstance(actions, list) and 1 <= len(actions) <= 16, "invalid agent actions or missing agent.run")
        ids = set()
        for action in actions:
            local_id(action["id"])
            check(action["id"] not in ids and action.keys() <= {"id", "tools", "prompt"}
                  and action.get("tools", []) in ([], ["web_search"]), "duplicate or unsupported action")
            ids.add(action["id"])
            path_name(action["prompt"], ".md")
            paths[action["prompt"]] = 8*KIB - 64
    return paths, html_bytes


def has_source_file(code):
    directories = [code]
    while directories:
        folder = directories.pop()
        regular(folder, directory=True)
        for item in folder.iterdir():
            if item.name.startswith("."):
                continue
            info = item.lstat()
            if getattr(info, "st_reparse_tag", 0):
                continue
            if stat.S_ISREG(info.st_mode) and info.st_size:
                return True
            if stat.S_ISDIR(info.st_mode):
                directories.append(item)
    return False


def verify_source(source, name, content, limit):
    # Resource names already passed path_name. Check each component before
    # reading it so PR data cannot redirect a read outside the source tree.
    path = source
    for part in name.split("/")[:-1]:
        path /= part
        if not path.exists():
            break
        regular(path, directory=True)
    asset = source / name
    if name.endswith(".html") and not asset.exists():
        # Bundled HTML is generated. Its editable inputs live in src/.
        # CI never invokes a contributor's toolchain to check them.
        code = source / "src"
        check(code.is_dir(), "missing page source or src directory")
        check(has_source_file(code), "empty source directory")
        return
    check(read(asset, limit) == content, f"source differs from package: {name}")


def archive(data, manifest_bytes, resources, source=None):
    paths, pages = resources
    # No extraction, dynamic loading or execution. The allowlist comes from
    # normalized manifest asset paths, never filenames in the archive.
    seen = set()
    total = html = 0
    with zipfile.ZipFile(io.BytesIO(data)) as bundle:
        check(0 < len(bundle.infolist()) <= 1024, "invalid ZIP entry count")
        for info in bundle.infolist():
            name = info.filename
            check(name == info.orig_filename and name in paths and name.casefold() not in seen,
                  f"unexpected or duplicate ZIP member: {name!r}")
            seen.add(name.casefold())
            check(stat.S_IFMT(info.external_attr >> 16) in (0, stat.S_IFREG)
                  and not (info.flag_bits & 1) and not (info.external_attr & 0x410)
                  and info.compress_type in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED),
                  "unsupported ZIP member type")
            total += info.file_size
            check(0 < info.file_size <= paths[name] and total <= 32*MIB, "invalid uncompressed size")
            content = bundle.read(info)
            check(len(content) == info.file_size, "truncated file")
            if name == "plugin.json":
                check(content == manifest_bytes, "manifest differs from package")
            else:
                text(content)
                if source is not None:
                    verify_source(source, name, content, paths[name])
            if name.endswith(".html"):
                html += len(content)*pages.count(name)
        check(len(seen) == len(paths) and html <= 4*MIB, "missing resource or HTML budget exceeded")


def png(path, icon=False):
    data = read(path, 2*MIB)
    check(data.startswith(b"\x89PNG\r\n\x1a\n"), f"invalid PNG signature: {path.name}")
    pos, stream, ended = 8, bytearray(), False
    while pos < len(data):
        length, kind = struct.unpack_from(">I4s", data, pos)
        check(pos + 12 + length <= len(data), "truncated PNG chunk")
        chunk = data[pos+8:pos+8+length]
        crc, = struct.unpack_from(">I", data, pos+8+length)
        check(zlib.crc32(kind + chunk) == crc, "invalid PNG checksum")
        if pos == 8:
            check(kind == b"IHDR", "expected PNG header")
            w, h, depth, color, comp, filt, interlace = struct.unpack(">IIBBBBB", chunk)
            check(0 < w <= 4096 and 0 < h <= 4096 and (not icon or w == h), "invalid PNG dimensions")
            check(depth == 8 and color in (2, 6) and comp == filt == interlace == 0,
                  "use a non-interlaced RGB or RGBA PNG (8 bits per channel)")
        elif kind == b"IDAT":
            stream.extend(chunk)
        elif kind == b"IEND":
            check(length == 0 and pos + 12 == len(data), "invalid PNG end")
            ended = True
        else:
            check(kind[0] & 32 or kind == b"PLTE", "invalid PNG chunk")
        pos += 12 + length
    check(ended and stream, "incomplete PNG")
    stride = 1 + w*(3 if color == 2 else 4)
    decoder = zlib.decompressobj()
    pixels = decoder.decompress(stream, h*stride + 1)
    check(decoder.eof and not decoder.unused_data and len(pixels) == h*stride
          and max(pixels[::stride]) <= 4, "invalid PNG pixels")
