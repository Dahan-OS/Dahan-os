# Google Business Profile: local posts

Auth: OAuth 2.0 Bearer token, scope `https://www.googleapis.com/auth/business.manage`. The Business Profile APIs need access approval (request form in Google Cloud console) before calls return data.

Create: `POST https://mybusiness.googleapis.com/v4/accounts/{accountId}/locations/{locationId}/localPosts`
```json
{"languageCode":"en-US","summary":"…","topicType":"STANDARD",
 "media":[{"mediaFormat":"PHOTO","sourceUrl":"https://…"}],
 "callToAction":{"actionType":"LEARN_MORE","url":"https://…"}}
```
Find IDs: `GET https://mybusinessaccountmanagement.googleapis.com/v1/accounts`, then `GET https://mybusinessbusinessinformation.googleapis.com/v1/accounts/{id}/locations?readMask=name,title`.
Limits: summary 1500 chars, photos only, no scheduling. CTA types: BOOK, ORDER, SHOP, LEARN_MORE, SIGN_UP, CALL.

Reviews: `GET …/v4/accounts/{a}/locations/{l}/reviews?pageSize=50&orderBy=updateTime desc`; a review with `reviewReply` is answered.
Reply: `PUT …/v4/{review.name}/reply` body `{"comment": "…"}` (same call edits an existing reply).
