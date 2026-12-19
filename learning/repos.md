# GitHub repos for our agents

Picked for Prime Five Homes / Dahan Properties: estimating and proposals,
real estate deals, social content and video. Each was checked on GitHub
(real, active) and downloaded through the SkillSpector hook into `repos/`
(gitignored). **Downloaded only. Nothing is installed or switched on yet.**

## Downloaded (passed the scan)

| Repo | ★ | Skills | What it's for |
|---|---|---|---|
| anthropics/skills | 210K | 20 | Official Anthropic skills: Word, PDF, Excel and PowerPoint files for proposals, estimates and decks |
| obra/superpowers | 341K | 15 | Makes the agent plan, check and finish work step by step instead of winging it |
| coreyhaines31/marketingskills | 67K | 53 | Copywriting, SEO, ads, landing pages. Overlaps with marketing skills already in this setup |
| constructelligence-lab/construction-agent-skills | 41 | 46 | Construction estimating, scheduling, site and safety. Small, new project: test before relying on it |
| AlpacaLabsLLC/skills-for-architects | 502 | 69 | Architecture, real estate and space planning |
| stevenflanagan1/social-ai-team | 292 | 10 | A social media "team" for small businesses: brand setup, calendar, captions |
| heygen-com/hyperframes | 110K | — | Video editor (from the reel). Best on a computer or in the browser Studio |
| NVIDIA/SkillSpector | 30K | — | The safety scanner (installed) |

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
