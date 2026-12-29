# Reel learning log

Reels sent in for ideas on growing the Dahan-OS ecosystem. Each entry has what the
reel actually says (pulled from its transcript and caption), the tools it names
(checked on GitHub), and what we would need to learn to use it.

See `repos.md` for what is switched on and what still needs a decision.

---

## 1. Repo safety scanner (do this first)

- Reel: https://www.instagram.com/reel/DdkERWoS28n/ (@jens.heitmann, Sep 21 2026, ~119K views)
- Tool: **NVIDIA/SkillSpector** (https://github.com/NVIDIA/SkillSpector, ~30K stars, active)
  Security scanner for Claude Code, Codex and MCP skills. It looks for prompt
  injection, data exfiltration, malicious patterns and supply-chain risks before
  you install something.

**What the reel says to do**
1. Install SkillSpector.
2. Turn it into hooks that run a scan whenever Claude Code is about to clone a
   GitHub repo or install a skill. In Claude Code these are `PreToolUse` hooks.
3. Tune it down. Out of the box it is very sensitive and blocks almost
   everything. Set it to stop only on high-severity prompt injection,
   supply-chain attacks and known malware, so normal repos pass.

**What we need to learn**
- How Claude Code hooks work (`PreToolUse`, matching `git clone` / plugin and skill installs).
- SkillSpector's CLI: how to scan a repo URL and how to set severity thresholds.
- Where the hook lives: this repo's `.claude/settings.json` (only this project)
  or user settings (every project).

**Why it matters for us:** every other reel in this log means installing
someone else's GitHub repo. This is the safety layer for all of them.

**Gap:** the reel shows its setup prompt on screen, and the transcript doesn't
capture it. We'd write our own instead.

---

## 2. AI video editor that learns editing styles

- Reel: https://www.instagram.com/reel/Dg6L_6wx5ud/ (@jens.heitmann, Dec 13 2026, ~73K views)
- Tools:
  - **heygen-com/hyperframes** (https://github.com/heygen-com/hyperframes, ~110K stars, active)
    Open-source AI video editor by HeyGen. It edits your own footage with Claude
    Code: you write HTML and it renders MP4. It has a large library of editing
    skills and a timeline to drag, trim, split and resize clips.
  - **NiazMorshed2007/reanimate** (https://github.com/NiazMorshed2007/reanimate, ~4K stars)
    A Claude Code skill that reverse-engineers an animation frame by frame
    (caption pops, zooms) and checks that its copy moves the same as the original.

**What the reel says to do (3 systems)**
1. HyperFrames: gives Claude Code expert video-editing ability.
2. ReAnimate: give it a reel whose edit you like, and it rebuilds that move.
3. A "project framework": one library of saved moves plus B-roll. After each
   video, Claude Code writes down every edit decision, and a note only becomes a
   rule once you approve it. The reel doesn't name a repo for this. It's a
   setup you build yourself.

**What we need to learn**
- HyperFrames basics: project layout, the HTML-to-MP4 render, running it locally.
- ReAnimate: feeding it a reference clip and saving the result as a reusable move.
- Designing the moves/B-roll library and the "approve before it becomes a rule"
  notes file.

**Fit for us:** good for Prime Five / Dahan project walkthroughs and
before/after reels. It renders on your own computer, so it belongs on your
machine, not in a cloud session. It overlaps with StoryCut and OpusClip, which
are already connected. Decide whether we want full control (HyperFrames) or
quick auto-clips (StoryCut/OpusClip).

---

## 3. Nine open-source tools

- Reel: https://www.instagram.com/reel/DezCrecDDSm/ (@think_macro_)
- The list came from a screenshot of the caption. Decisions for all nine are in
  `repos.md`; how to use the three we applied is in `how-to-use-the-new-agents.md`.

---

## Pattern to watch for

The first two reels are from the same creator and follow one format: "share this reel to
Claude Code and watch it build" plus "comment a word for my guide." The reel is
the pitch, and the real setup is in the gated guide. We pull the tools and
steps from the transcript ourselves, then check each repo before installing.

---

## Downloaded and reviewed (Dec 19 2026)

All three repos are cloned into `repos/`. The folder is gitignored, so it isn't
pushed. Nothing has been installed or run.

| Repo | Size | What it needs | Install-time scripts | Notes |
|---|---|---|---|---|
| NVIDIA/SkillSpector | 20 MB | Python 3.12–3.13 (`uv tool install skillspector`) | none | Apache 2.0. 71 patterns in 17 categories, a 0–100 risk score, and an optional LLM second pass. It can scan a Git URL directly. |
| heygen-com/hyperframes | 396 MB | Node 22.19+ | none | Apache 2.0. Ships Claude Code skills: `/hyperframes`, `/reverse-any-video`, `/style-sampling`, `/slideshow`, `/figma`. It also has a free Studio app and a browser version. |
| NiazMorshed2007/reanimate | 71 MB | Bun 1.1+, macOS/Linux | none | MIT. The first run downloads about 250 MB (ffmpeg-static and Playwright Chromium, both standard npm packages). It's built for web animations (CSS, GSAP, three.js) more than social-video edits. |

Finding: for copying an editing style from a reel, HyperFrames' own
`/reverse-any-video` skill is the closer fit. reanimate is mostly for cloning
website animations.

---

## SkillSpector installed and wired in (Dec 19 2026)

- Installed with `uv tool install --python 3.13 skillspector` (v2.14.0).
- Hook: `.claude/hooks/scan-before-install.py`, registered in `.claude/settings.json`
  as a `PreToolUse` hook on Bash. It runs before `git clone` from GitHub,
  `npx skills add owner/repo` and `claude plugin install owner/repo`.
- It shallow-clones the repo to a temp folder and scans only what Claude Code
  would load (SKILL.md folders, plugin, hooks and agent folders), so it takes
  about 15 s for a small repo and about 2 min for HyperFrames.
- **Fixed Dec 29:** the first version scanned at most 6 folders per repo and did
  not say so. It now scans every agent folder and always reports how much of the
  repo it covered. Tested with a clean repo (allowed) and SkillSpector's
  malicious sample placed ninth of nine folders (blocked).
- It blocks only on strong signals (malware signatures, remote code execution,
  obfuscation, typosquatting, secrets or files sent to the network, direct
  prompt injection). Noisy rules (HTML comments, `.env` mentions) become a
  heads-up.

Test results:
| Test | Result |
|---|---|
| reanimate | passed (13 s) |
| heygen-com/hyperframes | passed with heads-ups (103 s). All were false alarms: HTML comments, and code that protects against `.npmrc` |
| SkillSpector's own malicious sample skill | **blocked** (harmful-content injection, env-variable harvesting) |

Lesson: out of the box SkillSpector says "DO NOT INSTALL" even for safe repos,
because it counts "couldn't fully inspect a file" as HIGH. That's why the
filter matters, exactly as the reel said.

Limitation: SkillSpector is installed in this cloud container only. A new
session won't have it until it's added to the environment's setup script.
Until then, the hook warns "not scanned" and lets the install through.
