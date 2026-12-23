# Meta: Facebook Pages + Instagram (Graph API)

Base: `https://graph.facebook.com/{version}` (videos: `graph-video.facebook.com`). Version via `META_GRAPH_VERSION`, default v23.0.
Auth: long-lived **Page access token** as `access_token` (form field). One token covers the Page and its linked IG business account.
Permissions: `pages_manage_posts`, `pages_read_engagement`, `instagram_basic`, `instagram_content_publish`; for inbox replies also `pages_manage_engagement`, `instagram_manage_comments`. Live use on other people's Pages needs App Review; your own Pages work in Development mode while you're an app admin.

## Facebook Page
| Action | Call | Notes |
|---|---|---|
| Text / link post | `POST /{page-id}/feed` message, link | |
| Single photo | `POST /{page-id}/photos` url, message | returns `post_id` |
| Multi-photo | `POST /{page-id}/photos` url, published=false (each) → `POST /{page-id}/feed` attached_media[n]={"media_fbid":id} | |
| Video | `POST graph-video…/{page-id}/videos` file_url, description | |
| Schedule | add published=false, scheduled_publish_time=unix | 10 min to 30 days ahead |

## Instagram (content publishing)
1. `POST /{ig-user-id}/media` image_url **or** video_url + media_type=REELS, caption → container id
2. `GET /{container-id}?fields=status_code` until `FINISHED` (`ERROR`/`EXPIRED` = fail)
3. `POST /{ig-user-id}/media_publish` creation_id → media id

Carousel: step 1 per item with is_carousel_item=true, then a parent container media_type=CAROUSEL children=id1,id2…
Limits: media must be a public URL; caption 2200 chars, 30 hashtags; carousel up to 10; ~50 API posts per 24h per account (check `GET /{ig-user-id}/content_publishing_limit`). No API scheduling: run at post time.

## Getting the token
1. developers.facebook.com → create app (type Business) → add Facebook Login for Business + Instagram.
2. Graph API Explorer → user token with the permissions above → `GET /me/accounts` gives each Page's token.
3. Exchange for long-lived: `GET /oauth/access_token?grant_type=fb_exchange_token&client_id=…&client_secret=…&fb_exchange_token=…`, then re-read `/me/accounts`. Page tokens from a long-lived user token don't expire.
4. IG id: `GET /{page-id}?fields=instagram_business_account`.

## Reading and replying (inbox)
| Action | Call |
|---|---|
| Page posts + comments | `GET /{page-id}/posts?fields=id,permalink_url,created_time,comments.limit(50){id,from,message,created_time,comment_count}&since=unix` |
| Post counts | `GET /{page-id}/posts?fields=…,shares,reactions.summary(total_count).limit(0),comments.summary(total_count).limit(0)` |
| Reply to FB comment | `POST /{comment-id}/comments` message |
| IG media + comments | `GET /{ig-user-id}/media?fields=id,permalink,timestamp,comments.limit(50){id,username,text,timestamp,replies{username}}` |
| IG counts | `GET /{ig-user-id}/media?fields=like_count,comments_count,media_type,…` |
| Reply to IG comment | `POST /{ig-comment-id}/replies` message |
