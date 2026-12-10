// Render a multi-slide project spotlight carousel (1080x1350) from projects/<slug>.json.
// Usage: node houzy/scripts/render-carousel.js 824-sycamore [139-s-laurel ...]
const { chromium } = require('playwright');
const path = require('path');
const fs = require('fs');
const root = path.resolve(__dirname, '..');
(async () => {
  const slugs = process.argv.slice(2);
  if (!slugs.length) slugs.push(...fs.readdirSync(path.join(root, 'projects')).filter(f => f.endsWith('.json')).map(f => f.slice(0, -5)));
  const browser = await chromium.launch();
  const page = await browser.newPage({ viewport: { width: 1080, height: 1350 } });
  for (const slug of slugs) {
    const data = fs.readFileSync(path.join(root, 'projects', slug + '.json'), 'utf8');
    const dir = path.join(root, 'exports', 'carousels', slug);
    fs.mkdirSync(dir, { recursive: true });
    fs.rmSync(dir, { recursive: true, force: true }); fs.mkdirSync(dir, { recursive: true });
    let total = 1;
    for (let n = 1; n <= total; n++) {
      const url = 'file://' + path.join(root, 'templates', 'carousel.html') + '?' + new URLSearchParams({ slide: n, data: JSON.stringify(JSON.parse(data)) });
      await page.goto(url);
      await page.waitForSelector('body[data-ready]');
      total = +(await page.getAttribute('body', 'data-total'));
      await page.waitForTimeout(150);
      await page.screenshot({ path: path.join(dir, `slide-${n}.png`) });
    }
    console.log('wrote', path.relative(process.cwd(), dir));
  }
  await browser.close();
})();
