// Render Houzy templates to PNG at every social/web size.
// Usage: node houzy/scripts/render.js [sector ...]   (default: all sectors)
// Real photo: PHOTO=/abs/path/to/photo.jpg node houzy/scripts/render.js houses
const { chromium } = require('playwright');
const path = require('path');
const fs = require('fs');

const root = path.resolve(__dirname, '..');
const tpl = 'file://' + path.join(root, 'templates', 'sector-post.html');
const out = path.join(root, 'exports');
const SECTORS = ['houses', 'condos', 'hotels', 'parks', 'schools'];
const FORMATS = [
  { name: 'ig-feed-4x5',   w: 1080, h: 1350 },
  { name: 'story-reel-9x16', w: 1080, h: 1920 },
  { name: 'web-linkedin-1200x630', w: 1200, h: 630, wide: true },
];

(async () => {
  const sectors = process.argv.slice(2).length ? process.argv.slice(2) : SECTORS;
  fs.mkdirSync(out, { recursive: true });
  const browser = await chromium.launch();
  for (const f of FORMATS) {
    const page = await browser.newPage({ viewport: { width: f.w, height: f.h }, deviceScaleFactor: 1 });
    for (const s of sectors) {
      const q = new URLSearchParams({ sector: s });
      if (f.wide) q.set('wide', '1');
      if (process.env.PHOTO) q.set('photo', 'file://' + path.resolve(process.env.PHOTO));
      await page.goto(`${tpl}?${q}`);
      await page.waitForTimeout(150);
      const file = path.join(out, `${s}_${f.name}.png`);
      await page.screenshot({ path: file });
      console.log('wrote', path.relative(process.cwd(), file));
    }
    await page.close();
  }
  await browser.close();
})();
