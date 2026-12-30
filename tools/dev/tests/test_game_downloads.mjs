// A game's disks, from the page to the emulated card.
import assert from 'node:assert/strict';
import { existsSync, mkdirSync, readdirSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';
import { test } from 'node:test';
import Store from '../../../rp/src/fs/store.js';
import { button, dev, disksOf, fail, games, knobs, open, page, states, until } from '../game_case.mjs';

test('a set reaches the card, one disk after another', async () => {
  const game = games.find(g => g.disks === 3), disks = disksOf(game);
  await open(game);
  await button('Download the 3 disks to the card');
  await until('waiting', 2);
  // Another view meanwhile, and back
  await page.click('.games-letter[href="#A"]');
  await page.until(`document.querySelector('.games-job').getClientRects().length && document.querySelector('.games-job').innerText.includes('%')`, 20000);
  await page.click('.games-job');
  await until('done', 3);
  for (const { name, data } of disks) assert.ok(readFileSync(join(dev.sd, name)).equals(data), name);
  assert.deepEqual(readdirSync(dev.sd).filter(n => /\.(downloading|old)$/.test(n)), []);
});

test('the folders of the card are listed by name', async () => {
  const names = ['10', '_tools', 'alpha', 'B-side', 'Beta', 'zeta'];
  for (const name of ['zeta', 'Beta', '_tools', '10', 'alpha', 'B-side']) mkdirSync(join(dev.sd, 'SORT', name), { recursive: true });
  await page.eval(`Alpine.$data(document.body).pickFolder('/SORT')`);
  await page.until(`document.querySelector('#picker .folder-list').innerText.includes('zeta')`);
  assert.deepEqual(await page.eval(`[...document.querySelectorAll('#picker .folder-list button')].map(b => b.innerText.trim()).filter(n => n !== '..')`), names);
  await page.eval(`Alpine.$data(document.body).picking = false`);
  rmSync(join(dev.sd, 'SORT'), { recursive: true });
});

test('a game left and opened again keeps showing its download', async () => {
  const game = games.find(g => g.disks === 2);
  await knobs('latency=700');
  await page.send('Page.navigate', { url: 'about:blank' });
  await page.goto(`${dev.url}/browser_home.shtml#game=${Store.hex(game.id)}`);
  await page.until(`!!document.querySelector('.game')`);
  await page.eval(`location.hash = 'A'`);
  await page.until(`!document.querySelector('.game')`);
  await page.eval(`location.hash = 'game=${Store.hex(game.id)}'`);
  await page.until(`document.querySelectorAll('.game-disk').length === 2`);
  await button('Download the 2 disks to the card');
  await new Promise(done => setTimeout(done, 1500));
  assert.equal((await states()).filter(Boolean).length, 2);
  await knobs('latency=0');
  await until('done', 2);
  for (const { name } of disksOf(game)) rmSync(join(dev.sd, name));
});

test('a file already there is kept until the user says so', async () => {
  const game = games.find(g => g.disks === 3), [first] = disksOf(game);
  writeFileSync(join(dev.sd, first.name), 'my saved games');
  await open(game);
  await button('Download the 3 disks to the card');
  await until('exists', 3);
  assert.match((await states())[0], /already on the card/);
  assert.equal(readFileSync(join(dev.sd, first.name), 'utf8'), 'my saved games');
  await button('Replace it');
  await until('done');
  assert.ok(readFileSync(join(dev.sd, first.name)).equals(first.data));
});

test('into a folder the user picks', async () => {
  const game = games.find(g => g.disks === 1), [disk] = disksOf(game);
  mkdirSync(join(dev.sd, 'GAMES', 'New ones'), { recursive: true });
  await open(game);
  await button('Change');
  await page.until(`document.querySelector('.folder-list').innerText.includes('GAMES')`);
  await button('GAMES');
  await page.until(`document.querySelector('.folder-list').innerText.includes('New ones')`);
  await button('New ones');
  await page.until(`document.querySelector('.modal-content strong').innerText === '/GAMES/New ones'`);
  await button('Use this folder');
  await button('Download to the card');
  await until('done');
  assert.ok(readFileSync(join(dev.sd, 'GAMES', 'New ones', disk.name)).equals(disk.data));
});

test('a failure says why, stops there, and can be tried again', async () => {
  const game = games.find(g => g.disks === 2), disks = disksOf(game);
  await open(game);
  await fail('truncated');
  await button('Download the 2 disks to the card');
  await until('failed');
  assert.equal((await states()).length, 2);
  assert.ok((await states())[0].length > 5, (await states())[0]);
  assert.ok(!existsSync(join(dev.sd, disks[0].name)));
  await fail('');
  await button('Try again');
  await until('done', 2);
  for (const { name, data } of disks) assert.ok(readFileSync(join(dev.sd, name)).equals(data), name);
});

test('stops after the disk in progress', async () => {
  const game = games.find(g => g.disks === 5), disks = disksOf(game);
  await open(game);
  await button('Download the 5 disks to the card');
  await until('waiting', 4);
  await button('Stop after this disk');
  await until('done');
  await page.until(`[...document.querySelectorAll('button')].some(b => b.innerText === 'Download the other 4 disks')`);
  assert.deepEqual(disks.map(d => existsSync(join(dev.sd, d.name))), [true, false, false, false, false]);
});
