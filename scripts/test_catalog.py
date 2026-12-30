"""Offline checks. Only locally generated inert fixtures are packaged."""
import json
import shutil
import stat
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from catalog import SCRIPTS, compare, encode, generate, run
from package import package


def save(path, obj):
    path.write_text(json.dumps(obj), encoding="utf-8", newline="\n")


class Cases(unittest.TestCase):
    def setUp(self):
        sandbox = TemporaryDirectory(dir=SCRIPTS.parent, prefix=".tests-")
        self.addCleanup(sandbox.cleanup)
        self.root = Path(sandbox.name)
        self.app = self.root / "plugins/demo"
        self.src = self.app / "source"
        self.src.mkdir(parents=True)
        self.manifest = dict(id="demo.app", version="1.0.0", kind="ui_page", capabilities=["ui_page"],
                             ui={"pages": [dict(id="demo.app.home", title="Demo", route="/apps/demo",
                                                bundle="index.html")]})
        save(self.app / "listing.json", dict(name="Demo", author="Example", description="Fixture",
                                           category="Test", tags=[], min_ark_version="0.4.8"))
        (self.app / "README.md").write_text("Demo", encoding="utf-8")
        (self.src / "index.html").write_text("<h1>Demo</h1>", encoding="utf-8")
        self.pack()
        self.revision = "ab" * 20
        self.previous = generate(self.root, self.revision)
        (self.root / "catalog.json").write_bytes(encode(self.previous))

    def pack(self):
        save(self.src / "plugin.json", self.manifest)
        package(self.src, self.app)

    def test_source_directory_is_required(self):
        self.src.rename(self.root / "unpublished")
        with self.assertRaisesRegex(ValueError, "source"):
            generate(self.root)

    def code_app(self):
        listing = self.app / "listing.json"
        save(listing, dict(json.loads(listing.read_bytes()), min_ark_version="0.4.9"))
        self.manifest["permissions"] = ["code.session"]
        folder = "skills/demo"
        roles = {role: f"{folder}/agents/{role}.md"
                 for role in ("spec", "context", "design", "implement", "review", "fix")}
        code = dict(skill=f"{folder}/SKILL.md", roles=roles, max_fixes=3, run_directory=".demo/runs")
        self.manifest["code"] = code
        for path in (code["skill"], *roles.values()):
            output = self.src / path
            output.parent.mkdir(parents=True, exist_ok=True)
            output.write_bytes(b"Read the current task only.\n")
        return code

    def test_code_session_includes_only_declared_files_and_matches_source(self):
        code = self.code_app()
        (self.src / "extra.md").write_bytes(b"private")
        self.pack()
        with zipfile.ZipFile(self.app / "package.zip") as bundle:
            self.assertEqual(set(bundle.namelist()),
                             {"plugin.json", "index.html", code["skill"], *code["roles"].values()})
        self.assertEqual(generate(self.root)["plugins"][0]["permissions"], ["code.session"])
        (self.src / code["roles"]["review"]).write_bytes(b"changed")
        with self.assertRaisesRegex(ValueError, "source differs"):
            generate(self.root)

    def test_code_session_rejects_invalid_limits_paths_and_roles(self):
        from validate import assets
        for changes in ({"max_fixes": 4}, {"max_fixes": -1}, {"max_fixes": True}, {"max_fixes": 2.0},
                        {"run_directory": "../runs"}, {"run_directory": ".other/records"},
                        {"skill": "secrets.md"}, {"roles": {}}, {"other": True}):
            self.code_app().update(changes)
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                assets(self.manifest, set())
        for role, path in (("fix", "skills/demo/agents/spec.md"), ("other", "skills/demo/agents/other.md"),
                           ("spec", "../spec.md"), ("design", "skills/else/agents/design.md")):
            self.code_app()["roles"][role] = path
            with self.subTest(path=path), self.assertRaises(ValueError):
                assets(self.manifest, set())

    def test_code_session_cannot_be_combined_with_other_capabilities(self):
        from validate import assets
        self.code_app()
        for changes in ({"permissions": []}, {"permissions": ["agent.run", "code.session"]},
                        {"code": None}, {"agent": {"actions": []}},
                        {"ui": {"pages": self.manifest["ui"]["pages"] * 2}},
                        {"tools": []}, {"provision": {}}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                assets(dict(self.manifest, **changes), set())
        del self.manifest["code"]
        with self.assertRaises(ValueError):
            assets(self.manifest, set())

    def test_code_session_limits_apply_to_each_role(self):
        code = self.code_app()
        role = self.src / code["roles"]["fix"]
        role.write_bytes(b"x" * 8192)
        self.pack()
        generate(self.root)
        for bad in (b"x" * 8193, b" \n", b"broken\0file"):
            role.write_bytes(bad)
            self.pack()
            with self.assertRaises(ValueError):
                generate(self.root)
        role.unlink()
        with self.assertRaises(FileNotFoundError):
            self.pack()

    def test_code_area_and_client_version_are_safe(self):
        from validate import assets
        code = self.code_app()
        code["run_directory"] = ".demo-tickets/runs"
        assets(self.manifest, set())
        self.pack()
        listing = self.app / "listing.json"
        save(listing, dict(json.loads(listing.read_bytes()), min_ark_version="0.4.8"))
        with self.assertRaisesRegex(ValueError, "0.4.9"):
            generate(self.root)
        for slug in ("git", "ark-tools", "env", "gnupg", "local", "codex", "worktrees"):
            code["run_directory"] = f".{slug}/runs"
            with self.subTest(slug=slug), self.assertRaisesRegex(ValueError, "run directory"):
                assets(self.manifest, set())

    def test_source_manifest_must_match_the_publication(self):
        save(self.src / "plugin.json", dict(self.manifest, version="1.0.9"))
        with self.assertRaisesRegex(ValueError, "source manifest"):
            generate(self.root)

    def test_manifest_alone_is_not_source(self):
        (self.src / "index.html").unlink()
        with self.assertRaisesRegex(ValueError, "source"):
            generate(self.root)

    def test_unbuilt_page_changes_are_detected(self):
        (self.src / "index.html").write_text("new content", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "source differs"):
            generate(self.root)

    def test_generated_bundle_needs_editable_inputs_but_never_runs_them(self):
        (self.src / "index.html").unlink()
        code = self.src / "src"
        code.mkdir()
        with self.assertRaisesRegex(ValueError, "empty source"):
            generate(self.root)
        nested = code / "app"
        nested.mkdir()
        (nested / "page.js").touch()
        with self.assertRaisesRegex(ValueError, "empty source"):
            generate(self.root)
        (nested / "page.js").write_text("throw new Error('never run')", encoding="utf-8")
        self.assertEqual(generate(self.root), self.previous)

    def test_accepts_source_less_legacy_baseline_only(self):
        base = self.root / "base"
        shutil.copytree(self.root / "plugins", base / "plugins")
        shutil.copyfile(self.root / "catalog.json", base / "catalog.json")
        (base / "plugins/demo/source").rename(base / "old-source")
        run(self.root, base)
        with self.assertRaisesRegex(ValueError, "source"):
            generate(base)

    def test_no_optional_assets_or_permissions_required(self):
        row = self.previous["plugins"][0]
        self.assertEqual(row["permissions"], [])
        self.assertEqual(row["screenshots"], [])
        self.assertNotIn("icon", row)
        run(self.root)
        self.pack()
        self.assertEqual(generate(self.root), self.previous)

    def test_offline_regeneration_retains_revision_until_explicitly_replaced(self):
        index = self.root / "catalog.json"
        run(self.root, write=True)
        self.assertEqual(json.loads(index.read_text())["revision"], self.revision)
        newer = "01" * 20
        run(self.root, write=True, revision=newer)
        self.assertEqual(json.loads(index.read_text())["revision"], newer)
        run(self.root)
        with self.assertRaisesRegex(ValueError, "differs"):
            run(self.root, revision=self.revision)

    def test_missing_or_malformed_revision_never_published(self):
        index = self.root / "catalog.json"
        index.unlink()
        with self.assertRaisesRegex(ValueError, "revision"):
            run(self.root, write=True)
        for bad in ("A"*40, "1"*39, "a"*41, "g"*40, "main", ""):
            with self.assertRaisesRegex(ValueError, "revision"):
                run(self.root, write=True, revision=bad)
        self.assertFalse(index.exists())
        run(self.root, write=True, revision=self.revision)
        data = json.loads(index.read_text())
        data.pop("revision")
        save(index, data)
        with self.assertRaisesRegex(ValueError, "revision"):
            run(self.root)

    def test_submission_cannot_choose_a_different_commit(self):
        base = self.root / "trusted"
        shutil.copytree(self.root / "plugins", base / "plugins")
        shutil.copyfile(self.root / "catalog.json", base / "catalog.json")
        run(self.root, write=True, revision="fe" * 20)
        with self.assertRaisesRegex(ValueError, "revision"):
            run(self.root, base)

    def test_rejects_builtin_ids_and_device_names(self):
        for pid in ("ark.memory.core", "ark.builtin.sample", "com0", "aux.test"):
            self.manifest["id"] = pid
            self.manifest["ui"]["pages"][0]["id"] = pid + ".home"
            self.pack()
            with self.assertRaisesRegex(ValueError, "plugin id"):
                generate(self.root)

    def test_version_and_path_limits_match_host(self):
        self.manifest["version"] = "1.0.0-" + "x"*59
        self.pack()
        with self.assertRaisesRegex(ValueError, "version"):
            generate(self.root)
        self.manifest["version"] = "1.0.0"
        for name in ("memories/a.html", "Lpt0/a.html", "a/"*24 + "home.html"):
            self.manifest["ui"]["pages"][0]["bundle"] = name
            save(self.app / "plugin.json", self.manifest)
            with self.assertRaisesRegex(ValueError, "path"):
                generate(self.root)

    def test_checks_permissions_and_hash_in_index(self):
        for key, wrong in (("permissions", ["agent.run"]), ("sha256", "0"*64)):
            altered = generate(self.root)
            altered["plugins"][0][key] = wrong
            (self.root / "catalog.json").write_bytes(encode(altered))
            with self.assertRaisesRegex(ValueError, "differs"):
                run(self.root)

    def test_metadata_only_change_and_pending_publish(self):
        baseline = self.root / "base"
        shutil.copytree(self.root / "plugins", baseline / "plugins")
        shutil.copyfile(self.root / "catalog.json", baseline / "catalog.json")
        (self.app / "README.md").write_text("Updated", encoding="utf-8")
        run(self.root, baseline)
        self.manifest["version"] = "1.0.1"
        self.pack()
        run(self.root, baseline)
        run(self.root, write=True)
        run(self.root)

    def test_version_must_advance_for_new_bytes(self):
        (self.src / "index.html").write_text("different", encoding="utf-8")
        for value in ("1.0.0", "0.9.99", "1.0.0-rc.2"):
            self.manifest["version"] = value
            self.pack()
            with self.assertRaisesRegex(ValueError, "higher version"):
                compare(generate(self.root), self.previous)
        self.manifest["version"] = "1.0.10"
        self.pack()
        compare(generate(self.root), self.previous)

    def test_duplicate_id(self):
        shutil.copytree(self.app, self.app.parent / "another")
        with self.assertRaisesRegex(ValueError, "duplicate plugin id"):
            generate(self.root)

    def test_manifest_mismatch(self):
        self.manifest["permissions"] = ["storage.private"]
        save(self.app / "plugin.json", self.manifest)
        with self.assertRaisesRegex(ValueError, "manifest differs"):
            generate(self.root)

    def test_invalid_permissions(self):
        for values in (["agent.run", "agent.run"], ["shell.run"]):
            self.manifest["permissions"] = values
            self.pack()
            with self.assertRaisesRegex(ValueError, "permissions"):
                generate(self.root)

    def test_disallowed_agent_tools(self):
        (self.src / "run.md").write_text("fixture", encoding="utf-8")
        self.manifest["agent"] = {"actions": [dict(id="run", tools=["write"], prompt="run.md")]}
        self.pack()
        with self.assertRaisesRegex(ValueError, "missing agent.run"):
            generate(self.root)
        self.manifest["permissions"] = ["agent.run"]
        self.pack()
        with self.assertRaisesRegex(ValueError, "unsupported action"):
            generate(self.root)

    def test_extra_archive_entry_or_missing_asset(self):
        with zipfile.ZipFile(self.app / "package.zip", "a") as bundle:
            bundle.writestr("../unlisted", b"ignored")
        with self.assertRaisesRegex(ValueError, "unexpected"):
            generate(self.root)
        with zipfile.ZipFile(self.app / "package.zip", "w") as bundle:
            bundle.write(self.app / "plugin.json", "plugin.json")
        with self.assertRaisesRegex(ValueError, "missing resource"):
            generate(self.root)

    def test_rejects_symlink_in_zip(self):
        with zipfile.ZipFile(self.app / "package.zip", "w") as bundle:
            bundle.write(self.app / "plugin.json", "plugin.json")
            link = zipfile.ZipInfo("index.html")
            link.external_attr = (stat.S_IFLNK | 0o777) << 16
            bundle.writestr(link, b"outside")
        with self.assertRaisesRegex(ValueError, "unsupported ZIP"):
            generate(self.root)

    def test_refuses_large_inflated_resources(self):
        (self.src / "index.html").write_bytes(b"x" * (2*1024**2 + 1))
        self.pack()
        with self.assertRaisesRegex(ValueError, "uncompressed"):
            generate(self.root)

    def test_refuses_invalid_png_or_stale_image_reference(self):
        (self.app / "icon.png").write_bytes(b"not an image")
        with self.assertRaisesRegex(ValueError, "PNG"):
            generate(self.root)
        (self.app / "icon.png").unlink()
        (self.app / "README.md").write_text("![view](screenshots/missing.png)", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "local asset"):
            generate(self.root)


if __name__ == "__main__":
    unittest.main(buffer=True)
