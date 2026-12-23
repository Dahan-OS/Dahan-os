# Integration map

Where Dahan OS can reach each platform today, and through what. Repo is public:
keep account IDs, tokens, emails and captured traffic out of git.

## Social

| Platform | Accounts | Path in | Read | Write |
|---|---|---|---|---|
| Facebook Pages | Prime Five Homes, Dream Builders Project, Mayer Dahan | Windsor.ai `facebook_organic`; Buffer; Zapier | insights, posts | posts, photos, reels, stories, comment replies, Messenger |
| Instagram | dbpla (Windsor); primefivehomes (Buffer) | Windsor.ai `instagram`; Buffer; Zapier | media, comments | image/carousel/video/story, comments, DMs |
| Instagram primefivehomes on Windsor | — | **inactive, needs sign-in again** | | |
| YouTube | two Prime Five Google accounts | Windsor.ai `youtube`; Zapier | analytics | upload, metadata, thumbnails, playlists, comments |
| X (Twitter) | MayerDahan | Buffer | — | posts (queue) |
| Google Business Profile | Prime Five Homes | Windsor.ai; Porter | profile, reviews | local posts, review replies, hours, services |
| TikTok | — | small-business plugin (failed to connect: proxy) | | |

Buffer free plan: 3 channels, 10 scheduled posts, 0 API credits.

## Analytics / SEO

| Source | Path in |
|---|---|
| GA4 (Prime Five Homes) | Windsor.ai, Porter |
| Search Console (primefivehomes.com) | Windsor.ai, Porter |

## Workflow

| Tool | Status |
|---|---|
| Zapier | connected (Gmail, FB Pages, IG Business, YouTube, Squarespace Forms, Wave) |
| Notion, Gmail, Google Drive/Calendar, Dropbox, Canva | connected |
| HubSpot, Slack, Trello, monday, QuickBooks, Stripe, Square, Zoom... | plugin servers blocked by session network allowlist |

## Status

Social publisher: see `integrations/social/README.md`.

## Approach

1. Prefer official APIs (Graph API, YouTube Data API, GBP API) with our own OAuth apps.
2. Where docs are thin, map endpoints from our own logged-in traffic (HAR export or
   mitmproxy) into `captures/` (gitignored), then write the spec in `social/` or `workflow/`.
3. No bypassing auth, rate limits or anti-bot measures; no scraping other people's accounts.
