// A game's view in a real browser: what it shows.
import assert from 'node:assert/strict';
import { join } from 'node:path';
import { test } from 'node:test';
import Store from '../../../rp/src/fs/store.js';
import { dev, disksOf, file, games, open, page, text } from '../game_case.mjs';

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
  const bare = games.find(g => g.pic === null && g.ply === null);
  await open(bare);
  assert.equal(await page.eval(`document.querySelector('.game-screens').getClientRects().length`), 0);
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
