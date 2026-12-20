"""只在临时用户目录中验证受管文件。"""

import tempfile
import unittest
from pathlib import Path

import dotfiles as d


class Environment(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.home = Path(directory.name).resolve()
        self.files = d.render()
        self.before = {'.codex/AGENTS.md': b'', '.claude/CLAUDE.md': b'personal\r\n',
                       '.gemini/GEMINI.md': b'original', '.agents/skills/other/SKILL.md': b'unmanaged'}
        for key, content in self.before.items():
            path = self.home / key
            path.parent.mkdir(parents=True)
            path.write_bytes(content)

    def changes(self):
        return list(d.changes(self.home, self.files))

    def install(self):
        rows = self.changes()
        return d.apply(self.home, self.files, rows, d.fingerprint(self.home, rows))

    def test_sync_requires_initial_review(self):
        with self.assertRaisesRegex(ValueError, '尚无同步基线'):
            d.sync(self.home, self.files)
        self.assertEqual((self.home / '.claude/CLAUDE.md').read_bytes(), b'personal\r\n')
        self.assertFalse((self.home / d.STATE).exists())

    def test_sync_updates_only_changed_files_and_restores_baseline(self):
        first = self.install()
        key = '.gemini/GEMINI.md'
        updated = {**self.files, key: b'new rules'}
        snapshot = d.sync(self.home, updated)
        self.assertEqual((self.home / key).read_bytes(), updated[key])
        backups = self.home / '.agents/backups/agent-dotfiles'
        self.assertFalse((backups / snapshot / 'after/.claude/CLAUDE.md').exists())
        self.assertIsNone(d.sync(self.home, updated))
        self.assertEqual({p.name for p in backups.iterdir()}, {first, snapshot})
        d.restore(self.home, updated, snapshot)
        self.assertEqual(self.changes(), [])
        self.assertIsNone(d.sync(self.home, self.files))
        d.restore(self.home, self.files, first)
        self.assertFalse((self.home / d.STATE).exists())

    def test_sync_conflict_blocks_entire_batch(self):
        self.install()
        other = '.codex/AGENTS.md'
        key = '.claude/CLAUDE.md'
        path = self.home / key
        path.write_bytes(b'hand edit')
        updated = {**self.files, other: b'new codex', key: b'new claude'}
        with self.assertRaisesRegex(ValueError, 'CLAUDE.md'):
            d.sync(self.home, updated)
        self.assertEqual(path.read_bytes(), b'hand edit')
        self.assertEqual((self.home / other).read_bytes(), self.files[other])
        path.unlink()
        with self.assertRaisesRegex(ValueError, 'CLAUDE.md'):
            d.sync(self.home, updated)
        self.assertFalse(path.exists())
        self.assertEqual(len(list((self.home / '.agents/backups/agent-dotfiles').iterdir())), 1)

    def test_explicit_apply_resolves_conflict_and_remains_reversible(self):
        self.install()
        path = self.home / '.claude/CLAUDE.md'
        path.write_bytes(b'personal change')
        snapshot = self.install()
        self.assertIsNone(d.sync(self.home, self.files))
        d.restore(self.home, self.files, snapshot)
        self.assertEqual(path.read_bytes(), b'personal change')
        with self.assertRaisesRegex(ValueError, 'CLAUDE.md'):
            d.sync(self.home, self.files)

    def test_damaged_baseline_blocks_sync(self):
        self.install()
        (self.home / d.STATE).write_bytes(b'{')
        with self.assertRaisesRegex(ValueError, '基线损坏'):
            d.sync(self.home, self.files)

    def test_user_rules(self):
        common = d.source('rules/AGENTS.md')
        self.assertEqual(self.files['.codex/AGENTS.md'].decode(), common + '\n')
        for target, name in [('.claude/CLAUDE.md', 'CLAUDE.md'), ('.gemini/GEMINI.md', 'GEMINI.md')]:
            with self.subTest(target=target):
                specific = d.source('rules/' + name)
                self.assertEqual(self.files[target].decode(), common + '\n\n' + specific + '\n')
        self.assertNotIn(b'invoke_subagent', self.files['.claude/CLAUDE.md'])
        for tool in (b'/advisor', b'Plan Mode', b'Magpie'):
            self.assertNotIn(tool, self.files['.gemini/GEMINI.md'])

    def test_role_scope(self):
        common = self.files['.codex/AGENTS.md']
        for role in d.SESSION + d.TASK:
            body = d.source(f'roles/{role}.md').encode()
            self.assertNotIn(body, common)
            skill = self.files[f'.agents/skills/role-{role}/SKILL.md']
            self.assertIn(b'disable-model-invocation: true', skill)
            agy = self.files[f'.gemini/config/agents/{role}.md']
            self.assertIn(b'subagent: false' if role in d.SESSION else b'subagent: true', agy)
            for output in [skill, agy]:
                self.assertTrue(output.rstrip().endswith(body))
            claude = self.files.get(f'.claude/agents/{role}.md')
            if role in d.SESSION:
                self.assertIsNone(claude)
            else:
                self.assertTrue(claude.rstrip().endswith(body))

    def test_round_trip(self):
        snapshot = self.install()
        self.assertEqual(self.changes(), [])
        d.restore(self.home, self.files, snapshot)
        for key in self.files.keys() | self.before.keys():
            self.assertEqual(d.read(self.home / key), self.before.get(key), key)

    def test_existing_shared_link_survives_restore(self):
        link = self.home / d.CLAUDE_LINK
        d.create_link(link, self.home / d.SHARED_SKILLS)
        snapshot = self.install()
        d.restore(self.home, self.files, snapshot)
        self.assertTrue(link.is_symlink() or link.is_junction())
        self.assertEqual((link / 'other/SKILL.md').read_bytes(), b'unmanaged')

    def test_conflicting_skill_directory_is_left_intact(self):
        existing = self.home / d.CLAUDE_LINK
        existing.mkdir()
        with self.assertRaises(ValueError):
            self.install()
        self.assertTrue(existing.is_dir())
        self.assertEqual((self.home / '.codex/AGENTS.md').read_bytes(), b'')

    def test_fresh_link_is_removed_on_restore(self):
        snapshot = self.install()
        link = self.home / d.CLAUDE_LINK
        self.assertEqual((link / 'other/SKILL.md').read_bytes(), b'unmanaged')
        d.restore(self.home, self.files, snapshot)
        self.assertFalse(link.is_symlink() or link.exists() or link.is_junction())
        self.assertTrue((self.home / d.SHARED_SKILLS / 'other/SKILL.md').is_file())

    def test_stale_preview(self):
        token = d.fingerprint(self.home, self.changes())
        (self.home / '.claude/CLAUDE.md').write_bytes(b'manual changes')
        with self.assertRaises(ValueError):
            d.apply(self.home, self.files, self.changes(), token)
        self.assertEqual((self.home / '.codex/AGENTS.md').read_bytes(), b'')

    def test_restore_preserves_later_edits(self):
        snapshot = self.install()
        path = self.home / '.claude/CLAUDE.md'
        path.write_bytes(b'newer')
        with self.assertRaises(ValueError):
            d.restore(self.home, self.files, snapshot)
        self.assertEqual(path.read_bytes(), b'newer')
        self.assertEqual(len(self.changes()), 1)

    def test_restore_interrupted_install(self):
        snapshot = self.install()
        (self.home / '.codex/AGENTS.md').write_bytes(b'')
        d.restore(self.home, self.files, snapshot)
        self.assertEqual((self.home / '.claude/CLAUDE.md').read_bytes(), b'personal\r\n')


if __name__ == '__main__':
    unittest.main()
