`_parse_extra_skills_dirs`: splitting `DEEPAGENTS_CODE_EXTRA_SKILLS_DIRS` on a literal `:` shreds every Windows path

### Submission checklist

- [x] This is a bug, not a usage question.
- [x] I added a clear and descriptive title.
- [x] I searched existing issues and didn't find this.
- [x] I can reproduce this with the latest released version.
- [x] I included a minimal reproducible example and steps to reproduce.

### Area (Required)

- [ ] deepagents (SDK)
- [x] dcode
- [ ] talon
- [ ] acp
- [ ] evals
- [ ] harbor
- [ ] daytona
- [ ] modal
- [ ] quickjs
- [ ] runloop
- [ ] vercel
- [ ] langsmith-sandbox
- [ ] Other / not sure / general

### Related Issues / PRs

#5886 -- the previous Windows-only fix in this package, same shape: a POSIX-only assumption in `libs/code` that the ubuntu-only `test-code` matrix cannot see.

### Reproduction Steps / Example Code (Python)

```python
"""The env-var branch of config._parse_extra_skills_dirs, copied verbatim.

Path resolution is left out so the entry count is comparable across platforms;
the defect is entirely in the split. No deepagents install needed.

On windows-latest (os.pathsep == ';', Python 3.12.10 / 3.13.15 / 3.14.7):

    'C:\\Users\\me\\skills'
       CURRENT  -> 2 entries: ['C', '\\Users\\me\\skills']
       PORTABLE -> 1 entries: ['C:\\Users\\me\\skills']
       AGREE    = False

On ubuntu-latest and macos-latest (os.pathsep == ':'), AGREE = True for every
case below -- the fix is a no-op on POSIX.
"""

import os
import platform
import sys


def split_current(env_raw):
    return [p.strip() for p in env_raw.split(":") if p.strip()]


def split_portable(env_raw):
    return [p.strip() for p in env_raw.split(os.pathsep) if p.strip()]


print(f"platform   = {platform.platform()}")
print(f"python     = {sys.version.splitlines()[0]}")
print(f"os.pathsep = {os.pathsep!r}")

for label, raw in [
    ("one Windows dir", r"C:\Users\me\skills"),
    ("two Windows dirs", r"C:\Users\me\skills;D:\team\skills"),
    ("two POSIX dirs", "/opt/a:/opt/b"),
]:
    cur, por = split_current(raw), split_portable(raw)
    print(f"{label}: {raw!r}")
    print(f"   CURRENT  -> {len(cur)} entries: {cur}")
    print(f"   PORTABLE -> {len(por)} entries: {por}")
    print(f"   AGREE    = {cur == por}")
```

### Error Message and Stack Trace (if applicable)

```shell
No exception is raised -- this fails silently.

The allowlist simply ends up holding directories that do not exist, so the
symlink target it was meant to permit is still rejected by the containment
check in load_skill_content.

Observed on windows-latest with
DEEPAGENTS_CODE_EXTRA_SKILLS_DIRS=C:\Users\me\skills

  allowlist entries: 2      expected: 1
    <cwd>\C                   C:\Users\me\skills
    <cwd>\Users\me\skills
```

### Description

`DEEPAGENTS_CODE_EXTRA_SKILLS_DIRS` cannot express any Windows directory. `config._parse_extra_skills_dirs` splits the env var on a literal `":"`, and every Windows absolute path carries a drive-letter colon, so one directory becomes two nonexistent ones. The containment allowlist then holds paths that do not exist, and `load_skill_content` rejects the symlink target it was supposed to permit — silently, with no exception and no log line.

Measured on GitHub-hosted runners, running the env-var branch's split verbatim:

| runner | `os.pathsep` | `C:\Users\me\skills` | `C:\...;D:\...` |
| --- | --- | --- | --- |
| `windows-latest` 3.12 / 3.13 / 3.14 | `';'` | **2 entries** — `['C', '\Users\me\skills']` | **3 entries** |
| `ubuntu-latest` 3.13 | `':'` | unaffected | unaffected |
| `macos-latest` 3.13 | `':'` | unaffected | unaffected |

`config.py` holds the only `split(":")` in `deepagents_code`, while `managed_tools` parses `PATH` with `os.pathsep` in four places. The same option is also readable from `config.toml` as `[skills].extra_allowed_dirs`, a TOML list, which handles Windows paths correctly — so one half of one option works there and the other cannot. The manifest summary and both docstrings additionally document the env var as "colon-separated", which is a format no Windows user can actually use.

Expected: the env var splits on `os.pathsep`, matching `managed_tools` and the platform convention for `PATH`-shaped variables.

Suggested fix: `env_raw.split(":")` → `env_raw.split(os.pathsep)` (`os` is already imported), plus the three documentation strings. On POSIX `os.pathsep` is `":"`, so this is a no-op there — the Linux and macOS runner legs above confirm both forms agree.

One deliberate trade-off worth stating up front: on Windows a colon-separated value stops splitting. That form is already unusable there (`C:\a:C:\b` cannot be parsed unambiguously against drive letters), so what it gives up is a capability that never worked, in exchange for the one that does. I chose this over special-casing both separators because the drive-letter ambiguity has no clean resolution and the package already made this call four times in `managed_tools`.

Locally the fix is `+38/-6` across three files with a parametrized regression test — two of its three cases fail on `main`, the POSIX case passes either way and pins that behaviour. `make lint` is clean and `make test` is green apart from one pre-existing timing flake in `test_app.py` that also passes in isolation on an unmodified tree.

Could a maintainer assign this to me? I will open the PR only after assignment.

### Environment / System Info

Reproduced on GitHub-hosted runners:

- windows-latest (Windows-2025Server-10.0.26100) x Python 3.12.10 / 3.13.15 / 3.14.7 -- affected
- ubuntu-latest (glibc 2.39) x Python 3.13.15 -- unaffected
- macos-latest (arm64) x Python 3.13.14 -- unaffected

libs/code CI legs today: ubuntu-latest x {3.12, 3.13, 3.14}; no Windows leg.