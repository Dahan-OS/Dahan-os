# Dahan-OS

Automation for Prime Five Homes, Dahan Properties and The Dream Builders Project.

| Command | What it does | Writes? |
|---|---|---|
| `dahan-os post <post.toml>` | one post to FB / IG / YouTube / Business Profile | `--live` only |
| `dahan-os queue list\|run` | publish due posts from `content/queue/`, never twice | `--live` only |
| `dahan-os plan <brief.toml>` | project brief → dated queue files | local files |
| `dahan-os inbox [--unanswered]` | comments + reviews across accounts | read-only |
| `dahan-os reply <acct> <ref> "text"` | answer a comment or review | `--live` only |
| `dahan-os stats` | recent post likes/comments/shares | read-only |
| `dahan-os lead <file>` | clean, score, file a lead; draft a follow-up | `--live` only, drafts never sent |
| `dahan-os serve` | webhook receiver for form leads | `--live` only |
| `dahan-os auth meta\|meta-check\|google` | get and check tokens into `.secrets.env` | local file |
| `python tools/har_map.py x.har` | endpoint map from your own browser traffic | — |

```bash
python3 -m venv .venv && .venv/bin/pip install -e '.[dev]' && .venv/bin/pytest -q
```

- Platform notes and setup: [`integrations/`](integrations/README.md) · [social](integrations/social/README.md) · [lead intake](integrations/workflow/README.md)
- Secrets: `.secrets.env`, `accounts.toml`, `workflow.toml`, `content/` are gitignored. This repo is public.
