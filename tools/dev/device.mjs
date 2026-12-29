// device.mjs: tools/dev/emu.py for the page tests, which run in Node.
//
//   const dev = await startDevice({ HOST: 'http://10.0.2.2:9000/v2' });
//   dev.url, dev.sd (the card's folder), dev.dir (its log and pictures); dev.stop()
import { spawn } from 'node:child_process';
import { createServer } from 'node:net';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const DEV = dirname(fileURLToPath(import.meta.url));

const freePort = () => new Promise(done => {
  const s = createServer().listen(0, '127.0.0.1', () => { const { port } = s.address(); s.close(() => done(port)); });
});

// A child that outlives its suite would keep node waiting for it.
async function end(proc, signal) {
  const gone = new Promise(done => proc.once('exit', done));
  proc.kill(signal);
  const late = setTimeout(() => { console.log(`# ${proc.spawnargs[1]} had to be killed`); proc.kill('SIGKILL'); }, 5000);
  if (proc.exitCode === null && proc.signalCode === null) await gone;
  clearTimeout(late);
  proc.stdout.destroy();  // it can stay open after the child has gone
}

export async function startDevice(settings = {}) {
  const port = await freePort();
  const proc = spawn('python3', [join(DEV, 'emu.py'), '--port', port,
    ...Object.entries(settings).map(([k, v]) => `${k}=${v}`)], { stdio: ['ignore', 'pipe', 'inherit'] });
  const text = await new Promise((done, fail) => {
    let out = '';
    proc.stdout.on('data', d => { out += d; if (out.includes('Ctrl-C')) done(out); });
    proc.on('exit', code => fail(new Error(`emu.py ended (${code})`)));
  });
  const field = name => text.match(new RegExp(`^${name}: +(.*)$`, 'm'))[1];
  // SIGINT, as Ctrl-C: emu.py then stops its Hatari.
  return { url: `http://127.0.0.1:${port}`, sd: field('card'), dir: dirname(field('log')), stop: () => end(proc, 'SIGINT') };
}

// tools/dev/content_server.py serving a folder; url for this computer, seen
// for the emulated device.
export async function startContent(root) {
  const port = await freePort();
  const proc = spawn('python3', [join(DEV, 'content_server.py'), '--root', root, '--port', port], { stdio: ['ignore', 'pipe', 'inherit'] });
  await new Promise((done, fail) => { proc.stdout.once('data', done); proc.on('exit', code => fail(new Error(`content_server.py ended (${code})`))); });
  return { url: `http://127.0.0.1:${port}`, seen: `http://10.0.2.2:${port}`, stop: () => end(proc, 'SIGTERM') };
}
