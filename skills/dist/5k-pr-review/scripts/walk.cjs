// Walks every state of the given components in a built preview page, several pages at once, and screenshots
// each component's first state in both themes, clipped to what it draws. Opens the build as plain files, over
// file://, the strictest way a reader opens it: browsers refuse module scripts, crossorigin requests and fetches
// from a page with no origin, so a build that renders here renders over HTTP and as an Artifact too.
// Usage: node walk.cjs <built preview dir> <states.json> <thumbs dir> [concurrency]
//   On a rescan, list only the components whose states or source changed, and keep the other thumbnails.
//   Each page settles once it has loaded, its fonts and images are ready and WALK_SETTLE_MS (default 300) has
//   passed without its body changing, up to 3 seconds; raise WALK_SETTLE_MS if a fake API answers slowly.
//   states.json: {"Component": ["state-id", ...], ...}; a component listed as "Part@Card" is walked as Part,
//   and the card it belongs to gets no thumbnail of it.
// Prints JSON: {"Component": {"size": [w, h], "states": {"id": {"errors": [...], "text": "..."}}}}
// A state's errors include the page's own, each resource it failed to load, and a stylesheet that styles too
// few of the classes the state uses, such as a Tailwind build that scanned the wrong folder.
const fs = require('fs'), path = require('path'), { pathToFileURL } = require('url');

// The class names a stylesheet's selectors name, unescaped, so `.hover\:bg-sky-500:hover` gives `hover:bg-sky-500`.
const cssClasses = (css) => {
  const out = new Set();
  for (const m of css.replace(/\/\*[\s\S]*?\*\//g, '').matchAll(/\.(-?(?:[_a-zA-Z]|\\.)(?:[\w-]|\\.)*)/g)) out.add(m[1].replace(/\\(.)/g, '$1'));
  return out;
};
// The classes a state uses that no stylesheet names, and an error when they are most of them. Elements a
// script only finds by class are few, so a stylesheet missing more than half of a state's classes is broken.
const MIN_CLASSES = 8;
const unstyled = (used, styled) => {
  const missing = [...new Set(used)].filter((c) => !styled.has(c));
  const n = new Set(used).size;
  if (n < MIN_CLASSES || missing.length * 2 <= n) return null;
  return `unstyled: ${missing.length} of the ${n} classes this state uses have no CSS rule, such as ${missing.slice(0, 5).join(', ')}; ` +
    'the stylesheet is missing them, as when Tailwind scans a folder other than the frontend\'s';
};
// Every stylesheet in the build, read from disk: a page opened over file:// can't read its own sheets' rules.
const buildClasses = (root) => {
  const out = new Set();
  const walk = (d) => { for (const e of fs.readdirSync(d, { withFileTypes: true })) { const f = path.join(d, e.name); if (e.isDirectory()) walk(f); else if (e.name.endsWith('.css')) for (const c of cssClasses(fs.readFileSync(f, 'utf8'))) out.add(c); } };
  walk(root);
  return out;
};
const SETTLE = +(process.env.WALK_SETTLE_MS || 300);
// Wait for what a screenshot needs rather than a fixed pause: fonts, images, and a body that stopped changing.
const settle = (p) => p.evaluate(async (quiet) => {
  await document.fonts.ready;
  await Promise.all([...document.images].filter((i) => !i.complete).map((i) => new Promise((r) => { i.onload = i.onerror = r; })));
  await new Promise((done) => {
    let t; const end = Date.now() + 3000;
    const o = new MutationObserver(() => { clearTimeout(t); t = setTimeout(finish, quiet); if (Date.now() > end) finish(); });
    const finish = () => { o.disconnect(); done(); };
    o.observe(document.body, { subtree: true, childList: true, attributes: true, characterData: true });
    t = setTimeout(finish, quiet);
  });
  await new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(r)));
}, SETTLE);
const main = async (dir, statesFile, thumbs, conc = '6') => {
  const { chromium } = require('playwright');
  const root = path.resolve(dir), base = pathToFileURL(root + path.sep).href, page = `${base}index.html`;
  const url = (c, s, theme) => `${page}?c=${encodeURIComponent(c)}&s=${encodeURIComponent(s)}&shot=1&theme=${theme}`;
  const styled = buildClasses(root);
  const want = JSON.parse(fs.readFileSync(statesFile, 'utf8'));
  fs.mkdirSync(thumbs, { recursive: true });
  const jobs = [];
  for (const [key, ids] of Object.entries(want)) {
    const comp = key.split('@')[0], part = key.includes('@');
    // The first state's check and its light thumbnail share one page load.
    ids.forEach((id, i) => jobs.push({ key, comp, id, kind: 'state', thumb: !part && i === 0, theme: 'light' }));
    if (!part && ids.length) jobs.push({ key, comp, id: ids[0], kind: 'thumb', theme: 'dark' });
  }
  const b = await chromium.launch();
  const ctx = await b.newContext({ viewport: { width: 1200, height: 900 } });
  const out = {};
  const worker = async () => {
    const p = await ctx.newPage(); const errs = [];
    p.on('pageerror', (e) => errs.push(e.message.slice(0, 200)));
    p.on('console', (m) => { if (m.type() === 'error') errs.push(m.text().slice(0, 200)); });
    p.on('requestfailed', (r) => errs.push(`failed to load ${r.url().startsWith(base) ? r.url().slice(base.length) : r.url()}: ${r.failure()?.errorText}`.slice(0, 200)));
    for (let job; (job = jobs.shift());) {
      errs.length = 0;
      await p.goto(url(job.comp, job.id, job.theme)); await settle(p);
      const o = (out[job.key] ??= { states: {} });
      if (job.kind === 'state') {
        // Inline <style> elements, such as ones a script injects, count as well as the build's files.
        const used = await p.evaluate(() => ({ classes: [...document.body.querySelectorAll('[class]')].flatMap((e) => [...e.classList]),
          inline: [...document.querySelectorAll('style')].map((e) => e.textContent).join('\n') }));
        const bare = unstyled(used.classes, new Set([...styled, ...cssClasses(used.inline)]));
        if (bare) errs.push(bare);
        o.states[job.id] = { errors: [...errs], text: (await p.innerText('body')).trim().replace(/\s+/g, ' ').slice(0, 80) };
        if (!job.thumb) continue;
      }
      // What the component draws: the union of its boxes, plus a margin. Boxes as wide as the page are the
      // preview's own wrappers, not the component.
      const box = await p.evaluate(() => {
        let r = 0, bt = 0;
        for (const el of document.body.querySelectorAll('*')) { const q = el.getBoundingClientRect(); if (q.width && q.height && q.width < innerWidth - 1 && getComputedStyle(el).visibility !== 'hidden') { r = Math.max(r, q.right); bt = Math.max(bt, q.bottom); } }
        return [Math.min(1200, Math.ceil(r + 16)), Math.ceil(Math.max(bt + 16, 60))];
      });
      if (job.theme === 'light') o.size = box;
      await p.screenshot({ path: path.join(thumbs, `${job.comp}-${job.theme}.png`), clip: { x: 0, y: 0, width: box[0], height: box[1] }, fullPage: box[1] > 900 });
    }
    await p.close();
  };
  await Promise.all(Array.from({ length: Math.max(1, +conc) }, worker));
  await b.close();
  return out;
};

module.exports = { cssClasses, unstyled, main };
if (require.main === module) {
  main(...process.argv.slice(2)).then((out) => console.log(JSON.stringify(out, null, 1)));
}
