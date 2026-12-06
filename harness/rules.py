"""Pure harness logic (stdlib only, so the self-check can test it without mini or Harbor).

Thresholds are the starting values of note 04 §3; tune them on the tuning tasks, then freeze.
"""

import re
import shlex
from collections import Counter, deque

from harness import texts

REASONING_KEYS = ("reasoning", "reasoning_content", "reasoning_details", "thinking_blocks")

TEST_CMD = re.compile(
    r"\b(pytest|py\.test|python3?\s+-m\s+(pytest|unittest)|go\s+test|tox|nox|make\s+(test|check)|"
    r"uv\s+run\s+(python\s+-m\s+)?pytest)\b"
)
# Commands whose effect lives outside the repo tree; replayed in order when a run is resumed (note 09 §3).
ENV_MUTATING = re.compile(
    r"\b(pip3?\s+install|python3?\s+-m\s+pip\s+install|uv\s+(pip\s+install|add|sync)|poetry\s+(add|install)|"
    r"go\s+(get|install|mod\s+(download|tidy|vendor))|(npm|pnpm|yarn)\s+(i|install|add)|apt-get\s+install|"
    r"conda\s+install)\b"
)


def normalize_command(cmd: str) -> str:
    return " ".join(cmd.split())


def last_line(output: str) -> str:
    lines = [ln.strip() for ln in output.strip().splitlines() if ln.strip()]
    return lines[-1][:300] if lines else ""


def middle_truncate(text: str, max_chars: int) -> str:
    if len(text) <= max_chars:
        return text
    half = max_chars // 2
    return f"{text[:half]}\n[... {len(text) - 2 * half} chars elided ...]\n{text[-half:]}"


def tail(text: str, max_chars: int) -> str:
    return text if len(text) <= max_chars else "[...]\n" + text[-max_chars:]


# --- diffs ---------------------------------------------------------------------------------------------------------

def parse_hunks(diff: str, bucket: int = 20) -> dict[tuple[str, int], str]:
    """Map (file, old_start // bucket) -> hunk text. Keys are stable while the agent keeps editing one region,
    because every snapshot diffs against the same base commit."""
    hunks: dict[tuple[str, int], str] = {}
    file, key, lines = "", None, []
    for line in diff.splitlines():
        if line.startswith("diff --git "):
            if key:
                hunks[key] = "\n".join(lines)
            file, key, lines = line.split(" b/", 1)[-1], None, []
        elif line.startswith("@@"):
            if key:
                hunks[key] = "\n".join(lines)
            m = re.match(r"@@ -(\d+)", line)
            key, lines = (file, int(m.group(1)) // bucket if m else 0), []
        elif key:
            lines.append(line)
    if key:
        hunks[key] = "\n".join(lines)
    return hunks


def changed_files(diff: str) -> list[str]:
    return [ln.split(" b/", 1)[-1] for ln in diff.splitlines() if ln.startswith("diff --git ")]


def hunk_ranges(diff: str, pad: int = 20) -> list[tuple[str, int, int]]:
    """(file, first, last) line ranges in the *new* file around every hunk, for the advisor's code context."""
    out, file = [], ""
    for line in diff.splitlines():
        if line.startswith("+++ "):
            file = line[6:] if line.startswith("+++ b/") else ""
        m = re.match(r"@@ -\d+(?:,\d+)? \+(\d+)(?:,(\d+))? @@", line)
        if m and file:
            start, length = int(m.group(1)), int(m.group(2) or 1)
            out.append((file, max(1, start - pad), start + length + pad))
    return out


def parse_untracked(listing: str) -> dict[str, str]:
    """`git hash-object --stdin-paths | paste` output ("<sha> <path>" per line) -> {path: sha}."""
    out = {}
    for line in listing.splitlines():
        sha, _, path = line.partition(" ")
        if path:
            out[path] = sha
    return out


# --- planner trigger: does a command write to a tracked file? -------------------------------------------------------

_HEREDOC = re.compile(r"<<-?\s*['\"]?(\w+)['\"]?[^\n]*\n(.*?\n)?\s*\1\s*(\n|$)", re.S)
_PY_WRITE = re.compile(
    r"open\(\s*['\"]([^'\"]+)['\"]\s*,\s*['\"](?:w|a|r\+|w\+|a\+|wb|ab)['\"]"
    r"|Path\(\s*['\"]([^'\"]+)['\"]\s*\)\s*\.\s*write_(?:text|bytes)"
)
_REDIRECT = re.compile(r"(?<![0-9&<>])>>?\s*([^\s;&|<>()]+)")


def _strip_heredoc_bodies(cmd: str) -> str:
    # keep the line that opens the heredoc (it carries the redirect target), drop the body
    return _HEREDOC.sub(lambda m: m.group(0).split("\n", 1)[0] + "\n", cmd)


def _norm_path(p: str, repo: str) -> str:
    p = p.strip("'\"")
    if repo and p.startswith(repo.rstrip("/") + "/"):
        p = p[len(repo.rstrip("/")) + 1:]
    return p[2:] if p.startswith("./") else p


def mentioned_paths(cmd: str, tracked: set[str], repo: str) -> list[str]:
    """Tracked files named in a command, in order (advisor code context and exploration digest)."""
    out = []
    for tok in re.split(r"[\s;|&<>()=,:'\"]+", cmd):
        p = _norm_path(tok, repo)
        if p in tracked and p not in out:
            out.append(p)
    return out


def tracked_write(cmd: str, tracked: set[str], repo: str) -> bool:
    """Heuristic from note 05 §5; the caller falls back to "tracked diff became non-empty" for misses."""

    def norm(p: str) -> str:
        return _norm_path(p, repo)

    flat = _strip_heredoc_bodies(cmd)
    if re.search(r"\bpython[0-9.]*\b", flat):  # only bodies Python runs, not `cat <<EOF > script.py`
        for m in _PY_WRITE.finditer(cmd):
            if norm(m.group(1) or m.group(2)) in tracked:
                return True
    if any(norm(t) in tracked for t in _REDIRECT.findall(flat)):
        return True
    for seg in re.split(r"&&|\|\||[;|\n]", flat):
        try:
            toks = shlex.split(seg)
        except ValueError:
            toks = seg.split()
        if not toks:
            continue
        paths = [norm(t) for t in toks[1:] if not t.startswith("-")]
        head = toks[0]
        if head == "patch" or (toks[:2] == ["git", "apply"] and "--check" not in toks and "--stat" not in toks):
            return True
        if head in ("sed", "perl") and any(t.startswith("-") and "i" in t for t in toks[1:]):
            if any(p in tracked for p in paths):
                return True
        if head == "tee" and any(p in tracked for p in paths):
            return True
        if head in ("cp", "mv", "install") and paths and paths[-1] in tracked:
            return True
    return False


# --- stuck / thrash detectors ---------------------------------------------------------------------------------------

class Detectors:
    """Note 04 §3. `step()` both detects and decides, so replaying the logged step records rebuilds the exact state
    on resume. Each detector fires at most once per run, at most one fires per step, at most `max_nudges` in total."""

    ORDER = ("format", "context", "error_loop", "repeat", "thrash", "no_progress")

    def __init__(self, max_nudges=3, repeat_n=3, repeat_window=6, error_n=3, no_progress_n=15, thrash_n=3):
        self.max_nudges, self.repeat_n, self.error_n = max_nudges, repeat_n, error_n
        self.no_progress_n, self.thrash_n = no_progress_n, thrash_n
        self.fired: list[str] = []
        self.recent: deque[list[str]] = deque(maxlen=repeat_window)
        self.err_sig, self.err_count, self.consec_format = "", 0, 0
        self.diff_sha, self.first_edit, self.last_change = "", None, 0
        self.hunks: dict = {}
        self.rewrites: Counter = Counter()
        self.pass_sha = None

    def step(self, step: int, actions: list[dict], diff_sha: str, diff: str,
             format_error: bool = False, context_frac: float = 0.0) -> str | None:
        hits = set()
        if format_error:
            self.consec_format += 1
            if self.consec_format >= 2:
                hits.add("format")
            return self._decide(hits)
        self.consec_format = 0
        if context_frac > 0.7:
            hits.add("context")

        self.recent.append([normalize_command(a["command"]) for a in actions])
        counts = Counter(c for cmds in self.recent for c in cmds)
        if counts and max(counts.values()) >= self.repeat_n:
            hits.add("repeat")

        sig = next((a["last_line"] for a in actions if a["returncode"] not in (0, None) and a["last_line"]), "")
        self.err_count = self.err_count + 1 if sig and sig == self.err_sig else (1 if sig else 0)
        self.err_sig = sig
        if self.err_count >= self.error_n:
            hits.add("error_loop")

        if diff_sha != self.diff_sha:
            if diff.strip() and self.first_edit is None:
                self.first_edit = step
            new = parse_hunks(diff)
            for key in set(new) | set(self.hunks):
                if key in self.hunks and new.get(key) != self.hunks[key]:
                    self.rewrites[key] += 1
            self.hunks, self.diff_sha, self.last_change = new, diff_sha, step
        if self.first_edit is not None and step - self.last_change >= self.no_progress_n:
            hits.add("no_progress")
        if self.rewrites and max(self.rewrites.values()) >= self.thrash_n:
            hits.add("thrash")
        for a in actions:
            if a.get("is_test"):
                if a["returncode"] == 0:
                    self.pass_sha = diff_sha
                elif self.pass_sha is not None and diff_sha != self.pass_sha:
                    hits.add("thrash")
        return self._decide(hits)

    def _decide(self, hits: set[str]) -> str | None:
        if len(self.fired) >= self.max_nudges:
            return None
        for name in self.ORDER:
            if name in hits and name not in self.fired:
                self.fired.append(name)
                return name
        return None


# --- history elision ------------------------------------------------------------------------------------------------

def next_watermark(n_calls: int, watermark: int, every: int, keep: int = 0) -> int:
    """Chunked masking (note 04 §2): every `every` steps, hide outputs older than the last `keep` steps (0 = `every`).
    The prompt prefix then changes once per chunk, so provider prompt caching keeps working in between. A larger
    `every` than `keep` elides less often, in bigger chunks: fewer prefix-cache misses (notes/12 §10, fix 4)."""
    keep = keep or every
    if n_calls >= every + keep and n_calls % every == 0:
        return max(watermark, n_calls - keep)
    return watermark


def elided_view(messages: list[dict], watermark: int, drop_reasoning: bool = True) -> list[dict]:
    """The message list sent to the model. Stored messages stay complete (trajectory, resume)."""
    out = []
    for m in messages:
        extra = m.get("extra") or {}
        step = extra.get("step", 0)
        if not 0 < step <= watermark:
            out.append(m)
        elif m.get("role") == "assistant":
            out.append({k: v for k, v in m.items() if k not in REASONING_KEYS} if drop_reasoning else m)
        elif extra.get("harness") == "state":
            out.append({**m, "content": texts.ELIDED_STATE})
        elif m.get("role") == "tool" or extra.get("interrupt_type") == "FormatError":
            body = extra.get("raw_output", m.get("content") or "")
            out.append({**m, "content": texts.ELIDED_OUTPUT.format(step=step, lines=len(body.splitlines()))})
        else:
            out.append(m)
    return out


def budget_line(step, max_steps, cost, max_cost, elapsed_s, max_s) -> str:
    """`max_s=None` leaves time out: on EVREN the time limit is a safety stop, not a budget."""
    frac = max(step / max_steps, cost / max_cost, elapsed_s / max_s if max_s else 0)
    line = (texts.BUDGET_LINE if max_s else texts.BUDGET_LINE_NO_TIME).format(
        step=step, max_steps=max_steps, cost=cost, max_cost=max_cost, minutes=int(elapsed_s // 60),
        max_minutes=int((max_s or 0) // 60))
    if frac >= 0.9:
        return line + texts.BUDGET_SUBMIT_NOW
    if frac >= 0.7:
        return line + texts.BUDGET_WRAP_UP
    return line


# --- advisor post-filter --------------------------------------------------------------------------------------------

_FENCE = re.compile(r"```.*?(```|$)", re.S)
_INLINE = re.compile(r"`([^`\n]{41,})`")


def strip_code(text: str) -> tuple[str, int]:
    """Delete fenced code blocks and inline code spans longer than 40 chars (note 05 §4). Returns (text, deleted)."""
    clean = _INLINE.sub("[code removed]", _FENCE.sub("[code removed]", text))
    deleted = len(text) - len(clean) + clean.count("[code removed]") * len("[code removed]")
    return clean.strip(), deleted
