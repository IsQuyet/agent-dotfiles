---
name: windows-storage-audit
description: Audit, explain, and safely clean Windows disk usage with full NTFS capacity reconciliation. Use when the user asks where disk space went, why a drive is full, why installed-program totals do not match usage, what can be safely deleted, or asks to optimize/clean computer storage.
---

# Windows Storage Audit

Use this skill for Windows disk-space investigations and cleanup. The goal is not merely to find a few large folders: produce a complete, evidence-based map that reconciles the drive's reported used space, classify every significant category, and clean only items the user explicitly authorizes.

## Core principles

1. **Explain the whole drive before claiming a root cause.**
   - Installed-program tools such as Geek only measure part of the disk.
   - Also account for user data, `AppData`, games, development artifacts, virtual disks, pagefile/hiberfil, recycle bin, system-reserved space, NTFS metadata, and inaccessible directories.
   - Never present a partial directory scan as a complete-drive conclusion.

2. **Use allocated size for capacity accounting.**
   - Distinguish logical `Size` from physical `Allocated` size.
   - Sparse files, compression, hardlinks, and many small files can create large differences.
   - Cleanup estimates should be based on allocated/unique inode usage where possible, not merely logical totals.

3. **Prefer NTFS MFT scanning over recursive traversal.**
   - For a full NTFS volume, prefer WizTree or another trusted MFT-based scanner run as administrator.
   - PowerShell `Get-ChildItem -Recurse`, GNU `du`, and similar file-by-file scans may take many minutes, time out, miss protected content, or mishandle reparse points.
   - Recursive tools remain useful for narrow follow-up inspections after the large categories are known.

4. **Audit first, delete second.**
   - Do not delete based only on a folder name such as `Temp`, `Cache`, `target`, `AppData`, `ProgramData`, or `quarantine`.
   - Inspect exact contents, active processes, timestamps, ownership, source-control state, duplicate hashes, and whether the files are reproducible.
   - Preserve source code, documents, chat databases, VM disks, forensic logs, application state, and current work unless the user knowingly authorizes their removal.

5. **Require exact authorization for destructive actions.**
   - Show exact paths and estimated reclaim before permanent deletion.
   - Group choices by risk and let the user select them.
   - If the permission layer requires exact paths, enumerate every target rather than relying on wildcards.
   - Never treat a general request to “clean space” as permission to erase user data.

6. **Verify after every cleanup round.**
   - Confirm targets are gone.
   - Re-measure free space.
   - Run a final MFT scan and reconcile the new total.
   - Report actual reclaimed space, not only predicted reclaim.

## Standard workflow

### 1. Freeze the baseline

Record:

- Drive capacity, used, and free space in GiB.
- Relevant running processes that might be writing data.
- Pagefile allocation/current usage.
- Hibernation availability and `hiberfil.sys` allocation.
- VSS/shadow-copy allocation.
- Recycle-bin allocation.

Useful read-only commands:

```powershell
Get-PSDrive C
Get-CimInstance Win32_PageFileUsage
vssadmin list shadowstorage
powercfg /a
wsl --list --verbose
```

Avoid claiming a stopped process caused space to return unless measurements demonstrate it. Dynamic pagefile, reserved storage, temporary updates, and deleted-but-open files can also change free space.

### 2. Obtain a complete MFT report

Preferred tool: official WizTree portable or installed edition, run as administrator.

#### 本机工具位置与复用

- 优先检查当前用户的 `%USERPROFILE%\Tools\WizTree\WizTree64.exe`，确认文件存在并核验发布者签名后复用。
- 固定位置不可用时，检查已安装程序、工具目录及 `.claude\jobs\<job>\tmp` 中的便携工具。只检查几个目录的第一层，不足以断言工具不存在。
- 已有工具可用时不重复下载。复用旧工具不代表旧扫描报告仍反映当前占用，应重新扫描。
- 经授权保存的长期工具放在固定工具目录，不放进项目或临时任务目录。扫描报告仍放在本次会话或任务的临时目录。
- 工具位置由本 skill 维护，不另外存入自动记忆。

Official resources:

```text
https://diskanalyzer.com/download
https://diskanalyzer.com/guide#cmdlinecsv
```

When downloading an external binary:

- Use the official site.
- Record version, URL, byte size, and SHA-256.
- Inspect archive contents.
- Verify publisher signature where Windows tooling permits.
- Obtain explicit authorization before executing externally downloaded code.
- Keep download staging files and reports in the session/job temp directory, not the repository. For authorized long-term reuse, keep the portable tool in the fixed tool directory described above.

Example folder-only export:

```text
WizTree64.exe "C:" /export="<temp>\wiztree-folders.csv" /exportfolders=1 /exportfiles=0 /exportmaxdepth=4 /exportallsizes=1 /exportdrivecapacity=1 /sortby=2 /admin=1
```

Example file-type export:

```text
WizTree64.exe "C:" /exportfiletypes="<temp>\wiztree-filetypes.csv" /sortbyfiletypes=2 /admin=1
```

If administrator elevation cannot be completed automatically, explain what is blocked and ask the user to run the exact command in the current session. Do not silently substitute a partial scan.

### 3. Reconcile the volume

Use the report's values to establish:

```text
visible allocated files/directories
+ reserved space
+ other filesystem/volume metadata
≈ reported used space
```

A small residual may consist of NTFS metadata, journal data, allocation differences, or live filesystem changes. Quantify the residual. Do not leave an unexplained multi-gigabyte gap and call the audit complete.

Create a root-level table covering at least:

```text
C:\Users
C:\Program Files
C:\Program Files (x86)
C:\ProgramData
C:\Windows
C:\$Recycle.Bin
C:\System Volume Information
C:\pagefile.sys
C:\hiberfil.sys
C:\swapfile.sys
custom game/application/data roots
NTFS metadata such as $MFT and reserved space
```

Then drill into every material category, typically any item above 1–2 GiB.

### 4. Inspect common hidden consumers

#### User profile

Inspect:

```text
C:\Users\<user>\AppData\Local
C:\Users\<user>\AppData\Roaming
Desktop
Documents
Downloads
Videos
hidden tool directories such as .claude, .cache, .cargo, .rustup, .gradle, .vscode, .cursor
```

Classify application databases separately from disposable caches. A large `.db`, `.sqlite`, `.vscdb`, or application state file can contain valuable history and must not be treated as cache without proof.

#### Development artifacts

Look for:

```text
target
debug\deps
debug\incremental
debug\build
.fingerprint
PDB, rlib, rmeta, object files
node_modules
build/dist outputs
SDK caches and downloaded runtimes
orphaned agent/worktree outputs
```

Before deleting build trees:

- Confirm the directory is a build output root (`CACHEDIR.TAG`, known layout, no source markers).
- Check for active compiler/application processes.
- For worktrees, delete only verified `target`/build directories unless source state is proven recoverable.
- Check Git status and untracked files before removing an entire worktree.
- Account for hardlinks: logical size can exceed actual reclaim.
- Preserve the current target if it avoids an expensive rebuild and sufficient free space already exists.

#### Virtual disks and containers

Search for:

```text
*.vhdx
*.vhd
*.vdi
*.vmdk
*.qcow2
```

Treat these as user data, not cache. Examples include WSL, Docker, VM software, Android emulators, and application sandboxes.

Safe sequence for WSL/VM compaction:

1. Identify the owning distribution/application.
2. Export or back it up.
3. Shut it down fully.
4. Compact using supported offline tooling.
5. Verify the VM boots and data remains intact.

Never manually delete a VM root filesystem or session-data image merely because it is large.

#### Games and launchers

Launcher program size often excludes installed game content. Inspect custom roots such as Steam libraries, WeGame, XboxGames, Minecraft instances, emulator images, mods, shader caches, and workshop assets. Prefer uninstall/move operations through the launcher.

#### Messaging and browser data

QQ, WeChat, enterprise chat, browsers, IDEs, and AI tools may retain multi-gigabyte databases and media.

- Preserve message/history databases.
- Prefer the application's own storage management.
- Close the application before moving or repairing its database.
- Back up before database rebuilds.
- Distinguish transfer-temp media from message indexes and primary history.

#### Windows/system files

Never manually delete:

```text
C:\Windows\WinSxS
C:\Windows\Installer
C:\System Volume Information
unknown Package Cache content
pagefile.sys
NTFS metadata
```

Use supported Windows mechanisms for component/update cleanup. Only disable hibernation after explaining that it removes hibernation and may affect Fast Startup. Do not disable the pagefile merely to gain space unless there is a separately justified system configuration plan.

### 5. Classify every cleanup candidate

Use these categories:

1. **System required — do not delete**
2. **User content — user decides**
3. **Application state/database — preserve or clean through app**
4. **Rebuildable cache/build output — generally safe after verification**
5. **Installer/update residue — generally safe after ownership/process checks**
6. **Duplicate/intermediate output — safe only after retaining the required final copy**
7. **Unknown/provenance-sensitive — inspect first**

For each candidate include:

- Exact path.
- Allocated size or realistic physical reclaim.
- What created it.
- Whether it is reproducible.
- What functionality/history would be lost.
- Required preconditions, such as closing an app or backing up a VM.
- Recommended action.

### 6. Present cleanup in rounds

Recommended order:

#### Round 1: low risk

Examples:

- Recycle bin, after explicit authorization.
- Clearly incomplete temporary installers.
- Downloaded update caches that do not represent the currently installed driver/application.
- Abandoned restore/firmware temporary directories.
- Verified duplicate build targets.

#### Round 2: verified rebuildable outputs

Examples:

- Cargo targets in orphaned worktrees.
- Intermediate APKs while preserving signed finals.
- Exact duplicate generated executables.
- Test extraction/quarantine copies after provenance confirmation.

#### Round 3: application-guided or user-content decisions

Examples:

- IDE/chat history databases.
- Browser profiles.
- QQ/WeChat media.
- WSL/VM images.
- Game installations.
- Large logs or captures used as evidence.

Do not combine high-risk user-data cleanup with low-risk cache cleanup under one vague confirmation.

### 7. Execute defensively

Before deletion:

- Re-read or list the target.
- Verify the path has not changed.
- Verify expected marker files.
- Verify relevant processes are not active.
- Use literal exact paths; avoid broad wildcards.
- Do not delete a parent directory if only a child build/cache directory was authorized.

After deletion:

- Confirm each target no longer exists.
- Report any command that partially failed.
- Do not claim success for denied/skipped targets.
- Measure free space immediately.

### 8. Final verification and report

Run a final MFT scan and report:

```text
before used/free
final used/free
actual reclaimed space
final reconciliation equation
items deleted
items deliberately preserved
remaining high-value candidates and why they were not deleted
```

A successful audit should answer both questions:

1. “Where did all the disk space go?”
2. “What can be reclaimed without losing important data?”

## Communication rules

- Be direct and quantitative.
- Clearly distinguish GB (decimal) from GiB (binary); a nominal 500 GB drive appearing as roughly 463.5 GiB is normal, not missing capacity.
- Explain why installed-program totals do not represent the whole disk.
- Do not over-focus on the project that triggered the investigation if it is not the main consumer.
- State uncertainty and incomplete coverage honestly.
- Do not promise reclaim based solely on logical sizes.
- Do not call an audit complete until reported used space is reconciled within a small, quantified filesystem residual.
