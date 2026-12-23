# YouTube Data API v3

Auth: OAuth 2.0 Bearer token, scope `https://www.googleapis.com/auth/youtube.upload` (Google Cloud project → enable YouTube Data API v3 → OAuth client).

Upload (resumable):
1. `POST https://www.googleapis.com/upload/youtube/v3/videos?uploadType=resumable&part=snippet,status`
   headers `X-Upload-Content-Type: video/*`, `X-Upload-Content-Length`; JSON `{snippet:{title,description,categoryId}, status:{privacyStatus, publishAt?, selfDeclaredMadeForKids}}`
2. Response `Location` header = session URL → `PUT` the bytes → video resource with `id`.

Scheduling: `privacyStatus: private` + `publishAt` (ISO 8601).
Quota: 10,000 units/day by default; an upload costs ~1,600. Uploads from unverified API projects are locked private until the project passes Google's audit.
Category 26 = Howto & Style; 2 = Autos; 19 = Travel; pick per channel in accounts.toml.
