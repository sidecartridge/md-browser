// The File Manager page in a real browser, against the emulated device.
import assert from 'node:assert/strict';
import { existsSync, mkdirSync, readdirSync, readFileSync, writeFileSync } from 'node:fs';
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

const upload = files => page.eval(`(() => {
  const input = document.querySelector('input[type=file][multiple]'), list = new DataTransfer();
  for (const [name, size] of ${JSON.stringify(files)}) list.items.add(new File([new Uint8Array(size).fill(7)], name));
  input.files = list.files;
  input.dispatchEvent(new Event('change', { bubbles: true }));
})()`);
const onCard = () => readdirSync(join(dev.sd, 'UP')).sort();

test('uploads files, and Cancel ends the one under way', async () => {
  mkdirSync(join(dev.sd, 'UP'));
  writeFileSync(join(dev.sd, 'UP', 'TWO.ST'), 'mine');
  await page.goto(`${dev.url}/fmanager_home.shtml`);
  await clickName('UP');
  await page.until(`!!${row('TWO.ST')}`);
  await upload([['ONE.ST', 20000], ['TWO.ST', 30 << 20]]);
  await page.until(`document.querySelectorAll('.upload-modal progress')[1]?.value > 0`);
  await page.eval(`[...document.querySelectorAll('button')].find(b => b.innerText === 'Cancel All').click()`);
  await page.until(`document.querySelector('.upload-modal').getClientRects().length === 0 && !!${row('ONE.ST')}`);
  assert.deepEqual(onCard(), ['ONE.ST', 'TWO.ST']);
  assert.equal(readFileSync(join(dev.sd, 'UP', 'ONE.ST')).length, 20000);
  assert.equal(readFileSync(join(dev.sd, 'UP', 'TWO.ST'), 'utf8'), 'mine');
});

test('says why an upload fails, and leaves nothing of it', async () => {
  mkdirSync(join(dev.sd, 'UP', 'FOLDER.ST'));
  await upload([['FOLDER.ST', 100], ['NEVER.ST', 100]]);
  await page.until(`document.body.innerText.includes('Upload start failed: A folder already has that name')`);
  assert.deepEqual(onCard(), ['FOLDER.ST', 'ONE.ST', 'TWO.ST']);
});

test('a closed page leaves no half file', async () => {
  await upload([['THREE.ST', 30 << 20]]);
  await page.until(`document.querySelector('.upload-modal progress')?.value > 0`);
  await page.goto(`${dev.url}/fmanager_home.shtml`);
  for (let n = 0; n < 50 && onCard().length > 3; n++) await new Promise(r => setTimeout(r, 100));
  assert.deepEqual(onCard(), ['FOLDER.ST', 'ONE.ST', 'TWO.ST']);
});

test('loads without errors, and nothing from outside', () => {
  assert.deepEqual([...new Set(page.errors)], []);
  assert.deepEqual(page.leaks, []);
});
