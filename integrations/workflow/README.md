# Lead intake

```
website form / Zapier ──POST /lead──┐
form-notification email (.eml) ─────┼─> parse ─> clean + classify + score ─> local log (JSONL)
JSON file ──────────────────────────┘                                     ├─> Notion Leads row (deduped by email/phone)
                                                                          └─> Gmail DRAFT follow-up (never sent)
```

```bash
cp examples/workflow.example.toml workflow.toml      # fill in Notion database id
.venv/bin/dahan-os lead tests/fixtures/squarespace_lead.eml           # dry run, shows score + draft
.venv/bin/dahan-os lead lead.json --live                              # files it
LEAD_WEBHOOK_SECRET=… .venv/bin/dahan-os serve --port 8080 --live     # webhook for Zapier/forms
```

**Parsing** accepts any form's key names (`Your Email`, `Tell us about your project`, nested `Name.first`),
and form-notification emails (`Label: value` lines; the lead's address comes from Reply-To, not the website's From).

**Classification**: project type (ADU, new build, addition, commercial, remodel, design/permits, repair),
budget (the top of a range; in free text it needs `$` or k/M so a zip code isn't read as a budget),
service area (LA neighborhoods + 90xxx/91xxx), "start soon" signals, spam (SEO/crypto pitches, link-stuffed, no contact info).

**Score** (0–100): phone 20, email 10, budget ≥$100k 20 / ≥$500k 30, project type 10–20, soon 15, in area 10, detail 5. Spam = 0.

**Follow-up draft** asks only for what the lead didn't give (address, scope, timing, budget).

## Notion setup
1. notion.so/my-integrations → new internal integration → copy the secret into `.secrets.env` as `NOTION_TOKEN=…`.
2. Create a **Leads** database with: Name (title), Email (email), Phone (phone), Project type (select),
   Budget (number), Score (number), Source (select), Status (select: New, Spam, …), Message (text),
   Received (date), Location (text). Different names → `[notion.properties]` in workflow.toml.
3. Database `···` → Connections → add the integration. Put its id in `workflow.toml`.

Network: `api.notion.com` isn't in the cloud environment's allowlist yet (20-host cap). Run live Notion
filing from your computer, or swap a host into the Dahan-os environment.

## Gmail drafts
`dahan-os auth google --scopes gmail --name gmail` (on your computer) saves `GOOGLE_REFRESH_GMAIL`.
Scope is `gmail.compose`: drafts only; this code has no send path.

## Zapier hookup
Zap: *Squarespace Forms → New Form Submission* → *Webhooks by Zapier → POST* to `https://<host>/lead`,
payload type JSON, header `X-Dahan-Secret: <LEAD_WEBHOOK_SECRET>`. The server needs a public URL
(a small VM, Fly.io, or a Cloudflare tunnel from your machine).
