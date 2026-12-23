# Social publishing

```bash
python3 -m venv .venv && .venv/bin/pip install -e '.[dev]'
cp examples/accounts.example.toml accounts.toml   # fill in IDs (gitignored)
export META_TOKEN_PRIMEFIVE=… GOOGLE_TOKEN_PRIMEFIVE=…
.venv/bin/dahan-os post examples/post.example.toml            # dry run: prints every request
.venv/bin/dahan-os post examples/post.example.toml --live     # sends
```
Checks run before anything is sent (caption length, hashtag count, media rules). One target failing doesn't stop the rest.

| Platform | Code | Map | Live from this cloud session |
|---|---|---|---|
| Facebook Page | `src/dahan_os/social/meta.py` | meta.md | no, graph.facebook.com not allowlisted |
| Instagram | `meta.py` | meta.md | no, same host |
| YouTube | `google.py` | youtube.md | yes |
| Business Profile | `google.py` | gbp.md | yes |
| X, TikTok | not yet | | hosts blocked; X API posting is paid |

## Mapping undocumented calls
Use the browser's DevTools → Network → "Save all as HAR" on your own logged-in session, save under `integrations/captures/` (gitignored), then:
```bash
python3 tools/har_map.py integrations/captures/session.har --host facebook.com > integrations/social/map-<name>.md
```
The map keeps only methods, path templates and key names; values, cookies and tokens are dropped.
