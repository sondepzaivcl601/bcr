const express = require('express');
const fs = require('fs');
const path = require('path');

const SOURCE = 'https://matched-jewel-challenge-perfume.trycloudflare.com/api/bcr';
const OUT = path.join(__dirname, 'bcr.json');
const PORT = process.env.PORT || 3000;
const REFRESH_MS = 5000;
const HISTORY_LIMIT = 20;

let cache = { latest: null, history: [] };
let lastError = null;

function toBcr(item) {
  const results = typeof item.results === 'string' ? item.results : '';
  const arr = results.split('');
  return {
    ban: item.ban,
    good_road: item.good_road || '',
    results,
    results_array: arr,
    phien_moi_nhat: arr.length ? arr[arr.length - 1] : null,
    so_phien: arr.length,
    update_at: item.update_at || null
  };
}

async function fetchData() {
  const res = await fetch(SOURCE, {
    headers: { Accept: 'application/json', 'User-Agent': 'Mozilla/5.0' }
  });
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  const json = await res.json();
  const list = Array.isArray(json.data) ? json.data : null;
  if (!list || list.length === 0) {
    throw new Error('API khong tra ve data hop le');
  }
  const mapped = list.map(toBcr);
  return { latest: mapped[0], history: mapped.slice(0, HISTORY_LIMIT) };
}

async function refresh() {
  try {
    const data = await fetchData();
    cache = data;
    lastError = null;
    try {
      fs.writeFileSync(OUT, JSON.stringify(data, null, 2), 'utf8');
    } catch (_) { /* Render ephemeral, bo qua loi ghi file */ }
    console.log(`[${new Date().toISOString()}] bcr ban ${data.latest.ban} - ${data.latest.so_phien} phien`);
  } catch (e) {
    lastError = e.message;
    console.error('Refresh loi:', e.message);
  }
}

const app = express();

app.get('/api/tx/bcr', (req, res) => {
  if (!cache.latest) {
    return res.status(503).json({ error: 'Chua co du lieu', detail: lastError });
  }
  res.json(cache.latest);
});

app.get('/api/tx/bcr/history', (req, res) => {
  if (!cache.history.length) {
    return res.status(503).json({ error: 'Chua co du lieu', detail: lastError });
  }
  res.json(cache.history);
});

app.get('/api/tx/bcr/health', (req, res) => {
  res.json({
    ok: !!cache.latest,
    lastError,
    ban: cache.latest?.ban ?? null,
    historyCount: cache.history.length
  });
});

app.listen(PORT, () => {
  console.log(`BCR API chay tai http://localhost:${PORT}/api/tx/bcr`);
  refresh();
  setInterval(refresh, REFRESH_MS);
});
