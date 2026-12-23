# Social

```bash
python3 -m venv .venv && .venv/bin/pip install -e '.[dev]'
cp examples/accounts.example.toml accounts.toml     # or generate it: dahan-os auth meta
```

## Day to day
| Do | Command |
|---|---|
| Plan a project's posts | `dahan-os plan examples/brief.example.toml` → files in `content/queue/` |
| See what's scheduled | `dahan-os queue list` |
| Publish what's due | `dahan-os queue run --live` (cron / the `post-queue` GitHub workflow) |
| Clear a `check` item | look at the account, then `dahan-os queue resolve --file F --target T --posted <id>` or `--retry` |
| One-off post | `dahan-os post post.toml --live` |
| What needs a reply | `dahan-os inbox --unanswered` |
| Reply | `dahan-os reply primefive_fb <ref> "Thanks!" --live` (ref from `inbox --json`) |
| How posts did | `dahan-os stats` |

Everything that writes is a dry run without `--live`; dry runs print each request (tokens shown as `***`).

## What the publisher does for you
- Checks each platform's rules first (caption length, 30 IG hashtags, IG needs media, GBP photos only, YouTube title).
- Converts **Dropbox** (`?dl=0` → `?raw=1`) and **Google Drive** share links into direct file URLs Meta/Google can fetch.
- Adds `utm_source=<platform>&utm_medium=organic_social&utm_campaign=<campaign>` to the link and to the same link inside the caption, unless it already has UTM params. `utm = false` in a post file turns it off.
- One target failing doesn't stop the rest.

## How the queue avoids double posts
- **One run at a time** (lock file); a second run exits.
- **Unclear failures are parked, not retried.** A timeout, dropped connection or 5xx *during the publishing request* may still have posted, so the item shows `check` until you `resolve` it. Clear failures (4xx, or errors before the publishing step) retry up to 3 times.
- **Keyed by content, not file name.** Renaming a file or re-running `plan` won't repost. To post identical content again on purpose, add `repeat = "any-label"` to the file.
- **Late posts are skipped** after 24h (`--max-late`, `--include-stale`), so downtime doesn't dump a backlog.
- A broken post file shows as `invalid` and doesn't stop the others.

Statuses: `pending` · `due` · `failed` (will retry) · `done` · `check` · `gave_up` · `stale` · `invalid`.

## Tokens (`.secrets.env`, gitignored, chmod 600)
| | How |
|---|---|
| Meta Pages + IG | Graph API Explorer user token with `pages_manage_posts, pages_read_engagement, pages_manage_engagement, instagram_basic, instagram_content_publish, instagram_manage_comments` → `META_APP_ID=… META_APP_SECRET=… META_USER_TOKEN=… dahan-os auth meta` saves non-expiring Page tokens and prints the accounts.toml entries |
| Check them | `dahan-os auth meta-check` (validity, expiry, scopes) |
| Google (YouTube, GBP, Gmail) | Desktop OAuth client → `dahan-os auth google --scopes youtube,gbp` on your computer; set `refresh_token_env` in accounts.toml |

## Platforms
| Platform | Code | Map | Reachable from the Dahan-os cloud env |
|---|---|---|---|
| Facebook Page | `social/meta.py` | meta.md | yes |
| Instagram | `social/meta.py` | meta.md | yes |
| YouTube | `social/google.py` | youtube.md | yes |
| Business Profile | `social/google.py` | gbp.md | yes |
| X, TikTok | not yet | | X API posting is paid; TikTok needs app audit |

## Mapping undocumented calls
DevTools → Network → "Save all as HAR" on your own logged-in session, save under `integrations/captures/` (gitignored):
```bash
python3 tools/har_map.py integrations/captures/session.har --host facebook.com > integrations/social/map-<name>.md
```
Keeps only methods, path templates and key names; values, cookies and tokens are dropped.
