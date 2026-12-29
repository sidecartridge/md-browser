// What the suites of a game's view share: the made-up storage, an emulated
// device that uses it, and a browser.
import { execFileSync } from 'node:child_process';
import { mkdtempSync, readFileSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { after, before } from 'node:test';
import { fileURLToPath } from 'node:url';
import Store from '../../rp/src/fs/store.js';
import { openPage } from './browser.mjs';
import { startContent, startDevice } from './device.mjs';

const dir = mkdtempSync(join(tmpdir(), 'md-browser-game-'));
export const file = path => { const b = readFileSync(join(dir, 'v2', path)); return b.buffer.slice(b.byteOffset, b.byteOffset + b.length); };
export let dev, store, page, games;
before(async () => {
  execFileSync('python3', [fileURLToPath(new URL('./make_content.py', import.meta.url)), dir]);
  games = Store.parseCatalog(file('console/CATALOG.BIN')).letters.flatMap(l => Store.parseIndex(file(`console/INDEX/${l.letter}.IDX`), l));
  store = await startContent(dir);
  dev = await startDevice({ HOST: `${store.seen}/v2` });
  page = await openPage({ hosts: { [new URL(store.seen).host]: store.url } });
});
after(async () => { await page?.close(); await dev?.stop(); await store?.stop(); rmSync(dir, { recursive: true, force: true }); });

export const disksOf = game => Store.parseSet(file(Store.setPath(game)), game.set, game.disks, game.setCrc)
  .map(d => ({ name: Store.cardName(d.label), data: Buffer.from(file(d.path)) }));
export const text = selector => page.eval(`document.querySelector(${JSON.stringify(selector)})?.innerText`);
export const states = () => page.eval(`[...document.querySelectorAll('.game-disk-state')].map(e => e.innerText)`);
export const until = (state, count = 1) => page.until(`document.querySelectorAll('.game-disk-state.is-${state}').length === ${count}`, 60000);
export const button = label => page.until(`(() => { for (const b of document.querySelectorAll('button')) b.classList.toggle('wanted', b.innerText.trim() === ${JSON.stringify(label)});
  return !!document.querySelector('.wanted'); })()`)
  .then(() => page.click('.wanted'));
export const knobs = how => fetch(`${store.url}/_knobs?${how}`);
export const fail = how => knobs(`fail=${how}`);
export const open = async game => {
  await page.send('Page.navigate', { url: 'about:blank' });
  await page.goto(`${dev.url}/browser_home.shtml#game=${Store.hex(game.id)}`);
  await page.until(`document.querySelectorAll('.game-disk').length === ${game.disks}`);
};
