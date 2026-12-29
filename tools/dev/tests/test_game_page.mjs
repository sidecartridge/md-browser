// A game's view in a real browser: what it shows.
import assert from 'node:assert/strict';
import { join } from 'node:path';
import { test } from 'node:test';
import Store from '../../../rp/src/fs/store.js';
import { button, dev, disksOf, fail, file, games, knobs, open, page, text } from '../game_case.mjs';

test('shows what the storage has, and nothing empty', async () => {
  const game = games.find(g => g.disks === 3 && g.pic !== null && g.txt !== null && g.publisher);
  await open(game);
  assert.equal(await text('.game h2'), game.title);
  assert.ok((await text('.game')).includes(game.publisher));
  const { description, steps } = Store.parseText(file(Store.textPath(game)), game.txt);
  if (steps) await page.until(`document.querySelector('.game-facts').innerText.includes(${JSON.stringify(steps)})`);
  if (description) await page.until(`document.querySelector('.game').innerText.includes(${JSON.stringify(description)})`);
  await page.until(`[...document.querySelectorAll('.game-screens canvas')].every(c => c.width === 320)`);
  assert.deepEqual(await page.eval(`[...document.querySelectorAll('.game-disk-name')].map(e => e.innerText)`), disksOf(game).map(d => d.name));
  const others = games.filter(g => g.set === game.set && g !== game).map(g => g.title).sort();
  assert.deepEqual((await page.eval(`[...document.querySelectorAll('.game-card strong')].map(e => e.textContent)`)).sort(), others);
  await page.shot(join(dev.dir, 'game.png'), true);
  // What the tests found, by make_content.py's rule
  const n = games.indexOf(game), fact = name => page.eval(`[...document.querySelectorAll('.game-facts div')].find(d => d.innerText.startsWith('${name}'))?.innerText.split('\\n').at(-1)`);
  assert.deepEqual([await fact('Atari STE'), await fact('Atari ST\\n')], [n % 4 ? 'works' : 'does not work', n % 2 ? 'works, patched for the Multi-device' : 'works']);
  assert.equal(await page.eval(`[...document.querySelectorAll('.game-disk')].findIndex(d => d.innerText.includes('the game is on this disk'))`), n % 2);
  await page.until(`document.activeElement.innerText === ${JSON.stringify(game.title)}`, 5000);
  assert.deepEqual([await fact('Crew'), await fact('Collection number')], [game.crew, game.number]);
  assert.equal(await page.eval(`document.querySelector('.game-facts a').getAttribute('href')`), '#crew=' + encodeURIComponent(game.crew));
  await open(games.find(g => g.crew === 'Homebrew'));
  assert.deepEqual([await fact('Crew'), await fact('Collection number')], [undefined, undefined]);
  // A description and no steps, as homebrew has
  await open(games[13]);
  await page.until(`document.querySelector('.game').innerText.includes("A made-up game for the bench: rock & roll, with its author's own <words>.")`);
  assert.equal(await page.eval(`document.querySelector('.game').innerText.includes('To start it')`), false);
  const marked = games.find(g => g.title.includes('<b>'));
  await open(marked);
  assert.deepEqual([await text('.game h2'), await page.eval(`document.querySelectorAll('.game b').length`)], [marked.title, 0]);
  const bare = games.find(g => g.pic === null && g.ply === null);
  await open(bare);
  assert.equal(await page.eval(`document.querySelector('.game-screens').getClientRects().length`), 0);
});

test('says that the list has changed under an open page', async () => {
  const game = games.find(g => g.disks === 2);
  await fail('html200&only=.SET');
  await page.send('Page.navigate', { url: 'about:blank' });
  await page.goto(`${dev.url}/browser_home.shtml#game=${Store.hex(game.id)}`);
  // Seen, not only there: the text of what is hidden counts while the page is being drawn
  await page.until(`(e => e?.getClientRects().length && e.innerText.includes('The list of games has changed'))(document.querySelector('.game-disks [role=alert]'))`);
  await fail('');
  await button('Load it again');
  await page.until(`document.querySelectorAll('.game-disk').length === 2`);
});

test('an answer that comes takes back the failure of an earlier one', async () => {
  const game = games.find(g => g.disks === 2), asked = () => page.requests.filter(url => url.endsWith('.SET')).length;
  await knobs('latency=1000&fail=404&only=.SET');
  await page.send('Page.navigate', { url: 'about:blank' });
  page.requests.length = 0;
  await page.goto(`${dev.url}/browser_home.shtml#game=${Store.hex(game.id)}`);
  while (!asked()) await new Promise(done => setTimeout(done, 50));
  await new Promise(done => setTimeout(done, 300));  // the server has it
  await fail('');
  await page.eval(`location.hash = 'A'`);
  await page.until(`!document.querySelector('.game')`);
  await page.eval(`location.hash = 'game=${Store.hex(game.id)}'`);
  await page.until(`document.querySelectorAll('.game-disk').length === 2`);
  await new Promise(done => setTimeout(done, 1000));
  assert.equal(await page.eval(`document.querySelector('.game-disks [role=alert]').getClientRects().length`), 0);
  await knobs('latency=0');
});

test('Back returns to the same place in the list', async () => {
  await page.send('Page.navigate', { url: 'about:blank' });
  await page.goto(`${dev.url}/browser_home.shtml#find=soft`);
  await page.until(`document.querySelectorAll('.game-card').length > 20`);
  await page.eval(`scrollTo(0, 900)`);
  await page.eval(`document.querySelectorAll('.game-card')[18].click()`);
  await page.until(`document.querySelector('.game') && scrollY === 0`);
  await page.eval('history.back()');
  await page.until(`!document.querySelector('.game') && scrollY === 900`);
});

test('fits a phone, and no page errors', async () => {
  await page.send('Emulation.setDeviceMetricsOverride', { width: 390, height: 844, deviceScaleFactor: 2, mobile: true });
  await open(games.find(g => g.disks === 5 && g.pic !== null) ?? games.find(g => g.disks === 5));
  assert.equal(await page.eval('document.documentElement.scrollWidth'), 390);
  await page.shot(join(dev.dir, 'game-phone.png'), true);
  assert.deepEqual([...new Set(page.errors)], []);
  assert.deepEqual([...new Set(page.leaks)], []);
});
