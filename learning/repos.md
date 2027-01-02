# GitHub repos for our agents

Picked for Prime Five Homes / Dahan Properties: estimating and proposals,
real estate deals, social content and video. Each was checked on GitHub
(real, active) and downloaded into `repos/` (gitignored). Only the OpenSEO and
Cal.com skills are switched on (Dec 29). Everything else is download only.

**Correction, Dec 29:** the first scan read at most 6 agent folders per repo, so
"passed" was too strong. The scanner now reads every agent folder, and the
results are below. Ordinary app code outside those folders is not scanned.

## Rescan results (Dec 29 2026, every agent folder)

| Repo | Agent folders | Block-level | Warnings | Read by hand |
|---|---|---|---|---|
| construction-agent-skills | 48 | 0 | 0 | |
| social-ai-team | 10 | 0 | 0 | |
| openseo | 9 | 0 | 0 | All 7 skills read: fine |
| openwhispr | 7 | 0 | 0 | Both agent skills read: fine |
| WeKnora | 4 | 0 | 0 | |
| cal.diy | 4 | 0 | 3 | Cal.com skill: most of it read, the rest skimmed, links checked. Fine |
| VoiceStudio | 5 | 0 | 1 | |
| hyperframes | 27 | 0 | 166 | Not all read |
| superpowers | 17 | 1 | 2 | Blocked item is a debugging code example: false alarm |
| skills-for-architects | 72 | 4 | 5 | Two of the four read: scripts loading their own files. Rest not read |
| marketingskills | 54 | 10 | 9 | Several read, looked like ordinary marketing text. Rest not read |
| anthropic-skills | 21 | 15 | 17 | One read, harmless. Rest not read: review before installing |
| chatwoot, openproject | none | n/a | n/a | App code only: NOT SCANNED |

No live check for known-vulnerable dependencies ran on any repo.

## The nine tools from the @think_macro_ reel

| Tool | Decision | Why |
|---|---|---|
| OpenSEO | **On** (`local-seo` agent) | Rankings, keywords, map position. Pay per lookup. The reel gave no link; this repo is the best match by name |
| Cal.com | **On** (`lead-booker` agent) | Booking site visits. Use the hosted service, not a self-run copy |
| OpenWhispr | **On, by hand** (`jobsite-reporter` agent) | Talk-to-text on a computer. Direct link to Claude is a paid plan |
| VoiceStudio | Later | Voice app that needs a Mac or graphics card |
| OpenProject | Later | Needs its own server; Claude link is a paid add-on |
| Chatwoot | Later | Shared inbox that needs its own server and database |
| WeKnora | Skip | Heavy, and Notion and Drive already do this |
| Open Higgsfield | Skip | No license, pay per video, uploads are public |
| Cap | **Blocked, not downloaded** | Its docs contain a download-and-run command. It is Cap's own installer, so probably harmless. Mayer decides |

## CLI-Anything (tested Jan 2 2027)

HKUDS/CLI-Anything (77K stars, Apache-2.0): lets an agent run desktop programs by typed commands.

- **Scanner:** blocked. Mayer approved a download for testing only. MacroCLI was left out because it records clicks and typing. The download is in the Jan 2 cloud container only, not in this repo.
- **Tested:** the LibreOffice add-on only, in a throwaway folder. Its own 180 tests passed.
- **Worked:** a simple proposal to PDF and Word, a plain sheet to Excel and CSV.
- **Failed:** every spreadsheet formula came out as an error (five ways tried), and its commands can add a table but not fill it in.
- **Decision:** do not use for estimates, budgets or proposals. The Word, Excel and PDF skills we already have cover this. Nothing was added to the agents.
- No other add-on has been reviewed or run. `pip` and `cli-hub` installs are not checked by our scanner hook, so ask Mayer before any.

## Downloaded Dec 19

| Repo | ★ | Skills | What it's for |
|---|---|---|---|
| anthropics/skills | 210K | 20 | Official Anthropic skills: Word, PDF, Excel and PowerPoint files for proposals, estimates and decks |
| obra/superpowers | 341K | 15 | Makes the agent plan, check and finish work step by step instead of winging it |
| coreyhaines31/marketingskills | 67K | 53 | Copywriting, SEO, ads, landing pages. Overlaps with marketing skills already in this setup |
| constructelligence-lab/construction-agent-skills | 41 | 46 | Construction estimating, scheduling, site and safety. Small, new project: test before relying on it |
| AlpacaLabsLLC/skills-for-architects | 502 | 69 | Architecture, real estate and space planning |
| stevenflanagan1/social-ai-team | 292 | 10 | A social media "team" for small businesses: brand setup, calendar, captions |
| heygen-com/hyperframes | 110K | — | Video editor (from the reel). Best on a computer or in the browser Studio |
| NVIDIA/SkillSpector | 30K | — | The safety scanner (installed in the Dec 19 cloud container only) |

## Blocked by the scanner (waiting on a decision)

| Repo | What tripped it | My read |
|---|---|---|
| anthropics/claude-plugins-official | YARA rule "tool metadata poisoning" in `.claude-plugin/marketplace.json` | Most likely a false alarm. It's Anthropic's official catalog of 316 plugins, and this project already uses a plugin from it. Each plugin would still be scanned when installed |

## Looked at, skipped for now
- miron-tech/wholesaler-claude-skills: skipped (Dec 19). The scanner flagged its README for a download-and-run command, which was the official Claude Code installer. It's a small, single-developer project and needs a paid property-data API ($9/mo after 500 free credits). The other construction and real estate packs cover similar ground.
- modelcontextprotocol/servers, anthropics/claude-cookbooks: developer reference, not tools for us
- remotion-dev/remotion: video in code; HyperFrames covers this
- wshobson/agents: mostly software-dev agents
- charlesdove977/re-walkthrough-pro: Zillow listing to walkthrough video, but it runs on paid services (Apify, Higgsfield)
