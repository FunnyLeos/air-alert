// Air Alert relay for CapRover.
// Polls alerts.in.ua ONCE with your token and serves the cached result to all headsets.
// (App updates come from GitHub, not from here.)
const express = require('express');
const compression = require('compression');

const PORT = +process.env.PORT || 80;
const TOKEN = process.env.ALERTS_TOKEN || '';
const UPSTREAM = process.env.UPSTREAM_URL || 'https://api.alerts.in.ua/v1/alerts/active.json';
const POLL_MS = Math.max(10, +process.env.POLL_SECONDS || 20) * 1000;
const MAX_AGE_S = +process.env.MAX_AGE_SECONDS || 100;      // older than this -> 503 (clients show "no data")
const RATE_PER_MIN = +process.env.RATE_PER_MIN || 120;       // per client IP
const KEYS = new Set((process.env.CLIENT_KEYS || '').split(',').map(s => s.trim()).filter(Boolean));

if (!TOKEN) console.warn('WARNING: ALERTS_TOKEN is not set - the relay will have no data.');

let cache = { alerts: [], at: 0, error: 'starting' };

async function poll() {
  let wait = POLL_MS;
  try {
    const r = await fetch(UPSTREAM, {
      headers: { Authorization: 'Bearer ' + TOKEN },
      signal: AbortSignal.timeout(10000),
    });
    if (r.status === 429) { wait = 60000; throw new Error('upstream rate limit (429), backing off'); }
    if (!r.ok) throw new Error('upstream HTTP ' + r.status);
    const j = await r.json();
    cache = { alerts: Array.isArray(j.alerts) ? j.alerts : [], at: Date.now(), error: '' };
  } catch (e) {
    cache.error = String(e.message || e);
    console.error(new Date().toISOString(), 'poll failed:', cache.error);
  } finally {
    setTimeout(poll, wait);
  }
}
poll();

const app = express();
app.set('trust proxy', true);          // behind CapRover's nginx
app.disable('x-powered-by');
app.use(compression());

// very small per-IP rate limiter
const hits = new Map();
setInterval(() => hits.clear(), 60000).unref();
function limiter(req, res, next) {
  const n = (hits.get(req.ip) || 0) + 1;
  hits.set(req.ip, n);
  if (n > RATE_PER_MIN) return res.status(429).json({ error: 'slow down' });
  next();
}

function auth(req, res, next) {
  if (KEYS.size && !KEYS.has(req.get('x-client-key') || '')) return res.status(401).json({ error: 'bad access key' });
  next();
}

app.get('/healthz', (req, res) => {
  const age = cache.at ? (Date.now() - cache.at) / 1000 : null;
  res.json({ ok: age !== null && age <= MAX_AGE_S, age_s: age, error: cache.error || undefined });
});

// What the headsets poll. Same alert objects as alerts.in.ua, plus how old the data is.
app.get('/v1/alerts', limiter, auth, (req, res) => {
  const age = cache.at ? (Date.now() - cache.at) / 1000 : Infinity;
  res.set('Cache-Control', 'no-store');
  if (age > MAX_AGE_S) return res.status(503).json({ error: 'no fresh data', detail: cache.error });
  res.json({ alerts: cache.alerts, age_s: Math.round(age * 10) / 10 });
});

app.listen(PORT, () => console.log('air-alert relay listening on', PORT,
  KEYS.size ? `(access keys required: ${KEYS.size})` : '(open access)'));
