# Houzy — Prime Five Homes Design Studio

**Houzy** is the design and content workspace for **Prime Five Homes**. It produces
on-brand visuals for the website (primefivehomes.com) and social media
(Instagram, Facebook, LinkedIn, TikTok, YouTube, Pinterest, Google Business Profile).

## What Houzy covers

| Sector | Folder brief | Typical outputs |
|---|---|---|
| Custom homes & remodels | `briefs/houses.md` | Hero images, before/after carousels, walkthrough Reels |
| Condos & multifamily | `briefs/condos.md` | Amenity renders, floor-plan graphics, pre-sale campaigns |
| Hotels & hospitality | `briefs/hotels.md` | Lobby/suite renders, investor one-pagers, launch teasers |
| Outdoor spaces & parks | `briefs/outdoor-parks.md` | Landscape renders, aerial plans, community posts |
| Schools & civic | `briefs/schools.md` | Campus renders, community-impact stories, RFP visuals |

## Folder map

```
houzy/
├── README.md            ← you are here
├── TOOLKIT.md           ← tools, connectors, plug-ins we need (and which are already connected)
├── REPOS.md             ← GitHub repositories to add to expand Houzy
├── brand/brand-guide.md ← colors, type, voice, logo rules (draft — confirm with real logo)
├── brand/tokens.css     ← the brand as CSS variables, used by every template
├── briefs/              ← one creative brief per sector
├── prompts/             ← AI image/video prompt library (renders, mood, lighting)
├── content/             ← content calendar + caption bank
├── templates/           ← sector-post.html (single posts) · carousel.html (5-slide project spotlight)
├── projects/            ← one JSON per real project (feeds the carousel)
├── photos/              ← selected project photos, one folder per project
├── scripts/             ← render.js (sector posts, 3 sizes) · render-carousel.js (project carousels)
└── exports/             ← rendered PNGs, ready to post
```

## How to make a project carousel

1. Copy 5 photos into `photos/<slug>/` and list them in `projects/<slug>.json`.
2. Replace every `[bracketed]` field with verified facts.
3. Run `node houzy/scripts/render-carousel.js <slug>` → `exports/carousels/<slug>/slide-1..5.png`.

## How to make a sector post

1. Pick a template in `templates/` and swap in a real project photo (`data-photo` slot).
2. Edit the headline/caption text.
3. Run `node houzy/scripts/render.js` → PNGs land in `houzy/exports/`.
4. Schedule through Buffer (or post via Zapier). Canva is optional for one-off edits.

## Ground rules

- Real projects only. Never present an AI render as a completed build; label concept art "Concept rendering".
- No invented stats, awards, licenses or testimonials (matches the GEO plan in Notion).
- Client addresses only where disclosure is permitted.
