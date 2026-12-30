// The Floppy DB page in a real browser: the device serves the page, and the
// browser reads the made-up storage.
import assert from 'node:assert/strict';
import { execFileSync } from 'node:child_process';
import { mkdtempSync, readFileSync, renameSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { after, before, test } from 'node:test';
import { fileURLToPath } from 'node:url';
import { openPage } from '../browser.mjs';
import { startContent, startDevice } from '../device.mjs';

const dir = mkdtempSync(join(tmpdir(), 'md-browser-games-'));
let dev, store, page;
before(async () => {
  execFileSync('python3', [fileURLToPath(new URL('../make_content.py', import.meta.url)), dir]);
  store = await startContent(dir);
  dev = await startDevice({ HOST: `${store.seen}/v2` });
  page = await openPage({ hosts: { [new URL(store.seen).host]: store.url } });
});
after(async () => { await page?.close(); await dev?.stop(); await store?.stop(); rmSync(dir, { recursive: true, force: true }); });

const open = async (hash = '') => {
  await page.send('Page.navigate', { url: 'about:blank' });
  await page.goto(`${dev.url}/browser_home.shtml${hash}`);
  await page.until(`document.querySelector('.games-grid')?.getClientRects().length || document.querySelector('.games-failed').getClientRects().length`);
};
const heading = () => page.eval(`document.querySelector('.games-heading h2').textContent`);
const titles = () => page.eval(`[...document.querySelectorAll('.game-card strong')].map(e => e.textContent)`);
const type = text => page.type('.browser-search-field input', text);

test('starts with the new homebrew, pictures drawn', async () => {
  page.requests.length = 0;
  await open();
  assert.equal(page.requests.filter(r => /CATALOG\.BIN/.test(r.url ?? r)).length, 1);
  assert.equal(await heading(), 'New homebrew');
  assert.equal((await titles()).length, 12);
  assert.equal(await page.eval(`(() => { const top = [...document.querySelectorAll('.game-card')].map(e => e.offsetTop); return top.filter(t => t === top[0]).length; })()`), 5);
  await page.until(`[...document.querySelectorAll('.game-card canvas')].slice(0, 4).every(c => c.width === 320)`);
  const colours = await page.eval(`(() => { const c = document.querySelector('.game-card canvas');
    const d = c.getContext('2d').getImageData(0, 0, 320, 200).data; return new Set(Array.from({ length: 64000 }, (_, i) => d.slice(4 * i, 4 * i + 3).join())).size; })()`);
  assert.ok(colours > 4, `${colours} colours`);
  await page.shot(join(dev.dir, 'new.png'));
});

test('letters, and Back', async () => {
  await open('#new');
  await page.click('.games-letter[href="#A"]');
  await page.until(`document.querySelector('.games-heading h2').textContent === 'A'`);
  const list = await titles();
  assert.ok(list.length && list.every(t => /^(The )?A/.test(t)), list.join());
  assert.ok(await page.eval(`[...document.querySelectorAll('.games-letter.is-disabled')].map(e => e.textContent).join('').includes('QX')
    && [...document.querySelectorAll('.games-letter.is-disabled')].every(e => !e.hasAttribute('href'))`));
  await page.click('.games-letter[href="#0"]');
  await page.until(`document.querySelector('.games-heading h2').textContent === 'Numbers and symbols'`);
  assert.deepEqual(await titles(), ['3 Coins & <b>Tags</b>']);
  await page.eval('history.back()');
  await page.until(`document.querySelector('.games-heading h2').textContent === 'A'`);
});

test('search by title, by disk, and nothing found', async () => {
  await open('#A');
  await type('zinc-bug 5');
  await page.until(`document.querySelector('.games-heading h2').textContent.includes('bug 5')`);
  assert.equal((await titles()).length, 3);
  await type('zephyr long');
  await page.until(`document.querySelectorAll('.game-card').length === 1`);
  assert.match(await page.eval('location.hash'), /^#find=zephyr%20long$/);
  await type('no such thing');
  await page.until(`document.body.innerText.includes('No game, publisher or disk has these words')`);
  // One step back leaves the search
  await page.eval('history.back()');
  await page.until(`document.querySelector('.games-heading h2').textContent === 'A'`);
  assert.equal(await page.eval(`document.querySelector('.browser-search-field input').value`), '');
});

// Each crew's name and number of games, the active one marked
const crews = () => page.eval(`[...document.querySelectorAll('.games-crew')].filter(e => e.getClientRects().length)
  .map(e => (e.classList.contains('is-active') ? '*' : '') + e.innerText.trim().replace(/\\s+/g, ' '))`);
const disks = () => page.eval(`[...document.querySelectorAll('.game-card > span:last-child')].map(e => e.textContent)`);
const crew = name => page.click(`.games-crew[href$="crew=${encodeURIComponent(name)}"]`);

test('one crew, alone and with a letter or a search', async () => {
  await open('#new');
  const every = ['Copper Crew 33', 'Zinc-Bug 15', 'Copper Crew PD 5', 'Homebrew 5', 'Tin: Pot? A 2'];
  assert.deepEqual(await crews(), ['*All', ...every]);
  await crew('Zinc-Bug');
  await page.until(`document.querySelector('.games-heading h2').textContent === 'Zinc-Bug'`);
  // By collection number, 9 before 13, and nobody else's
  const numbers = (await disks()).map(d => +/^Zinc-Bug (\d+)$/.exec(d)[1]);
  assert.equal(numbers.length, 15);
  assert.deepEqual(numbers, numbers.toSorted((a, b) => a - b));
  assert.deepEqual(await crews(), ['All', every[0], '*' + every[1], ...every.slice(2)]);

  // A letter of that crew, then the same letter of all
  const letter = await page.eval(`document.querySelector('.games-letter[href*="crew"]').textContent`);
  await page.click('.games-letter[href*="crew"]');
  await page.until(`document.querySelector('.games-heading h2').textContent === '${letter} · Zinc-Bug'`);
  const some = await disks();
  assert.ok(some.length && some.every(d => d.startsWith('Zinc-Bug')), some.join());
  await page.click('.games-crew');
  await page.until(`document.querySelector('.games-heading h2').textContent === '${letter}'`);
  assert.ok((await titles()).length >= some.length);

  // The search stays in the crew, and says how many the others have
  await open('#crew=Zinc-Bug');
  await type('a');
  await page.until(`document.querySelector('.games-heading h2').textContent === '“a” · Zinc-Bug'`);
  assert.ok((await disks()).every(d => d.startsWith('Zinc-Bug')));
  assert.equal(await page.eval(`document.querySelector('.games-crew.is-active small').textContent.trim()`), String((await titles()).length));
  await type('');
  await page.until(`document.querySelector('.games-heading h2').textContent === 'Zinc-Bug'`);
});

// The chips that look enabled, and those with a link: always the same ones
const looks = () => page.eval(`JSON.stringify([...document.querySelectorAll('.games-crew')].filter(e => e.getClientRects().length)
  .map(e => [e.hasAttribute('href'), getComputedStyle(e).color !== 'rgb(135, 147, 161)']))`).then(JSON.parse);

test('a crew with nothing has no link and looks so, also after Back', async () => {
  await open('#find=pepper&crew=Zinc-Bug');
  const before = await looks();
  assert.ok(before.some(([link]) => !link) && before.every(([link, on]) => link === on), JSON.stringify(before));
  await page.eval(`location.hash = document.querySelector('.game-card').getAttribute('href')`);
  await page.until(`document.querySelector('.game h2')?.getClientRects().length`);
  assert.ok((await looks()).every(([link, on]) => link && on));
  await page.eval('history.back()');
  await page.until(`document.querySelector('.games-heading h2').textContent.includes('pepper')`);
  assert.deepEqual(await looks(), before);
});

test('a search that only other crews have says so', async () => {
  await open('#find=pepper&crew=Homebrew');
  assert.deepEqual(await titles(), []);
  assert.ok(await page.eval(`document.body.innerText.includes('Homebrew has nothing with these words. Other crews have.')`));
  await crew('Zinc-Bug');
  await page.until(`document.querySelector('.games-heading h2').textContent === '“pepper” · Zinc-Bug'`);
  assert.equal(await page.eval(`document.querySelector('.games-crew[aria-current="true"]').textContent.includes('Zinc-Bug')`), true);
});

test('Show more: 200 games at a time, and the keyboard goes on', async () => {
  await open('#crew=Zinc-Bug');
  // More games than the made-up storage has
  await page.eval(`(() => { const d = Alpine.$data(document.querySelector('.games-grid')), g = d.shown[0].game; d.list(Array.from({ length: 450 }, (_, n) => ({ ...g, id: n + 1, pic: null }))); })()`);
  const cards = n => page.until(`document.querySelectorAll('.game-card').length === ${n}`);
  await cards(200);
  await page.click('.games-more');
  await cards(400);
  await page.click('.games-more');
  await cards(450);
  assert.equal(await page.eval(`document.querySelector('.games-more').getClientRects().length`), 0);
  await page.until(`[...document.querySelectorAll('.game-card')].indexOf(document.activeElement) === 400`);
});

test('a crew opens from its address, whatever is in its name', async () => {
  await open('#crew=' + encodeURIComponent('Tin: Pot? A'));
  assert.deepEqual([await heading(), (await titles()).length], ['Tin: Pot? A', 2]);
  await open('#Q&crew=Homebrew');
  assert.ok(await page.eval(`document.body.innerText.includes('This crew has no game with this letter')`));
  await open('#A&crew=Nobody');
  assert.equal(await heading(), 'A');
  await open('#crew=Homebrew');
  assert.deepEqual([await heading(), new Set(await disks())], ['Homebrew', new Set(['Homebrew'])]);
});

test('a view opens from its address', async () => {
  await open('#find=pepper');
  assert.equal(await heading(), '“pepper”');
  assert.ok((await titles()).length > 0);
  for (const odd of ['#find=100%', '#constructor', '#game=00000000']) {
    await open(odd);
    assert.equal(await heading(), odd === '#find=100%' ? '“100%”' : 'New homebrew', odd);
  }
});

test('fits a phone', async () => {
  await page.send('Emulation.setDeviceMetricsOverride', { width: 390, height: 844, deviceScaleFactor: 2, mobile: true });
  await open('#A');
  assert.equal(await page.eval('document.documentElement.scrollWidth'), 390);
  await page.shot(join(dev.dir, 'phone.png'));
  // Sideways, the search box goes away with the page
  await page.send('Emulation.setDeviceMetricsOverride', { width: 844, height: 390, deviceScaleFactor: 2, mobile: true });
  assert.equal(await page.eval(`getComputedStyle(document.querySelector('.games-search')).position`), 'static');
  await page.send('Emulation.setDeviceMetricsOverride', { width: 1280, height: 900, deviceScaleFactor: 1, mobile: false });
});

test('says why the list is missing, and tries again', async () => {
  // Hidden, its innerText has all the messages
  const console_ = join(dir, 'v2/console'), says = text => page.until(`document.querySelector('.games-failed').getClientRects().length && document.querySelector('.games-failed').innerText.includes(${JSON.stringify(text)})`, 15000);
  const catalog = readFileSync(join(console_, 'CATALOG.BIN')), newer = Buffer.from(catalog);
  renameSync(console_, console_ + '.away');
  await open();
  await says('can’t be loaded');
  renameSync(console_ + '.away', console_);
  newer[4] = 6;
  writeFileSync(join(console_, 'CATALOG.BIN'), newer);
  await page.click('.games-failed button');
  await says('needs an update');
  writeFileSync(join(console_, 'CATALOG.BIN'), catalog);
  await page.click('.games-failed button');
  await page.until(`document.querySelectorAll('.game-card').length > 0`);
});

test('a list of new games that never comes is not waited for', async () => {
  await fetch(`${store.url}/_knobs?fail=stall&only=NEW.IDX`);
  await open();
  assert.equal(await heading(), 'A');
  await fetch(`${store.url}/_knobs?fail=`);
});

test('without the list of new games it starts at the first letter', async () => {
  rmSync(join(dir, 'v2/console/NEW.IDX'));
  await open();
  assert.equal(await heading(), 'A');
  assert.equal(await page.eval(`document.querySelector('.games-letter-new').getClientRects().length`), 0);
});

test('Contribute: the form with a GitHub account, an email without', async () => {
  const address = ['ataristfloppydb', 'gooddatalabs.com'].join('@');
  assert.ok(!readFileSync(fileURLToPath(new URL('../../../rp/src/fs/contribute.js', import.meta.url)), 'utf8').includes(address));  // spam
  const shown = selector => page.eval(`!!document.querySelector('#contribute ${selector}')?.getClientRects().length`);
  const start = () => page.eval(`[...document.querySelectorAll('a')].find(a => a.innerText.trim() === 'Contribute').click()`);
  const size = (width, height) => page.send('Emulation.setDeviceMetricsOverride', { width, height, deviceScaleFactor: 1, mobile: width < 600 });
  for (const [width, name] of [[1280, 'contribute'], [390, 'contribute-phone']]) {
    await size(width, 844);
    await start();
    assert.deepEqual([await shown('[data-step=choose]'), await shown('[data-step=email]')], [true, false]);
    assert.deepEqual(await page.eval(`(a => [a.innerText, a.href, a.target])(document.querySelector('#contribute [data-form]'))`),
      ['I have a GitHub account', 'https://github.com/sidecartridge/atarist-public-floppy-db/issues/new?template=submit-a-disk.yml', '_blank']);
    await page.shot(join(dev.dir, `${name}.png`));
    await page.click('#contribute [data-email]');
    assert.deepEqual([await shown('[data-step=choose]'), await shown('[data-step=email]')], [false, true]);
    assert.ok(await page.eval(`document.querySelector('#contribute').scrollWidth <= document.querySelector('#contribute').clientWidth`));
    await page.shot(join(dev.dir, `${name}-email.png`));
    await page.click('#contribute [data-close]');
    assert.equal(await page.eval(`document.querySelector('#contribute').open`), false);
  }
  await size(1280, 900);

  await start();
  await page.click('#contribute [data-email]');
  const mail = new URL(await page.eval(`document.querySelector('#contribute [href^=mailto]').href`));
  assert.equal(mail.pathname, address);
  assert.equal(mail.searchParams.get('subject'), 'Disk for the Atari ST Public Floppy Database');
  const body = mail.searchParams.get('body');
  assert.match(body, /^File:\r\nName:\r\nAuthor:\r\nCategory: .*\r\nComputer: .*\r\nDescription: .*\r\nNotes: .*\r\n\r\nI made these disks/);
  // What would be copied: a real copy would replace the clipboard of whoever runs this
  await page.eval(`window.copied = []; document.execCommand = () => { const e = document.activeElement; copied.push(e.value.slice(e.selectionStart, e.selectionEnd)); return true; }`);
  await page.click('#contribute [data-copy=input]');
  await page.click('#contribute [data-copy=textarea]');
  assert.deepEqual(await page.eval('copied'), [address, body.replaceAll('\r', '')]);
  assert.equal(await page.eval(`document.querySelector('#contribute [data-copy=input]').textContent`), 'Copied');
  await page.eval(`document.querySelector('#contribute').click()`);  // outside it
  assert.equal(await page.eval(`document.querySelector('#contribute').open`), false);
  assert.equal(await page.eval(`document.querySelectorAll('a[href*="how-to-contribute"]').length`), 1);  // only in the window
});

test('no page errors, and nothing from outside', () => {
  assert.deepEqual([...new Set(page.errors)], []);
  assert.deepEqual([...new Set(page.leaks)], []);
});
