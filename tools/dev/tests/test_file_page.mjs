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
  await page.until(`!!${row('GAMES')}`);
  assert.equal(page.requests.filter(url => url.includes('/copy_status.cgi')).length, 1);  // it starts once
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
  await page.until(`document.body.innerText.includes('FOLDER.ST was not uploaded: A folder already has that name.')`);
  assert.deepEqual(onCard(), ['FOLDER.ST', 'ONE.ST', 'TWO.ST']);
});

test('a closed page leaves no half file', async () => {
  await upload([['THREE.ST', 30 << 20]]);
  await page.until(`document.querySelector('.upload-modal progress')?.value > 0`);
  await page.goto(`${dev.url}/fmanager_home.shtml`);
  for (let n = 0; n < 50 && onCard().length > 3; n++) await new Promise(r => setTimeout(r, 100));
  assert.deepEqual(onCard(), ['FOLDER.ST', 'ONE.ST', 'TWO.ST']);
});

test('Cancel and then a closed page leave no half file either', async () => {
  await page.goto(`${dev.url}/fmanager_home.shtml`);
  await clickName('UP');
  await page.until(`!!${row('ONE.ST')}`);
  await upload([['FOUR.ST', 30 << 20]]);
  await page.until(`document.querySelector('.upload-modal progress')?.value > 0`);
  // Both in one go, so the piece under way has not been answered
  await page.eval(`[...document.querySelectorAll('button')].find(b => b.innerText === 'Cancel All').click(); location.reload()`);
  for (let n = 0; n < 50 && onCard().length > 3; n++) await new Promise(r => setTimeout(r, 100));
  assert.deepEqual(onCard(), ['FOLDER.ST', 'ONE.ST', 'TWO.ST']);
});

test('an upload started again elsewhere says so, and keeps the other one', async () => {
  await page.goto(`${dev.url}/fmanager_home.shtml`);
  await clickName('UP');
  await page.until(`!!${row('ONE.ST')}`);
  await upload([['FIVE.ST', 30 << 20]]);
  await page.until(`document.querySelector('.upload-modal progress')?.value > 0`);
  assert.equal((await (await fetch(`${dev.url}/upload_start.cgi?token=ELSE&folder=/UP&src=FIVE.ST`)).json()).status, 'started');
  await page.until(`document.body.innerText.includes('FIVE.ST was not uploaded') && document.body.innerText.includes('it is still there') && document.body.innerText.includes('ended or started again')`);
  assert.ok(onCard().includes('FIVE.ST.uploading'));
  await fetch(`${dev.url}/upload_cancel.cgi?token=ELSE`);
  assert.deepEqual(onCard(), ['FOLDER.ST', 'ONE.ST', 'TWO.ST']);
});

test('an upload whose last answer is lost does not say that it failed', async () => {
  await page.eval(`(() => { const real = window.fetch; window.fetch = async (url, ...more) => {
    const answer = await real(url, ...more);
    if (String(url).startsWith('/upload_end')) { window.fetch = real; throw new TypeError('Failed to fetch'); }
    return answer; }; })()`);
  await upload([['SIX.ST', 100]]);
  await page.until(`document.body.innerText.includes('The connection was lost at the end of SIX.ST: look whether it is on the card.')`);
  assert.deepEqual(onCard(), ['FOLDER.ST', 'ONE.ST', 'SIX.ST', 'TWO.ST']);
});

test('a download to the computer that fails gives its place back', async () => {
  await page.goto(`${dev.url}/fmanager_home.shtml`);
  await clickName('UP');
  await page.until(`!!${row('ONE.ST')}`);
  // One more than the device's four places
  const errors = await page.eval(`(async () => { const real = window.fetch, got = [], app = Alpine.$data(document.body);
    const say = app.showBanner; app.showBanner = text => got.push(text); app.detailFile = { n: 'ONE.ST' };
    window.fetch = (url, ...more) => String(url).startsWith('/download_chunk') ? Promise.resolve(new Response('{"error":"gone"}')) : real(url, ...more);
    for (let n = 0; n < 5; n++) { await app.downloadFile(); await new Promise(r => setTimeout(r, 300)); }
    window.fetch = real; app.showBanner = say; return got; })()`);
  assert.deepEqual(errors, Array(5).fill('Download chunk 1 failed: gone'));
});

test('the windows list folders and files in the order of the page', async () => {
  for (const name of ['zeta', 'Beta', '_tools', '10', 'alpha', 'B-side']) mkdirSync(join(dev.sd, 'SORT', name), { recursive: true });
  for (const name of ['z.st', 'B.ST', '_a.st', 'a.st']) writeFileSync(join(dev.sd, 'SORT', name), 'x');
  const folders = ['10', '_tools', 'alpha', 'B-side', 'Beta', 'zeta'], files = ['_a.st', 'a.st', 'B.ST', 'z.st'];
  await page.goto(`${dev.url}/fmanager_home.shtml`);
  await clickName('SORT');
  await page.until(`!!${row('zeta')}`);
  const app = 'Alpine.$data(document.body)';
  assert.deepEqual(await page.eval(`${app}.itemsSorted().map(i => i.n).filter(n => n !== '..')`), [...folders, ...files]);
  await page.eval(`${app}.openCopyDialog({ n: 'z.st', a: 0 })`);
  const shown = window => page.eval(`[...document.querySelectorAll('.folder-list')].filter(l => l.getClientRects().length)
    .flatMap(l => [...l.querySelectorAll('${window}')].map(e => e.innerText.trim())).filter(n => n !== '..')`);
  const visible = selector => page.until(`[...document.querySelectorAll('.folder-list ${selector}')].some(e => e.getClientRects().length && e.innerText.trim() === 'zeta')`);
  await visible('button');
  assert.deepEqual(await shown('button'), folders);
  await page.eval(`${app}.closeCopyDialog(); ${app}.imageImportVisible = true; ${app}.imageImportFolder = '/SORT'; ${app}.loadImageImportItems('/SORT')`);
  await visible('.image-import-name');
  assert.deepEqual(await shown('.image-import-name'), [...folders, ...files]);
  await page.eval(`${app}.closeImageImportDialog()`);
});

test('a folder that can\'t be read says so, and does not look empty', async () => {
  const app = 'Alpine.$data(document.body)', banner = text => page.until(`${app}.bannerVisible && ${app}.bannerMessage.includes(${JSON.stringify(text)})`);
  await page.eval(`(() => { const a = ${app}; a.closeBanner(); a.folder = '/GONE'; a.load(0, '/GONE'); })()`);
  await banner('Folder not shown: The folder does not exist');
  await page.eval(`(() => { const a = ${app}; a.closeBanner(); a.copyDestinationFolder = '/GONE'; a.loadCopyDestinationFolders('/GONE'); })()`);
  await banner('Folders not shown: The folder does not exist');
  await page.eval(`(async () => { const real = window.fetch, a = ${app}; a.closeBanner(); a.folder = '/';
    window.fetch = () => Promise.reject(new TypeError('Failed to fetch')); a.load(0, '/'); await new Promise(r => setTimeout(r, 100)); window.fetch = real; })()`);
  await banner('Folder not shown: the Multi-device does not answer');
  await page.eval(`${app}.closeBanner()`);
});

test('Contribute opens its window here too', async () => {
  await page.eval(`[...document.querySelectorAll('a')].find(a => a.innerText.trim() === 'Contribute').click()`);
  assert.equal(await page.eval(`document.querySelector('#contribute').open`), true);
  await page.click('#contribute [data-close]');
  assert.equal(await page.eval(`document.querySelector('#contribute').open`), false);
});

test('loads without errors, and nothing from outside', () => {
  assert.deepEqual([...new Set(page.errors)], []);
  assert.deepEqual(page.leaks, [], `from outside: ${page.leaks.join(', ')}\nfailed before: ${page.failed.join('\n')}`);
});
