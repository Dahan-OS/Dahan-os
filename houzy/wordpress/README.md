# WordPress plugin: Prime Five Real Home Timelines

`prime-five-timelines.zip` is ready to upload.

1. WordPress admin → **Plugins → Add New → Upload Plugin** → choose `prime-five-timelines.zip` → **Install Now** → **Activate**.
2. Edit or create a page (e.g. "Projects"). Add a **Shortcode** block containing `[prime_five_timelines]`.
3. Pick a full-width page template if your theme offers one, then **Publish**.

Options: `hero="no"` hides the big Sycamore slider; `cta="no"` hides the consultation band;
`cta_url="/your-contact-page/"` sets the button link (default `/contact/`).

To change projects or text, edit `prime-five-timelines/assets/timelines.js` (the PROJECTS list), re-zip, and upload again.
Rebuild the zip from this folder with: `zip -r prime-five-timelines.zip prime-five-timelines`
