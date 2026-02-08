const EXCHANGES = ["binance", "okx", "edgex", "lighter"];
const EXCHANGE_COLORS = {
  binance: "#f0b90b",
  okx: "#60a5fa",
  edgex: "#34d399",
  lighter: "#f472b6",
};

const exchangeGrid = document.getElementById("exchangeGrid");
const maxSpreadBody = document.getElementById("maxSpreadBody");
const maxFundingBody = document.getElementById("maxFundingBody");
const connStatus = document.getElementById("connStatus");
const symbolStatus = document.getElementById("symbolStatus");
const tsStatus = document.getElementById("tsStatus");
const wsInput = document.getElementById("wsUrl");
const connectBtn = document.getElementById("connectBtn");
const symbolRow = document.getElementById("symbolRow");
const priceCanvas = document.getElementById("priceChart");
const chartLegend = document.getElementById("chartLegend");

let socket = null;
let selectedSymbol = "BTC";
let latestSnapshot = null;
const priceHistory = {};

function fmt(value, digits = 4) {
  if (value === null || value === undefined || value === "") return "-";
  const number = Number(value);
  if (!Number.isFinite(number)) return "-";
  return number.toFixed(digits);
}

function fmtMs(ms) {
  if (ms === null || ms === undefined) return "-";
  return `${Math.floor(Number(ms) / 1000)}s`;
}

function ensureHistory(symbol) {
  if (!priceHistory[symbol]) {
    priceHistory[symbol] = {};
    EXCHANGES.forEach((exchange) => {
      priceHistory[symbol][exchange] = [];
    });
  }
}

function pushMidPoint(symbol, exchange, value) {
  ensureHistory(symbol);
  const points = priceHistory[symbol][exchange];
  points.push({ ts: Date.now(), value: Number(value) });
  if (points.length > 240) points.shift();
}

function renderSymbolButtons(symbols) {
  symbolRow.innerHTML = "";
  symbols.forEach((symbol) => {
    const button = document.createElement("button");
    button.className = `symbol-btn ${selectedSymbol === symbol ? "active" : ""}`;
    button.textContent = symbol;
    button.onclick = () => {
      selectedSymbol = symbol;
      renderSnapshot(latestSnapshot);
    };
    symbolRow.appendChild(button);
  });
}

function updateExchangeCards(symbolData) {
  exchangeGrid.innerHTML = "";

  EXCHANGES.forEach((exchange) => {
    const bbo = symbolData?.bbo?.[exchange];
    const funding = symbolData?.funding?.[exchange];
    const stale = symbolData?.stale?.[exchange] || {};

    const card = document.createElement("article");
    card.className = "card";
    card.innerHTML = `
      <div class="card-head">
        <h3>${exchange}</h3>
        <span class="small">bbo ${fmtMs(stale.bbo_age_ms)} | funding ${fmtMs(stale.funding_age_ms)}</span>
      </div>
      <div class="row"><span>Bid</span><strong>${fmt(bbo?.bid, 4)}</strong></div>
      <div class="row"><span>Ask</span><strong>${fmt(bbo?.ask, 4)}</strong></div>
      <div class="row"><span>Mid</span><strong>${fmt(bbo?.mid, 4)}</strong></div>
      <div class="row"><span>Funding</span><strong class="${Number(funding?.rate_bps || 0) >= 0 ? "bad" : "good"}">${fmt(funding?.rate_bps, 4)} bps</strong></div>
    `;
    exchangeGrid.appendChild(card);
  });
}

function updateMaxSpreadTable(symbolEntries) {
  maxSpreadBody.innerHTML = "";
  Object.entries(symbolEntries).forEach(([symbol, data]) => {
    const maxSpread = data.max_spread;
    const tr = document.createElement("tr");
    if (!maxSpread) {
      tr.innerHTML = `<td>${symbol}</td><td colspan="5">-</td>`;
    } else {
      const netBps = Number(maxSpread.spread_bps || 0);
      tr.innerHTML = `
        <td>${symbol}</td>
        <td>${maxSpread.buy_exchange}</td>
        <td>${maxSpread.sell_exchange}</td>
        <td>${fmt(maxSpread.gross_spread_bps, 3)}</td>
        <td>${fmt(maxSpread.total_fee_bps, 3)}</td>
        <td class="${netBps >= 0 ? "good" : "bad"}">${fmt(maxSpread.spread_bps, 3)}</td>
      `;
    }
    maxSpreadBody.appendChild(tr);
  });
}

function updateMaxFundingTable(symbolEntries) {
  maxFundingBody.innerHTML = "";
  Object.entries(symbolEntries).forEach(([symbol, data]) => {
    const maxFunding = data.max_funding_diff;
    const tr = document.createElement("tr");
    if (!maxFunding) {
      tr.innerHTML = `<td>${symbol}</td><td colspan="3">-</td>`;
    } else {
      tr.innerHTML = `
        <td>${symbol}</td>
        <td>${maxFunding.long_exchange}</td>
        <td>${maxFunding.short_exchange}</td>
        <td class="good">${fmt(maxFunding.diff_bps, 4)}</td>
      `;
    }
    maxFundingBody.appendChild(tr);
  });
}

function drawPriceChart(symbol) {
  const ctx = priceCanvas.getContext("2d");
  const width = priceCanvas.clientWidth;
  const height = priceCanvas.height;
  priceCanvas.width = width;

  ctx.clearRect(0, 0, width, height);
  ctx.strokeStyle = "rgba(204,228,255,0.24)";
  ctx.beginPath();
  ctx.moveTo(0, height - 24);
  ctx.lineTo(width, height - 24);
  ctx.stroke();

  const history = priceHistory[symbol];
  if (!history) {
    return;
  }

  const allValues = [];
  EXCHANGES.forEach((exchange) => {
    history[exchange].forEach((point) => allValues.push(point.value));
  });
  if (allValues.length < 2) {
    return;
  }

  const min = Math.min(...allValues);
  const max = Math.max(...allValues);
  const span = Math.max(max - min, 1e-9);

  EXCHANGES.forEach((exchange) => {
    const points = history[exchange];
    if (!points || points.length < 2) {
      return;
    }

    ctx.lineWidth = 2;
    ctx.strokeStyle = EXCHANGE_COLORS[exchange];
    ctx.beginPath();

    points.forEach((point, index) => {
      const x = (index / (points.length - 1)) * (width - 10) + 5;
      const normalized = (point.value - min) / span;
      const y = (height - 34) - normalized * (height - 52);
      if (index === 0) ctx.moveTo(x, y);
      else ctx.lineTo(x, y);
    });

    ctx.stroke();
  });
}

function renderLegend() {
  chartLegend.innerHTML = "";
  EXCHANGES.forEach((exchange) => {
    const item = document.createElement("div");
    item.className = "legend-item";
    item.innerHTML = `<span class="swatch" style="background:${EXCHANGE_COLORS[exchange]}"></span>${exchange}`;
    chartLegend.appendChild(item);
  });
}

function ingestForChart(snapshot) {
  const symbols = snapshot.symbols || {};
  Object.entries(symbols).forEach(([symbol, data]) => {
    ensureHistory(symbol);
    EXCHANGES.forEach((exchange) => {
      const mid = data?.bbo?.[exchange]?.mid;
      if (mid !== undefined && mid !== null && mid !== "") {
        pushMidPoint(symbol, exchange, mid);
      }
    });
  });
}

function renderSnapshot(snapshot) {
  if (!snapshot) return;

  latestSnapshot = snapshot;
  ingestForChart(snapshot);

  const symbols = Object.keys(snapshot.symbols || {});
  if (!symbols.length) return;

  if (!symbols.includes(selectedSymbol)) {
    selectedSymbol = (snapshot.default_symbol || symbols[0]).toUpperCase();
  }

  renderSymbolButtons(symbols);

  const symbolData = snapshot.symbols[selectedSymbol] || {};
  symbolStatus.textContent = `Symbol: ${selectedSymbol}`;
  tsStatus.textContent = `Updated: ${new Date(snapshot.ts_ms).toLocaleTimeString()}`;

  updateExchangeCards(symbolData);
  updateMaxSpreadTable(snapshot.symbols);
  updateMaxFundingTable(snapshot.symbols);
  drawPriceChart(selectedSymbol);
}

function connect() {
  if (socket) {
    socket.close();
  }

  connStatus.textContent = "Connecting...";
  const wsUrl = wsInput.value.trim();
  socket = new WebSocket(wsUrl);

  socket.onopen = () => {
    connStatus.textContent = `Connected ${wsUrl}`;
  };

  socket.onclose = () => {
    connStatus.textContent = "Disconnected";
  };

  socket.onerror = () => {
    connStatus.textContent = "Error";
  };

  socket.onmessage = (event) => {
    try {
      const msg = JSON.parse(event.data);
      if (msg.event === "monitor.snapshot") {
        renderSnapshot(msg.payload);
      }
    } catch {
      connStatus.textContent = "Parse error";
    }
  };
}

renderLegend();
connectBtn.addEventListener("click", connect);
connect();
