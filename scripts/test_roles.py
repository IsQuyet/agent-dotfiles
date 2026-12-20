"""只在临时用户目录中验证角色入口。"""

from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import roles


class RoleEntries(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.home = Path(directory.name).resolve()
        self.enterContext(redirect_stdout(StringIO()))

    def test_role_scope(self):
        files = roles.render()
        for role in roles.SESSION + roles.TASK:
            body = (roles.ROOT / 'roles' / f'{role}.md').read_bytes().strip()
            skill = files[f'.agents/skills/role-{role}/SKILL.md']
            self.assertIn(b'disable-model-invocation: true', skill)
            self.assertIn(b'allow_implicit_invocation: false', files[f'.agents/skills/role-{role}/agents/openai.yaml'])
            agy = files[f'.gemini/config/agents/{role}.md']
            self.assertIn(b'mainAgent: true', agy)
            self.assertIn(b'subagent: false' if role in roles.SESSION else b'subagent: true', agy)
            for output in [skill, agy]:
                self.assertTrue(output.rstrip().endswith(body))
            claude = files.get(f'.claude/agents/{role}.md')
            if role in roles.SESSION:
                self.assertIsNone(claude)
            else:
                self.assertTrue(claude.rstrip().endswith(body))

    def test_only_role_files_created(self):
        self.assertEqual(roles.update(self.home, check=True), 1)
        self.assertEqual(list(self.home.iterdir()), [])
        self.assertEqual(roles.update(self.home), 0)
        paths = {p.relative_to(self.home).as_posix() for p in self.home.rglob('*') if p.is_file()}
        self.assertEqual(len(paths), 18)
        self.assertTrue(all(key.startswith(('.agents/skills/role-', '.claude/agents/', '.gemini/config/agents/'))
                            for key in paths))
        self.assertEqual(roles.update(self.home, check=True), 0)

    def test_review_before_replacement(self):
        path = self.home / '.claude/agents/reviewer.md'
        path.parent.mkdir(parents=True)
        path.write_bytes(b'local')
        with patch('builtins.input', return_value=''):
            self.assertEqual(roles.update(self.home), 1)
        self.assertEqual(path.read_bytes(), b'local')
        self.assertFalse((self.home / '.agents').exists())
        with patch('builtins.input', return_value='y'):
            self.assertEqual(roles.update(self.home), 0)
        self.assertEqual(roles.update(self.home, check=True), 0)


if __name__ == '__main__':
    unittest.main()
