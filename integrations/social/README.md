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
| One-off post | `dahan-os post post.toml --live` |
| What needs a reply | `dahan-os inbox --unanswered` |
| Reply | `dahan-os reply primefive_fb <ref> "Thanks!" --live` (ref from `inbox --json`) |
| How posts did | `dahan-os stats` |

Everything that writes is a dry run without `--live`; dry runs print each request (tokens shown as `***`).

## What the publisher does for you
- Checks each platform's rules first (caption length, 30 IG hashtags, IG needs media, GBP photos only, YouTube title).
- Converts **Dropbox** (`?dl=0` → `?raw=1`) and **Google Drive** share links into direct file URLs Meta/Google can fetch.
- Adds `utm_source=<platform>&utm_medium=organic_social&utm_campaign=<campaign>` to the link and to the same link inside the caption, unless it already has UTM params. `utm = false` in a post file turns it off.
- One target failing doesn't stop the rest; the queue retries failures 3 times and never re-posts a target that succeeded.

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
