import json
import re
import subprocess
import sys
import unittest
from pathlib import Path

from helpers import PLUGIN

REPO_ROOT = PLUGIN.parent.parent
SKILLS_ROOT = REPO_ROOT / "skills"
PLUGIN_SKILLS_ROOT = PLUGIN / "skills"
CODEX_ALLOWED_FRONTMATTER = {"name", "description", "license", "allowed-tools", "metadata"}


class SkillsTest(unittest.TestCase):
    def _validate_skills_dir(self, root: Path, *, min_count: int = 11, strict_codex: bool = False) -> None:
        dirs = sorted(p for p in root.iterdir() if p.is_dir())
        self.assertGreaterEqual(len(dirs), min_count, f"expected >= {min_count} skills in {root}")
        for d in dirs:
            skill_md = d / "SKILL.md"
            self.assertTrue(skill_md.is_file(), f"missing SKILL.md in {d}")
            text = skill_md.read_text(encoding="utf-8")
            m = re.match(r"^---\n(.*?)\n---\n", text, re.S)
            self.assertIsNotNone(m, f"missing YAML frontmatter in {skill_md}")
            fm = m.group(1)
            name_m = re.search(r"^name:\s*(.+)$", fm, re.M)
            desc_m = re.search(r"^description:\s*(.+)$", fm, re.M)
            self.assertIsNotNone(name_m, f"missing name in {skill_md}")
            name = name_m.group(1).strip()
            self.assertEqual(name, d.name)
            self.assertRegex(d.name, r"^[a-z0-9-]{1,64}$")
            self.assertFalse(name.startswith("-") or name.endswith("-") or "--" in name, f"invalid hyphenation in {name}")
            self.assertIsNotNone(desc_m, f"missing description in {skill_md}")
            desc = desc_m.group(1).strip()
            self.assertLessEqual(len(desc), 1024)
            self.assertNotIn("<", desc, f"angle brackets disallowed in description of {skill_md}")
            self.assertNotIn(">", desc, f"angle brackets disallowed in description of {skill_md}")
            self.assertNotIn("mcp__plugin_pawn-forge_pawn__", text)
            if strict_codex:
                top_keys = {
                    line.split(":", 1)[0].strip()
                    for line in fm.splitlines()
                    if ":" in line and not line.startswith((" ", "\t"))
                }
                self.assertEqual(top_keys - CODEX_ALLOWED_FRONTMATTER, set(), f"unexpected Codex frontmatter keys in {skill_md}")

            openai_yaml = d / "agents" / "openai.yaml"
            self.assertTrue(openai_yaml.is_file(), f"missing agents/openai.yaml in {d}")
            yaml_text = openai_yaml.read_text(encoding="utf-8")
            display_m = re.search(r'^\s*display_name:\s*"([^"]+)"\s*$', yaml_text, re.M)
            short_m = re.search(r'^\s*short_description:\s*"([^"]+)"\s*$', yaml_text, re.M)
            prompt_m = re.search(r'^\s*default_prompt:\s*"([^"]+)"\s*$', yaml_text, re.M)
            self.assertIsNotNone(display_m, f"missing display_name in {openai_yaml}")
            self.assertIsNotNone(short_m, f"missing short_description in {openai_yaml}")
            self.assertGreaterEqual(len(short_m.group(1)), 25, f"short_description too short in {openai_yaml}")
            self.assertLessEqual(len(short_m.group(1)), 64, f"short_description too long in {openai_yaml}")
            self.assertIsNotNone(prompt_m, f"missing default_prompt in {openai_yaml}")
            self.assertIn(f"${d.name}", prompt_m.group(1), f"default_prompt must reference ${d.name} in {openai_yaml}")

            for link in re.findall(r"\[[^\]]+\]\(([^)#:]+\.(?:md|py))\)", text):
                self.assertTrue((d / link).exists(), f"broken link {link} in {skill_md}")
            if "scripts/pawnforge_exec.py" in text:
                self.assertTrue((d / "scripts" / "pawnforge_exec.py").is_file(), f"missing scripts/pawnforge_exec.py in {d}")

    def test_agensi_skill_frontmatter_and_links(self):
        self._validate_skills_dir(SKILLS_ROOT, strict_codex=True)

    def test_plugin_skill_frontmatter_and_links(self):
        self._validate_skills_dir(PLUGIN_SKILLS_ROOT)
        standards_md = (PLUGIN_SKILLS_ROOT / "pawn-standards" / "SKILL.md").read_text(encoding="utf-8")
        m = re.match(r"^---\n(.*?)\n---\n", standards_md, re.S)
        self.assertIsNotNone(m)
        fm = m.group(1)
        self.assertRegex(fm, re.compile(r"^user-invocable:\s*false\s*$", re.M))
        self.assertRegex(fm, re.compile(r"^paths:\s*.+$", re.M))

    def test_codex_plugin_and_marketplace_manifests(self):
        marketplace_path = REPO_ROOT / ".agents" / "plugins" / "marketplace.json"
        self.assertTrue(marketplace_path.is_file(), f"missing {marketplace_path}")
        marketplace = json.loads(marketplace_path.read_text(encoding="utf-8"))
        self.assertEqual(marketplace["name"], "pawn-forge")
        self.assertTrue(marketplace["plugins"])
        plugin_entry = marketplace["plugins"][0]
        self.assertEqual(plugin_entry["name"], "pawn-forge")
        plugin_dir = (REPO_ROOT / plugin_entry["source"]["path"]).resolve()
        self.assertEqual(plugin_dir, PLUGIN.resolve())

        codex_plugin_path = PLUGIN / ".codex-plugin" / "plugin.json"
        self.assertTrue(codex_plugin_path.is_file(), f"missing {codex_plugin_path}")
        codex_plugin = json.loads(codex_plugin_path.read_text(encoding="utf-8"))
        self.assertEqual(codex_plugin["name"], "pawn-forge")
        self.assertTrue((PLUGIN / codex_plugin["skills"]).is_dir())
        mcp_path = PLUGIN / codex_plugin["mcpServers"]
        self.assertTrue(mcp_path.is_file())
        mcp_cfg = json.loads(mcp_path.read_text(encoding="utf-8"))
        server_cfg = mcp_cfg["mcpServers"]["pawn-forge"]
        self.assertTrue((PLUGIN / server_cfg["args"][0]).is_file())

    def test_plugin_skills_in_sync(self):
        r = subprocess.run(
            [sys.executable, str(PLUGIN / "tools" / "sync_skills.py"), "--check"],
            capture_output=True,
            text=True,
            timeout=30,
        )
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)


if __name__ == "__main__":
    unittest.main()
