const express = require('express');

const SOURCE = 'https://matched-jewel-challenge-perfume.trycloudflare.com/api/bcr';
const PORT = process.env.PORT || 3000;
const REFRESH_MS = 5000;

let cache = null;
let lastError = null;

async function fetchData() {
  const res = await fetch(SOURCE, {
    headers: { Accept: 'application/json', 'User-Agent': 'Mozilla/5.0' }
  });
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  const json = await res.json();
  if (!json || !Array.isArray(json.data)) {
    throw new Error('API khong tra ve data hop le');
  }
  return json; // giu nguyen 100% format goc: { code, data, message }
}

async function refresh() {
  try {
    const data = await fetchData();
    cache = data;
    lastError = null;
    console.log(`[${new Date().toISOString()}] bcr refreshed (${data.data.length} ban)`);
  } catch (e) {
    lastError = e.message;
    console.error('Refresh loi:', e.message);
  }
}

const app = express();

app.get('/api/bcr', (req, res) => {
  if (!cache) {
    return res.status(503).json({ error: 'Chua co du lieu', detail: lastError });
  }
  res.json(cache); // tra ve y nguyen: { code, data, message }
});

app.listen(PORT, () => {
  console.log(`BCR API chay tai http://localhost:${PORT}/api/bcr`);
  refresh();
  setInterval(refresh, REFRESH_MS);
});
