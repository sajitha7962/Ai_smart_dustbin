/**
 * dashboard.js – AI Smart Dustbin Real-Time Dashboard
 *
 * Polls Flask API every 1 second and updates all UI elements:
 *   - Fill percentage & bar
 *   - Dustbin visualisation (animated fill)
 *   - Status card + colour theming
 *   - Connection badge
 *   - Live Chart.js graph (rolling 200-point window)
 *   - Filling rate
 *   - ML prediction (polls every 10 s to reduce compute load)
 *
 * All displayed values come from the real Arduino via the Flask API.
 * No fake / random values are used anywhere.
 */

'use strict';

/* ── Constants ───────────────────────────────────────────────────────────── */
const POLL_INTERVAL_MS       = 1000;   // latest + status poll
const PREDICTION_INTERVAL_MS = 10000; // prediction poll (ML is heavier)
const MAX_GRAPH_POINTS       = 200;   // rolling window for live chart

/* ── Element references ──────────────────────────────────────────────────── */
const elFill           = document.getElementById('stat-fill');
const elFillBar        = document.getElementById('stat-fill-bar');
const elDistance       = document.getElementById('stat-distance');
const elStatus         = document.getElementById('stat-status');
const elStatusPulse    = document.getElementById('status-pulse');
const elRate           = document.getElementById('stat-rate');
const elRateUnit       = document.getElementById('stat-rate-unit');
const elRateSub        = document.getElementById('stat-rate-sub');
const elLastUpdated    = document.getElementById('last-updated');
const elBadge          = document.getElementById('connection-badge');
const elBadgeLabel     = document.getElementById('badge-label');
const elFullBanner     = document.getElementById('full-alert-banner');

// Dustbin visual
const elBinFill        = document.getElementById('bin-fill');
const elWasteTexture   = document.getElementById('waste-texture');
const elBinPctLabel    = document.getElementById('bin-pct-label');
const elBinStatusLabel = document.getElementById('bin-status-label');
const elBinLid         = document.getElementById('bin-lid');
const elBinBody        = document.getElementById('bin-body');

// AI panel
const elAiMessage      = document.getElementById('ai-message');
const elAiEta          = document.getElementById('ai-eta');
const elAiHours        = document.getElementById('ai-hours');
const elAiReadings     = document.getElementById('ai-readings');
const elAiMinReadings  = document.getElementById('ai-min-readings');
const elAiDataBar      = document.getElementById('ai-data-bar');
const elAiDataBarLabel = document.getElementById('ai-data-bar-label');

// Wrap the whole body for status data-attribute theming
const elBody           = document.body;


/* ── Chart.js setup ─────────────────────────────────────────────────────── */
const ctx = document.getElementById('fill-chart').getContext('2d');

const chartData = {
  labels:   [],
  datasets: [
    {
      label:           'Fill Level (%)',
      data:            [],
      borderColor:     '#58a6ff',
      backgroundColor: 'rgba(88,166,255,0.08)',
      borderWidth:     2,
      pointRadius:     0,
      pointHitRadius:  10,
      tension:         0.35,
      fill:            true,
    },
    {
      // 90% threshold annotation line
      label:           '90% Threshold',
      data:            [],
      borderColor:     'rgba(248,81,73,0.65)',
      borderWidth:     1.5,
      borderDash:      [6, 4],
      pointRadius:     0,
      tension:         0,
      fill:            false,
    }
  ]
};

const fillChart = new Chart(ctx, {
  type: 'line',
  data: chartData,
  options: {
    responsive:          true,
    maintainAspectRatio: false,
    animation:           { duration: 250 },
    interaction:         { mode: 'index', intersect: false },
    plugins: {
      legend: {
        labels: {
          color:    '#8b949e',
          font:     { size: 12, family: 'Inter' },
          boxWidth: 16,
        }
      },
      tooltip: {
        backgroundColor: '#1c2333',
        borderColor:     '#30363d',
        borderWidth:     1,
        titleColor:      '#e6edf3',
        bodyColor:       '#8b949e',
        callbacks: {
          label: ctx => ` ${ctx.parsed.y.toFixed(1)}%`
        }
      }
    },
    scales: {
      x: {
        ticks: {
          color:       '#484f58',
          font:        { size: 10 },
          maxRotation: 0,
          maxTicksLimit: 10,
        },
        grid: { color: 'rgba(48,54,61,0.5)' }
      },
      y: {
        min: 0,
        max: 100,
        ticks: {
          color:    '#484f58',
          font:     { size: 11 },
          callback: v => v + '%',
          stepSize: 10,
        },
        grid: { color: 'rgba(48,54,61,0.5)' }
      }
    }
  }
});


/* ── Helpers ─────────────────────────────────────────────────────────────── */

/**
 * Extract HH:MM:SS from a "YYYY-MM-DD HH:MM:SS" or Date object.
 */
function timeLabel(ts) {
  if (!ts) return '--:--:--';
  if (ts instanceof Date) return ts.toLocaleTimeString('en-GB');
  // Backend timestamp format: "2026-08-11 15:30:20"
  const parts = ts.split(' ');
  return parts.length > 1 ? parts[1] : ts;
}

/** Clamp a value between min and max. */
function clamp(v, min, max) { return Math.max(min, Math.min(max, v)); }

/** Add a point to the live chart rolling window. */
function pushChartPoint(label, value) {
  chartData.labels.push(label);
  chartData.datasets[0].data.push(value);
  // Keep threshold line in sync
  chartData.datasets[1].data.push(90);

  // Rolling window: remove oldest if over limit
  if (chartData.labels.length > MAX_GRAPH_POINTS) {
    chartData.labels.shift();
    chartData.datasets[0].data.shift();
    chartData.datasets[1].data.shift();
  }

  fillChart.update('none'); // 'none' = skip animation for live data
}

/** Apply status-based CSS class to the whole body (drives colour theming). */
function applyStatusTheme(status) {
  elBody.dataset.status = status;          // CSS [data-status="…"] selectors
}

/** Update the fill % bar inside the fill stat card. */
function updateFillBar(pct) {
  elFillBar.style.width = clamp(pct, 0, 100) + '%';
}

/** Animate the dustbin visualisation fill height. */
function updateBinVisual(pct) {
  const h = clamp(pct, 0, 100);
  elBinFill.style.height      = h + '%';
  elWasteTexture.style.height = h + '%';
  elBinPctLabel.textContent   = h.toFixed(1) + '%';

  // Open lid when bin is very full (≥ 90 %)
  if (h >= 90) {
    elBinLid.classList.add('open');
  } else {
    elBinLid.classList.remove('open');
  }
}

/** Map status string to a colour value (for dynamic CSS we use data-status). */
const STATUS_LABELS = {
  'NORMAL':       'NORMAL',
  'MEDIUM':       'MEDIUM',
  'ALMOST FULL':  'ALMOST FULL',
  'DUSTBIN FULL': 'DUSTBIN FULL',
};


/* ── Load historical data into chart on startup ──────────────────────────── */
async function loadHistory() {
  try {
    const resp = await fetch('/api/history');
    if (!resp.ok) return;
    const rows = await resp.json();

    rows.forEach(row => {
      const label = timeLabel(row.timestamp);
      chartData.labels.push(label);
      chartData.datasets[0].data.push(row.fill_percentage);
      chartData.datasets[1].data.push(90);
    });

    // Trim to window
    while (chartData.labels.length > MAX_GRAPH_POINTS) {
      chartData.labels.shift();
      chartData.datasets[0].data.shift();
      chartData.datasets[1].data.shift();
    }

    fillChart.update();
    console.log(`[History] Loaded ${rows.length} historical readings.`);
  } catch (err) {
    console.warn('[History] Could not load historical data:', err);
  }
}


/* ── Main polling: /api/latest ───────────────────────────────────────────── */

// Track whether the latest timestamp changed (to avoid duplicate chart points)
let _lastTimestamp = null;

async function pollLatest() {
  try {
    const resp = await fetch('/api/latest');
    if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
    const data = await resp.json();

    const fill      = data.fill_percentage;
    const dist      = data.distance_cm;
    const status    = data.status || 'NORMAL';
    const connected = data.connected;
    const ts        = data.timestamp;

    // ── Connection badge ───────────────────────────────────────────────
    if (connected) {
      elBadge.className      = 'badge badge-connected';
      elBadgeLabel.textContent = '🟢 Arduino Connected';
    } else {
      elBadge.className      = 'badge badge-disconnected';
      elBadgeLabel.textContent = '🔴 Arduino Disconnected';
    }

    // If no valid data yet
    if (fill === null || fill === undefined) {
      elFill.textContent     = '--';
      elDistance.textContent = '--';
      elStatus.textContent   = 'Waiting…';
      elBinStatusLabel.textContent = 'Waiting for data…';
      return;
    }

    // ── Stat cards ─────────────────────────────────────────────────────
    elFill.textContent     = fill.toFixed(1);
    elDistance.textContent = dist !== null ? dist.toFixed(1) : '--';
    elStatus.textContent   = status;
    elLastUpdated.textContent = timeLabel(ts);

    // ── Fill bar ───────────────────────────────────────────────────────
    updateFillBar(fill);

    // ── Status theming ─────────────────────────────────────────────────
    applyStatusTheme(status);
    elBinStatusLabel.textContent = status;

    // ── Full alert banner ──────────────────────────────────────────────
    if (fill >= 90) {
      elFullBanner.classList.remove('hidden');
    } else {
      elFullBanner.classList.add('hidden');
    }

    // ── Dustbin visualisation ──────────────────────────────────────────
    updateBinVisual(fill);

    // ── Live graph (only add if timestamp changed) ──────────────────────
    if (ts && ts !== _lastTimestamp) {
      _lastTimestamp = ts;
      pushChartPoint(timeLabel(ts), fill);
    }

  } catch (err) {
    // API unreachable (server starting up or crashed)
    elBadge.className        = 'badge badge-disconnected';
    elBadgeLabel.textContent = '🔴 Arduino Disconnected';
    console.warn('[Poll] /api/latest error:', err.message);
  }
}


/* ── Prediction polling: /api/prediction ─────────────────────────────────── */
async function pollPrediction() {
  try {
    const resp = await fetch('/api/prediction');
    if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
    const data = await resp.json();

    const pred  = data.prediction  || {};
    const frate = data.filling_rate || {};

    // ── AI message ─────────────────────────────────────────────────────
    elAiMessage.textContent = pred.message || 'Waiting for data…';

    // ── ETA + hours ────────────────────────────────────────────────────
    if (pred.status === 'ok' && pred.hours_remaining !== null) {
      elAiEta.textContent   = pred.eta_time  || '--:--';
      elAiHours.textContent =
        pred.hours_remaining < 1
          ? `${Math.round(pred.hours_remaining * 60)} min`
          : `${pred.hours_remaining.toFixed(1)} hr`;
    } else {
      elAiEta.textContent   = '--:--';
      elAiHours.textContent = '--';
    }

    // ── Readings progress ──────────────────────────────────────────────
    const collected = pred.readings_used  || 0;
    const needed    = pred.min_readings   || 10;
    elAiReadings.textContent    = collected;
    elAiMinReadings.textContent = needed;

    const barPct = Math.min(100, (collected / needed) * 100);
    elAiDataBar.style.width     = barPct + '%';
    elAiDataBarLabel.textContent = `${collected} / ${needed} readings`;

    // ── Filling rate card ──────────────────────────────────────────────
    if (frate.rate_per_hour !== null && frate.rate_per_hour !== undefined) {
      elRate.textContent    = frate.rate_per_hour.toFixed(1);
      elRateUnit.textContent = '% / hr';
      elRateSub.textContent  = '';
    } else {
      elRate.textContent    = '--';
      elRateUnit.textContent = '';
      elRateSub.textContent  = frate.message || 'Collecting data…';
    }

  } catch (err) {
    console.warn('[Poll] /api/prediction error:', err.message);
    elAiMessage.textContent = 'Prediction service unavailable.';
  }
}


/* ── Bootstrap ──────────────────────────────────────────────────────────── */
(async function init() {
  console.log('[Dashboard] AI Smart Dustbin initialising…');

  // Load historical readings into chart first
  await loadHistory();

  // Immediately poll once so the UI populates right away
  await pollLatest();
  await pollPrediction();

  // Start recurring polls
  setInterval(pollLatest,     POLL_INTERVAL_MS);
  setInterval(pollPrediction, PREDICTION_INTERVAL_MS);

  console.log(
    `[Dashboard] Polling every ${POLL_INTERVAL_MS}ms (data) ` +
    `and ${PREDICTION_INTERVAL_MS}ms (AI prediction).`
  );
})();
