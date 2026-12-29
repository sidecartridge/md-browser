// The File Manager page in a real browser, against the emulated device.
import assert from 'node:assert/strict';
import { existsSync, mkdirSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';
import { after, before, test } from 'node:test';
import { openPage } from '../browser.mjs';
import { startDevice } from '../device.mjs';

let dev, page;
before(async () => {
  dev = await startDevice();
  mkdirSync(join(dev.sd, 'GAMES'));
  writeFileSync(join(dev.sd, 'GAMES', 'ONE.ST'), Buffer.alloc(737280));
  page = await openPage();
});
after(async () => { await page?.close(); await dev?.stop(); });

const row = name => `[...document.querySelectorAll('tbody tr, .file-row')].find(r => r.innerText.includes(${JSON.stringify(name)}))`;
const clickName = async name => {
  await page.until(`!!${row(name)}`);
  await page.eval(`[...${row(name)}.querySelectorAll('*')].find(e => e.children.length === 0 && e.textContent.trim() === ${JSON.stringify(name)}).setAttribute('data-test', 'hit')`);
  await page.click('[data-test=hit]');
};

test('opens a folder and shows a file\'s details', async () => {
  await page.goto(`${dev.url}/fmanager_home.shtml`);
  await clickName('GAMES');
  await clickName('ONE.ST');
  await page.until(`document.querySelector('.detail-filename')?.getClientRects().length && document.querySelector('.detail-modal').innerText.includes('737280 bytes')`);
  await page.shot(join(dev.dir, 'details.png'));
});

test('loads without errors, and nothing from outside', () => {
  assert.deepEqual([...new Set(page.errors)], []);
  assert.deepEqual(page.leaks, []);
});
