// Tests walk.cjs's check that a preview's stylesheet styles the classes its states use, without a browser.
const test = require('node:test'), assert = require('node:assert/strict'), path = require('node:path');
const { cssClasses, unstyled } = require(path.join(__dirname, '../scripts/walk.cjs'));

test('reads class names from selectors, unescaped, inside layers, media queries and nesting', () => {
  const css = '/* .commented */ @layer utilities{.px-4{padding:1rem}.hover\\:bg-sky-500{&:hover{@media (hover:hover){color:red}}}}' +
    '@media (min-width:40rem){.md\\:w-1\\/2{width:50%}} a.link>.icon_box{margin:.5rem} .\\[mask\\:none\\]{mask:none}';
  assert.deepEqual([...cssClasses(css)].sort(), ['[mask:none]', 'hover:bg-sky-500', 'icon_box', 'link', 'md:w-1/2', 'px-4']);
});

test('a decimal value is not a class', () => {
  assert.deepEqual([...cssClasses('.a{margin:.5rem;line-height:1.25}')], ['a']);
});

const used = ['flex', 'items-center', 'gap-2', 'px-4', 'py-2', 'rounded-md', 'text-sm', 'font-medium', 'js-hook'];

test('a stylesheet that styles most of a state\'s classes passes, even with a few script-only hooks', () => {
  assert.equal(unstyled(used, new Set(used.slice(0, 6))), null);
});

test('a stylesheet missing most of a state\'s classes is reported with examples', () => {
  const err = unstyled(used, new Set(['flex', 'js-hook']));
  assert.match(err, /^unstyled: 7 of the 9 classes/);
  assert.match(err, /items-center, gap-2, px-4/);
  assert.match(err, /Tailwind/);
});

test('a state with only a few classes is never judged', () => {
  assert.equal(unstyled(['a', 'b', 'c'], new Set()), null);
});
