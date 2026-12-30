// browser.mjs: headless Chrome for the page tests, through its DevTools
// protocol. Node 22 or later and Chrome; no packages.
//
//   const page = await openPage({ hosts: { 'host:80': 'http://127.0.0.1:9000' } });
//   await page.goto('http://127.0.0.1:8080/browser_home.shtml');
//   await page.until(`document.querySelectorAll('.card').length > 0`);
//   await page.click('.card'); await page.shot('list.png'); await page.close();
//
// hosts sends the requests for a host to another server, so the page under
// test is the one that ships. The files the pages load from public CDNs come
// from emu/content/cdn/ (tools/dev/fetch_content.py). Any other request that
// leaves this computer fails and is listed in page.leaks.
import { spawn, spawnSync } from 'node:child_process';
import { existsSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { basename, dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const ROOT = join(dirname(fileURLToPath(import.meta.url)), '..', '..');
const CDN = join(ROOT, 'emu', 'content', 'cdn');
const CDN_HOSTS = ['cdn.jsdelivr.net', 'cdnjs.cloudflare.com'];
const TYPES = { css: 'text/css', js: 'text/javascript', woff2: 'font/woff2' };
const CHROMES = [process.env.CHROME,
  '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
  '/usr/bin/google-chrome', '/usr/bin/chromium'];
const sleep = ms => new Promise(done => setTimeout(done, ms));

export async function openPage({ hosts = {}, width = 1280, height = 900 } = {}) {
  const chrome = CHROMES.find(p => p && existsSync(p));
  if (!chrome) throw new Error('no Chrome: set CHROME to its path');
  const profile = mkdtempSync(join(tmpdir(), 'md-browser-chrome-'));
  const proc = spawn(chrome, ['--headless=new', '--remote-debugging-port=0', `--user-data-dir=${profile}`,
    '--no-first-run', '--no-default-browser-check', '--disable-extensions', '--mute-audio',
    '--disable-background-networking', 'about:blank'], { stdio: ['ignore', 'ignore', 'pipe'] });
  // If this script is killed, its end of the pipe closes and the shell takes
  // Chrome down with it.
  const guard = spawn('/bin/sh', ['-c', 'read _; kill "$1" 2>/dev/null; sleep 1; rm -rf "$2"; pkill -f -- "$2"', 'guard', proc.pid, profile],
    { stdio: ['pipe', 'ignore', 'ignore'], detached: true });
  const endpoint = await new Promise((done, fail) => {
    let text = '';
    proc.stderr.on('data', d => {
      text += d;
      const m = text.match(/DevTools listening on (ws:\S+)/);
      if (m) done(m[1]);
    });
    proc.on('exit', () => fail(new Error('Chrome did not start: ' + text.slice(-400))));
  });
  const port = new URL(endpoint).port;
  const tab = (await (await fetch(`http://127.0.0.1:${port}/json`)).json()).find(t => t.type === 'page');
  const ws = new WebSocket(tab.webSocketDebuggerUrl);
  await new Promise((done, fail) => { ws.onopen = done; ws.onerror = fail; });

  let next = 0;
  const waiting = new Map(), page = { errors: [], leaks: [], requests: [], failed: [] };
  const send = (method, params = {}) => new Promise((done, fail) => {
    // An answer that never comes must say what was asked, not stop the suite in silence
    const late = setTimeout(() => fail(new Error(`Chrome did not answer ${method} in 60 s: ${JSON.stringify(params).slice(0, 300)}`)), 60000).unref();
    waiting.set(++next, { done: v => { clearTimeout(late); done(v); }, fail: e => { clearTimeout(late); fail(e); }, method });
    ws.send(JSON.stringify({ id: next, method, params }));
  });

  const asked = new Map();  // the addresses, for what failed
  const closed = new AbortController();  // ends what a server never answers
  async function answer({ requestId, request }) {
    const url = new URL(request.url);
    page.requests.push(request.url);
    const key = url.host, port80 = url.port ? url.host : `${url.hostname}:80`;
    const target = hosts[key] || hosts[port80];
    if (target) {
      try {
        // With the origin the browser would give: some hosts only allow
        // pages to read an answer when it is there.
        const origin = request.headers.Origin || await page.eval('location.origin');
        const got = await fetch(target + url.pathname + url.search, { headers: { Origin: origin }, signal: closed.signal });
        const headers = [...got.headers].filter(([n]) => !/^(content-length|connection|transfer-encoding)$/i.test(n))
          .map(([name, value]) => ({ name, value }));
        const body = Buffer.from(await got.arrayBuffer()).toString('base64');
        return await send('Fetch.fulfillRequest', { requestId, responseCode: got.status, responseHeaders: headers, body });
      } catch {
        return await send('Fetch.failRequest', { requestId, errorReason: 'ConnectionFailed' });
      }
    }
    if (CDN_HOSTS.includes(url.hostname)) {
      const name = url.pathname.includes('alpinejs') ? 'alpine.min.js' : basename(url.pathname);
      const file = join(CDN, name);
      if (existsSync(file)) {
        return await send('Fetch.fulfillRequest', { requestId, responseCode: 200, body: readFileSync(file).toString('base64'),
          responseHeaders: [{ name: 'Content-Type', value: TYPES[name.split('.').pop()] || 'text/plain' },
            { name: 'Access-Control-Allow-Origin', value: '*' }] });
      }
    } else if (['127.0.0.1', 'localhost'].includes(url.hostname) || !url.protocol.startsWith('http')) {
      return await send('Fetch.continueRequest', { requestId });
    }
    // Seldom, on a busy computer, Chrome asks for the .ttf of a font whose .woff2 is saved here: not a leak
    if (!(CDN_HOSTS.includes(url.hostname) && url.pathname.endsWith('.ttf') && existsSync(join(CDN, basename(url.pathname, '.ttf') + '.woff2')))) page.leaks.push(request.url);
    return await send('Fetch.failRequest', { requestId, errorReason: 'InternetDisconnected' });
  }

  ws.onmessage = ({ data }) => {
    const m = JSON.parse(data);
    if (m.id) {
      const w = waiting.get(m.id);
      waiting.delete(m.id);
      return m.error ? w.fail(new Error(`${w.method}: ${m.error.message}`)) : w.done(m.result);
    }
    if (m.method === 'Fetch.requestPaused') answer(m.params).catch(error => page.failed.push(`${m.params.request.url}: ${error.message}`));
    if (m.method === 'Network.requestWillBeSent') asked.set(m.params.requestId, m.params.request.url);
    if (m.method === 'Network.loadingFailed') page.failed.push(`${asked.get(m.params.requestId)}: ${m.params.errorText}${m.params.canceled ? ', given up by the page' : ''}`);
    if (m.method === 'Runtime.exceptionThrown') {
      const d = m.params.exceptionDetails;
      page.errors.push(d.exception?.description || d.text);
    }
    if (m.method === 'Runtime.consoleAPICalled' && m.params.type === 'error') {
      page.errors.push(m.params.args.map(a => a.value ?? a.description).join(' '));
    }
  };
  await send('Page.enable');
  await send('Runtime.enable');
  await send('Network.enable');
  await send('Fetch.enable', { patterns: [{ urlPattern: '*' }] });
  await send('Emulation.setDeviceMetricsOverride', { width, height, deviceScaleFactor: 1, mobile: width < 600 });

  return Object.assign(page, {
    send,
    goto: async url => { await send('Page.navigate', { url }); await page.until(`document.readyState === 'complete' && location.href !== 'about:blank'`); },
    // The value of an expression in the page (promises are waited for).
    eval: async expression => {
      const r = await send('Runtime.evaluate', { expression, awaitPromise: true, returnByValue: true });
      if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description || r.exceptionDetails.text);
      return r.result.value;
    },
    until: async (expression, limit = 30000) => {
      const end = Date.now() + limit;
      for (;;) {
        const value = await page.eval(expression).catch(() => false);
        if (value) return value;
        if (Date.now() > end) throw new Error(`not within ${limit} ms: ${expression}\npage errors: ${page.errors.join('; ') || 'none'}`);
        await sleep(50);
      }
    },
    // A real mouse click in the middle of the first visible match, so what
    // covers it, or hides it, fails the test as it would stop a user.
    click: async selector => {
      const at = await page.until(`(() => { const e = [...document.querySelectorAll(${JSON.stringify(selector)})].find(e => e.offsetParent !== null || e.getClientRects().length);
        if (!e) return null; e.scrollIntoView({ block: 'center' }); const r = e.getBoundingClientRect();
        const x = r.x + r.width / 2, y = r.y + r.height / 2, top = document.elementFromPoint(x, y);
        return top && (e.contains(top) || top.contains(e)) ? { x, y } : null; })()`).catch(async error => {
        throw new Error(`${error.message}\nwhat it finds: ${await page.eval(`JSON.stringify([...document.querySelectorAll(${JSON.stringify(selector)})].map(e => {
          const r = e.getBoundingClientRect(), top = document.elementFromPoint(r.x + r.width / 2, r.y + r.height / 2);
          return { is: e.outerHTML.slice(0, 200), at: [r.x, r.y, r.width, r.height], under: top?.outerHTML.slice(0, 200) }; })) + ' in ' + innerWidth + 'x' + innerHeight + ' at ' + location.href`)}`);
      });
      for (const type of ['mousePressed', 'mouseReleased']) await send('Input.dispatchMouseEvent', { type, ...at, button: 'left', clickCount: 1 });
    },
    type: async (selector, text) => {
      await page.click(selector);
      await page.eval(`document.querySelector(${JSON.stringify(selector)}).select?.()`);
      await send('Input.insertText', { text });
    },
    shot: async (file, full = false) => {
      const { data } = await send('Page.captureScreenshot', { format: 'png', captureBeyondViewport: full });
      writeFileSync(file, Buffer.from(data, 'base64'));
    },
    close: async () => {
      closed.abort();
      ws.close();
      guard.kill();
      const gone = new Promise(done => proc.on('exit', done));
      proc.kill();
      await Promise.race([gone, sleep(3000).then(() => proc.kill('SIGKILL'))]);
      spawnSync('pkill', ['-f', '--', profile]);  // helpers that outlived it
      proc.stderr.destroy();  // Chrome's helpers can keep it open, and node would wait for them
      rmSync(profile, { recursive: true, force: true, maxRetries: 5 });
    },
  });
}
