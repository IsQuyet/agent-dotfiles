"""把 roles/ 的职责正文转换为手动 Skill 与原生 Agent。Python 3.12+。"""

import argparse
from difflib import unified_diff
import json
import os
from pathlib import Path
import tempfile

ROOT = Path(__file__).resolve().parents[1]
SESSION = ('lead', 'consultant')
TASK = ('implementer', 'reviewer', 'researcher')


def render():
    files = {}
    for name in SESSION + TASK:
        body = (ROOT / 'roles' / f'{name}.md').read_text(encoding='utf-8').strip()
        title, _, detail = body.partition('\n')
        if not title.startswith('# ') or not title[2:].strip() or not detail.strip():
            raise ValueError(f'角色缺少名称或职责：{name}')
        scope = '用户明确指定的长期会话' if name in SESSION else '明确委托的单项任务'
        desc = f'{title[2:]}，仅用于{scope}。'

        def entry(key, flags='', *, manual=False):
            header = f'---\nname: {key}\ndescription: {json.dumps(desc, ensure_ascii=False)}\n{flags}---'
            if manual:
                return f'{header}\n\n仅在{scope}中启用；主题相似或自动加载时保持原身份。\n\n{body}'
            return f'{header}\n\n{body}'

        # 长期角色只由用户指定，避免进入自动委派池。
        key = 'role-' + name
        files[f'.agents/skills/{key}/SKILL.md'] = entry(key, 'disable-model-invocation: true\n', manual=True)
        files[f'.agents/skills/{key}/agents/openai.yaml'] = 'policy:\n  allow_implicit_invocation: false'
        sub = 'true' if name in TASK else 'false'
        files[f'.gemini/config/agents/{name}.md'] = entry(name, f'mainAgent: true\nsubagent: {sub}\n')
        if name in TASK:
            files[f'.claude/agents/{name}.md'] = entry(name)
    return {key: (value + '\n').encode('utf-8') for key, value in files.items()}


def changes(home, files):
    for key, new in files.items():
        path = home
        for part in Path(key).parts:
            path /= part
            if path.is_symlink() or path.is_junction():
                raise ValueError(f'角色路径包含链接，请先核对：{path}')
        try:
            old = path.read_bytes()
        except FileNotFoundError:
            old = None
        if old != new:
            yield path, old, new


def update(home, *, check=False):
    files = render()
    rows = list(changes(home, files))
    for path, old, new in rows:
        if old is None:
            print('新增', path)
        else:
            print('替换', path)
            for line in unified_diff(old.decode().splitlines(), new.decode().splitlines(),
                                     fromfile='本机', tofile='角色源', lineterm=''):
                print(line)
    if check or not rows:
        print(f'{len(files)} 个角色文件，差异 {len(rows)} 项。')
        return int(bool(rows))
    if any(old is not None for _, old, _ in rows):
        if input('按上述差异更新角色文件？[y/N] ').strip().lower() != 'y':
            return 1
    if rows != list(changes(home, files)):
        raise ValueError('核对期间目标发生变化，请重新运行。')
    for path, old, new in rows:
        path.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
            temp = Path(f.name)
            f.write(new)
        try:
            if old is None:
                os.link(temp, path)  # 新增时保留同名文件。
            elif path.read_bytes() == old:
                temp.replace(path)
            else:
                raise ValueError(f'文件已被修改：{path}')
        finally:
            temp.unlink(missing_ok=True)
    if list(changes(home, files)):
        raise ValueError('角色文件核对失败，请重新检查差异。')
    print(f'已更新 {len(rows)} 个角色文件。')
    return 0


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true', help='仅查看差异')
    args = parser.parse_args()
    try:
        if ROOT != Path.home().resolve() / '.agents':
            raise ValueError('请在 ~/.agents 下接入角色。')
        raise SystemExit(update(ROOT.parent, check=args.check))
    except EOFError:
        raise SystemExit('替换已有文件需要交互确认，未写入。')
    except (OSError, ValueError) as error:
        raise SystemExit(str(error)) from error
