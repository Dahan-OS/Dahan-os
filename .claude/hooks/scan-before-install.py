#!/usr/bin/env python3
"""PreToolUse hook: scan a GitHub repo with NVIDIA SkillSpector before Claude
Code clones it or installs it as a skill or plugin.

How it works:
  1. Spots `git clone <github url>`, `npx skills add owner/repo`, and
     `claude plugin install owner/repo` in a Bash command.
  2. Shallow-clones the repo into a temp folder (nothing is installed or run).
  3. Scans the parts Claude Code would actually load: folders with a SKILL.md,
     plugin folders, hooks and agent settings. If there are none, it scans the
     whole repo.
  4. BLOCKS (exit 2) only on HIGH/CRITICAL findings from strong-signal rules:
     known malware, remote code execution, obfuscation, typosquatting,
     credential or file exfiltration, direct prompt injection.
     Noisier threat rules (HTML comments, .env mentions, whitespace) only add a
     heads-up for Claude. Everything else passes silently.

If SkillSpector is missing or a scan fails, it says so and allows the command.
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor

# Strong signals: block on HIGH/CRITICAL.
BLOCK_RULES = re.compile(
    r"^(YR\d+|SC2|SC3|SC6|SC8|SC9|TT3|TT4|TT5|E2|E4|P1|P3|P5|TP[123]|BH2|MP1|AST8|AST9)$"
)
# Threat-shaped but noisy in practice: warn only.
WARN_RULES = re.compile(r"^(P2|P4|P6|P7|P8|P9|PE3|E1|E3|SC10|TP4|BH1|BH4|RA2)$")
SEVERE = {"HIGH", "CRITICAL"}
TOTAL_BUDGET = 270  # seconds; the hook timeout in settings.json is 300
WORKERS = 6


def targets(command: str):
    found = []
    for m in re.finditer(r"git\s+clone\b[^\n;&|]*?((?:https://|git@)github\.com[:/][\w.-]+/[\w.-]+)", command):
        found.append(m.group(1))
    for m in re.finditer(r"(?:npx\s+(?:-y\s+)?skills|claude\s+plugin(?:\s+marketplace)?)\s+(?:add|install)\s+([\w.-]+/[\w.-]+)", command):
        found.append("https://github.com/" + m.group(1))
    out = []
    for u in found:
        u = re.sub(r"\.git$", "", u.replace("git@github.com:", "https://github.com/"))
        if u not in out:
            out.append(u)
    return out


def scan_targets(root: str):
    """Every folder Claude Code would load from this repo, with no cap.

    `hooks`, `agents` and `commands` only count at the repo root or beside a
    `.claude-plugin` folder. Elsewhere those names are ordinary app code.
    """
    picks = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d not in (".git", "node_modules", "dist", "build"))
        name = os.path.basename(dirpath)
        parent = os.path.dirname(dirpath)
        is_plugin_part = name in ("hooks", "agents", "commands") and (
            parent == root or os.path.isdir(os.path.join(parent, ".claude-plugin")))
        # A SKILL.md at the root means the whole repo is one skill.
        if "SKILL.md" in filenames or name in (".claude-plugin", ".claude") or is_plugin_part:
            picks.append(dirpath)
            dirnames[:] = []
    return picks or [root]


def count_files(path):
    return sum(len(f) for r, _, f in os.walk(path) if ".git" not in r.split(os.sep))


def run_scan(exe, path, timeout):
    proc = subprocess.run(
        [exe, "scan", path, "--no-llm", "--format", "json"],
        capture_output=True, text=True, timeout=timeout,
    )
    start = proc.stdout.find("{")
    if start < 0:
        raise RuntimeError((proc.stderr.strip().splitlines() or ["no report"])[-1])
    return json.loads(proc.stdout[start:])


def fmt(i, base):
    loc = (i.get("location") or {}).get("file") or ""
    return f"  - [{i.get('severity')}] {i.get('id')} {i.get('pattern', '')} ({base}/{loc})"


def main():
    try:
        data = json.load(sys.stdin)
    except Exception:
        return 0
    urls = targets((data.get("tool_input") or {}).get("command") or "")
    if not urls:
        return 0

    exe = shutil.which("skillspector") or os.path.expanduser("~/.local/bin/skillspector")
    if not os.path.exists(exe):
        print(json.dumps({"systemMessage": "SkillSpector is not installed, so this repo was NOT scanned. "
                          "Install: uv tool install --python 3.13 skillspector"}))
        return 0

    deadline = time.time() + TOTAL_BUDGET
    blocks, warns, notes = [], [], []
    for url in urls:
        tmp = tempfile.mkdtemp(prefix="skillspector-")
        try:
            subprocess.run(["git", "clone", "-q", "--depth", "1", url, tmp + "/r"],
                           capture_output=True, timeout=120, check=True)
            root = tmp + "/r"
            paths = scan_targets(root)
            done, failed = [], []

            def one(path):
                left = deadline - time.time()
                if left < 5:
                    raise TimeoutError("out of time")
                return run_scan(exe, path, left)

            with ThreadPoolExecutor(WORKERS) as pool:
                jobs = [(p, pool.submit(one, p)) for p in paths]
                for path, job in jobs:
                    rel = os.path.relpath(path, root)
                    try:
                        report = job.result()
                    except Exception as e:
                        failed.append(f"{rel} ({type(e).__name__})")
                        continue
                    done.append(path)
                    for i in report.get("issues", []):
                        if i.get("severity") not in SEVERE:
                            continue
                        rid = i.get("id", "")
                        if BLOCK_RULES.match(rid):
                            blocks.append(fmt(i, rel))
                        elif WARN_RULES.match(rid):
                            warns.append(fmt(i, rel))
            # Always state coverage, so a pass is never mistaken for a full review.
            notes.append(f"{url}: scanned {len(done)} of {len(paths)} agent folders, "
                         f"{sum(map(count_files, done))} of {count_files(root)} files in the repo. "
                         "Files outside those folders were NOT scanned.")
            if failed:
                notes.append(f"{url}: NOT scanned: " + ", ".join(failed[:20]))
        except Exception as e:
            notes.append(f"{url}: could not download for scanning ({e})")
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    if blocks:
        print("BLOCKED by SkillSpector: high-severity threat found. Show these findings to the "
              "user in plain words and ask before going further.\n" + "\n".join(blocks[:15]), file=sys.stderr)
        return 2

    msg = []
    if warns:
        msg.append("SkillSpector heads-up (not blocked; often false alarms, glance at them):\n" + "\n".join(warns[:10]))
    if notes:
        msg.append("SkillSpector notes:\n" + "\n".join(notes))
    if msg:
        print(json.dumps({
            "systemMessage": "SkillSpector: nothing blocked. " + " ".join(notes)[:400],
            "hookSpecificOutput": {"hookEventName": "PreToolUse", "additionalContext": "\n\n".join(msg)},
        }))
    return 0


if __name__ == "__main__":
    sys.exit(main())
