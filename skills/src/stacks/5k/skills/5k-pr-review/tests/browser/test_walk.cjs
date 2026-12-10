// Runs walk.cjs in a real browser on three small builds: one a plain file can load, one that only loads over
// HTTP (a module script and crossorigin stylesheet, as Vite emits by default), and one whose stylesheet is
// missing the classes it uses, as a Tailwind build that scanned the wrong folder is.
const test = require('node:test'), assert = require('node:assert/strict');
const fs = require('node:fs'), os = require('node:os'), path = require('node:path');
const { main } = require(path.join(__dirname, '../../scripts/walk.cjs'));

const CLASSES = ['card', 'flex', 'items-center', 'gap-2', 'px-4', 'py-2', 'rounded-md', 'text-sm', 'font-medium'];
const APP = `const q = new URLSearchParams(location.search);
document.documentElement.className = q.get('theme');
document.body.innerHTML = '<div class="${CLASSES.join(' ')}">' + q.get('c') + ' in ' + q.get('s') + '</div>';`;
const STYLED = CLASSES.map((c) => `.${c}{outline:1px solid}`).join('\n');

function build(head, css) {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'walk-'));
  fs.mkdirSync(path.join(dir, 'assets'));
  fs.writeFileSync(path.join(dir, 'assets', 'app.js'), APP);
  fs.writeFileSync(path.join(dir, 'assets', 'app.css'), css);
  fs.writeFileSync(path.join(dir, 'index.html'), `<!doctype html><html><head><meta charset="utf-8">${head}</head><body></body></html>`);
  fs.writeFileSync(path.join(dir, 'states.json'), JSON.stringify({ Pill: ['default', 'paid'] }));
  return dir;
}

const walk = (dir) => main(dir, path.join(dir, 'states.json'), path.join(dir, 'thumbs'), '2');
const CLASSIC = '<link rel="stylesheet" href="./assets/app.css"><script defer src="./assets/app.js"></script>';

test('a classic bundle without crossorigin renders every state and gets both thumbnails', async () => {
  const dir = build(CLASSIC, STYLED);
  const out = await walk(dir);
  assert.deepEqual(out.Pill.states.default, { errors: [], text: 'Pill in default' });
  assert.deepEqual(out.Pill.states.paid, { errors: [], text: 'Pill in paid' });
  assert.ok(fs.existsSync(path.join(dir, 'thumbs', 'Pill-light.png')));
  assert.ok(fs.existsSync(path.join(dir, 'thumbs', 'Pill-dark.png')));
});

test('a module script and crossorigin stylesheet fail as a plain file, and walk says so', async () => {
  const out = await walk(build('<script type="module" crossorigin src="./assets/app.js"></script><link rel="stylesheet" crossorigin href="./assets/app.css">', STYLED));
  const { errors, text } = out.Pill.states.default;
  assert.equal(text, '');
  assert.ok(errors.some((e) => e.includes('assets/app.js')), errors.join('\n'));
  assert.ok(errors.some((e) => e.includes('assets/app.css')), errors.join('\n'));
});

test('a stylesheet missing the classes the states use is reported as unstyled', async () => {
  const out = await walk(build(CLASSIC, '.card{outline:1px solid}'));
  for (const id of ['default', 'paid']) {
    const { errors } = out.Pill.states[id];
    assert.equal(errors.length, 1, errors.join('\n'));
    assert.match(errors[0], /^unstyled: 8 of the 9 classes/);
  }
});
