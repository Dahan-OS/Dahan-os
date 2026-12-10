# projects/
One JSON file per project feeds the carousel template. Fill in the bracketed fields with
verified facts only, and point `photos` at files in `../photos/<slug>/`.
Render: `node houzy/scripts/render-carousel.js 824-sycamore`

## Matched pairs
Each entry in `pairs` becomes one split slide:
- `"kind": "before"`: a true pre-construction shot of the same view → labelled **Before / After**
- `"kind": "process"`: demo or framing photo → labelled **Under construction / Finished**
Set `view` (e.g. "Street view", "Kitchen") and point `left`/`right` at files in `photos/<slug>/`.
