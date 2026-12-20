"""个人 Agent 规则与角色：预览、安装、同步、核对和恢复。Python 3.12+。"""

import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
SESSION = ('lead', 'consultant')
TASK = ('implementer', 'reviewer', 'researcher')
CLAUDE_LINK = '.claude/skills'
SHARED_SKILLS = '.agents/skills'
STATE = '.agents/.dotfiles-state.json'


def source(path):
    text = (ROOT / path).read_text(encoding='utf-8').strip()
    if not text:
        raise ValueError(f'规则源为空：{path}')
    return text


def render():
    """只生成受管入口。平台配置、工具托管技能和项目目录由各自的所有者维护。"""
    common = source('rules/AGENTS.md')
    files = {'.codex/AGENTS.md': common}
    for target in ('.claude/CLAUDE.md', '.gemini/GEMINI.md'):
        files[target] = common + '\n\n' + source(f'rules/{Path(target).name}')

    for name in SESSION + TASK:
        body = source(f'roles/{name}.md')
        title, _, detail = body.partition('\n')
        if not title.startswith('# ') or not detail.strip():
            raise ValueError(f'角色缺少名称或职责：{name}')
        scope = '用户明确指定的长期会话' if name in SESSION else '明确委托的单项任务'
        desc = f'{title[2:]}，仅用于{scope}。'

        def entry(key, flags='', *, manual=False):
            header = f'---\nname: {key}\ndescription: {json.dumps(desc, ensure_ascii=False)}\n{flags}---'
            if manual:
                return f'{header}\n\n仅在{scope}中启用；主题相似或自动加载时保持原身份。\n\n{body}'
            return f'{header}\n\n{body}'

        # 原生任务代理与手动 Skill 共享同一份职责；长期角色避免进入自动委派池。
        key = 'role-' + name
        files[f'.agents/skills/{key}/SKILL.md'] = entry(key, 'disable-model-invocation: true\n', manual=True)
        files[f'.agents/skills/{key}/agents/openai.yaml'] = 'policy:\n  allow_implicit_invocation: false'
        sub = 'true' if name in TASK else 'false'
        files[f'.gemini/config/agents/{name}.md'] = entry(name, f'mainAgent: true\nsubagent: {sub}\n')
        if name in TASK:
            files[f'.claude/agents/{name}.md'] = entry(name)
    return {key: (value + '\n').encode('utf-8') for key, value in files.items()}


def target(home, key):
    current = home
    for part in Path(key).parts:
        current /= part
        if current.is_symlink() or current.is_junction():
            raise ValueError(f'受管路径存在链接，请先核对：{current}')
    return current


def read(path):
    try:
        return path.read_bytes()
    except FileNotFoundError:
        return None


def create_link(link, shared):
    if os.name == 'nt':
        # Windows 本地目录使用联接点，普通账户即可创建。路径作为数据传入。
        shell = Path(os.environ['SystemRoot']) / 'System32/WindowsPowerShell/v1.0/powershell.exe'
        command = ('New-Item -ItemType Junction -Path $env:LINK_PATH '
                   '-Target $env:LINK_TARGET -ErrorAction Stop | Out-Null')
        subprocess.run([str(shell), '-NoProfile', '-NonInteractive', '-Command', command],
                       env={**os.environ, 'LINK_PATH': str(link), 'LINK_TARGET': str(shared)}, check=True)
    else:
        link.symlink_to(shared, target_is_directory=True)


def link_needed(home):
    link = target(home, '.claude') / 'skills'
    shared = target(home, SHARED_SKILLS)
    if link.is_symlink() or link.is_junction():
        if link.resolve() == shared and shared.is_dir():
            return False
    elif not link.exists():
        return True
    raise ValueError(f'已有独立目录或其他链接，保留原状，请先核对：{link}')


def digest(data):
    return None if data is None else hashlib.sha256(data).hexdigest()


def baseline(files):
    hashes = {key: digest(content) for key, content in files.items()}
    return json.dumps(hashes, sort_keys=True, indent=2).encode('utf-8')


def changes(home, files):
    if link_needed(home):
        yield CLAUDE_LINK, None, SHARED_SKILLS.encode()
    for key, content in files.items():
        before = read(target(home, key))
        if before != content:
            yield key, before, content
    # 本机基线与生成文件同批备份，回退时一并恢复。
    old = read(target(home, STATE))
    new = baseline(files)
    if old != new:
        yield STATE, old, new


def fingerprint(home, rows):
    # 同时绑定目录、原件（含缺失与空文件的区别）和候选，避免误用旧预览。
    record = [(k, digest(a), digest(b)) for k, a, b in rows]
    return digest(json.dumps([str(home), record]).encode())[:16]


def replace(path, old, new):
    if read(path) != old:
        raise ValueError(f'文件已被修改：{path}')
    if new is None:
        path.unlink()
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
        temp = Path(f.name)
        f.write(new)
    try:
        if old is None:
            os.link(temp, path)  # 已有同名目标时失败，避免覆盖。
        else:
            temp.replace(path)
    finally:
        temp.unlink(missing_ok=True)


def apply(home, files, rows, token):
    if not rows or token != fingerprint(home, rows) or rows != list(changes(home, files)):
        raise ValueError('预览不匹配或没有变化，请重新预览。')
    base = target(home, '.agents/backups/agent-dotfiles')
    base.mkdir(parents=True, exist_ok=True)
    backup = Path(tempfile.mkdtemp(dir=base, prefix='snapshot-'))
    print(f'备份：{backup.name}', flush=True)
    for key, old, new in rows:
        for folder, data in [('before', old), ('after', new)]:
            if data is not None:
                dest = backup / folder / key
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(data)
    (backup / 'receipt').write_text(token, encoding='ascii')
    # 链接排在写文件之前，系统禁止创建链接时，原有规则保持原状。
    for key, old, new in rows:
        if key == CLAUDE_LINK:
            shared = target(home, SHARED_SKILLS)
            shared.mkdir(parents=True, exist_ok=True)
            link = target(home, CLAUDE_LINK)
            link.parent.mkdir(parents=True, exist_ok=True)
            create_link(link, shared)
        elif key != STATE:
            replace(target(home, key), old, new)
    if link_needed(home) or any(read(target(home, k)) != v for k, v in files.items()):
        raise ValueError('安装后核对失败，未更新基线，请检查备份。')
    if rows[-1][0] == STATE:
        replace(target(home, STATE), *rows[-1][1:])
    if read(target(home, STATE)) != baseline(files):
        raise ValueError('同步基线核对失败，请检查备份。')
    return backup.name


def sync(home, files):
    rows = list(changes(home, files))
    if not rows:
        print('已同步，无需写入。')
        return None
    # 对照本机上次成功写入的摘要，而非仓库 HEAD；有冲突时整批停在备份之前。
    previous = read(target(home, STATE))
    if previous is None:
        raise ValueError('尚无同步基线。新设备请先 install，已有配置请先 plan 并核对后 apply。')
    try:
        managed = json.loads(previous)
    except (ValueError, UnicodeError) as error:
        raise ValueError('同步基线损坏，请先 plan 并核对后 apply。') from error
    if not isinstance(managed, dict) or set(managed) != set(files):
        raise ValueError('受管清单已变化，请先 plan 并核对后 apply。')
    conflicts = [key for key, old, _ in rows if key != STATE and
                 (key == CLAUDE_LINK or old is None or managed[key] != digest(old))]
    if conflicts:
        raise ValueError('发现外部修改或删除，未写入。请核对后运行 plan：' + '、'.join(conflicts))
    snapshot = apply(home, files, rows, fingerprint(home, rows))
    print(f'已同步并核对 {sum(key != STATE for key, _, _ in rows)} 个入口。')
    return snapshot


def restore(home, files, snapshot):
    if not snapshot.startswith('snapshot-') or not snapshot.removeprefix('snapshot-').replace('_', '').isalnum():
        raise ValueError('需要备份目录名')
    backup = target(home, '.agents/backups/agent-dotfiles/' + snapshot)
    rows = []
    for key in (CLAUDE_LINK, *files, STATE):
        new = read(target(backup, 'after/' + key))
        if new is not None:
            rows.append((key, read(target(backup, 'before/' + key)), new))
    if fingerprint(home, rows) != (backup / 'receipt').read_text(encoding='ascii'):
        raise ValueError('备份不完整或受管清单已变，请用备份创建时的版本核对。')
    for key, old, new in rows:
        if key == CLAUDE_LINK:
            if not link_needed(home) and not ((home / key).is_junction() if os.name == 'nt' else (home / key).is_symlink()):
                raise ValueError('技能链接已被替换，保留现场。')
            continue
        if read(target(home, key)) not in (old, new):
            raise ValueError(f'安装后另有修改，保留现场：{key}')
    for key, old, new in reversed(rows):
        if key == CLAUDE_LINK:
            if not link_needed(home):
                if os.name == 'nt':
                    (home / key).rmdir()
                else:
                    (home / key).unlink()
            continue
        path = target(home, key)
        if read(path) != old:
            replace(path, new, old)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--home', type=Path, default=Path.home(), help='目标用户目录；可指定隔离的演练目录')
    actions = parser.add_subparsers(dest='action')
    actions.add_parser('plan')
    actions.add_parser('check')
    actions.add_parser('sync', help='按上次安装基线检查冲突，备份、同步并校验全部入口')
    actions.add_parser('install', help='首次接入，仅允许新增，已有差异须先预览')
    actions.add_parser('apply').add_argument('token')
    actions.add_parser('restore').add_argument('snapshot')
    args = parser.parse_args()
    home = args.home.resolve(strict=True)
    if args.home == Path.home() and ROOT != home / '.agents':
        raise ValueError('默认接入要求仓库位于 ~/.agents，隔离演练请另传 --home。')
    files = render()
    if args.action == 'sync':
        sync(home, files)
        return 0
    if args.action == 'restore':
        restore(home, files, args.snapshot)
        return 0
    rows = list(changes(home, files))
    if args.action == 'install':
        if any(old is not None for _, old, _ in rows):
            raise ValueError('已有用户文件需要替换，请先运行 plan 核对。')
        if rows:
            apply(home, files, rows, fingerprint(home, rows))
        return 0
    if args.action == 'apply':
        apply(home, files, rows, args.token)
        return 0
    print(f'目标：{home}，共 {len(files)} 个文件、技能链接和本机基线，差异 {len(rows)} 项')
    for key, old, new in rows:
        if key == CLAUDE_LINK:
            print('新建目录链接', key, '->', SHARED_SKILLS)
        else:
            print('新增' if old is None else '替换', key, len(old or b''), '->', len(new), 'B')
    if args.action == 'check':
        return int(bool(rows))
    if rows:
        print('预览标识：', fingerprint(home, rows))
    return 0


if __name__ == '__main__':
    try:
        raise SystemExit(main())
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        raise SystemExit(str(error)) from error
