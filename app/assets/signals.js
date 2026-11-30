/*
 * Browser port of neural_capm.signals.technical and
 * neural_capm.finance.kalman_beta. The rules mirror the Python
 * implementation exactly so the dashboard can re-run them interactively
 * (different SMA pairs, thresholds, as-of dates, Kalman Q).
 * Every value at index t uses only data at indices <= t.
 */
(function (global) {
  "use strict";

  function sma(values, w) {
    const out = new Array(values.length).fill(null);
    let sum = 0;
    for (let i = 0; i < values.length; i++) {
      sum += values[i];
      if (i >= w) sum -= values[i - w];
      if (i >= w - 1) out[i] = sum / w;
    }
    return out;
  }

  function crossovers(fast, slow) {
    const out = new Array(fast.length).fill(0);
    for (let i = 1; i < fast.length; i++) {
      if (fast[i] == null || slow[i] == null || fast[i - 1] == null || slow[i - 1] == null) continue;
      const d = fast[i] - slow[i];
      const p = fast[i - 1] - slow[i - 1];
      if (p <= 0 && d > 0) out[i] = 1;
      else if (p >= 0 && d < 0) out[i] = -1;
    }
    return out;
  }

  // volume[t] relative to the mean of the previous w bars (current bar excluded)
  function volumeRatio(volume, w) {
    const out = new Array(volume.length).fill(null);
    let sum = 0;
    for (let i = 0; i < volume.length; i++) {
      if (i >= 1) sum += volume[i - 1];
      if (i >= w + 1) sum -= volume[i - 1 - w];
      if (i >= w) {
        const base = sum / w;
        out[i] = base > 0 ? volume[i] / base : null;
      }
    }
    return out;
  }

  const DEFAULTS = { shortFast: 5, shortSlow: 20, longFast: 50, longSlow: 200, volWindow: 20, volThreshold: 1.5, lookback: 5 };

  // Precompute every series once; snapshots at any index are then O(lookback-scan).
  function prepare(close, volume, p) {
    p = Object.assign({}, DEFAULTS, p || {});
    const sF = sma(close, p.shortFast), sS = sma(close, p.shortSlow);
    const lF = sma(close, p.longFast), lS = sma(close, p.longSlow);
    return {
      p, close, volume, sF, sS, lF, lS,
      sX: crossovers(sF, sS), lX: crossovers(lF, lS),
      vr: volumeRatio(volume, p.volWindow),
    };
  }

  function lastCross(x, t) {
    for (let i = t; i >= 0; i--) if (x[i] !== 0) return i;
    return -1;
  }

  function trendAt(f, s, t) {
    if (f[t] == null || s[t] == null) return null;
    return f[t] > s[t] ? "up" : "down";
  }

  function snapshotAt(pre, t) {
    const { p, sF, sS, lF, lS, sX, lX, vr } = pre;
    const sc = lastCross(sX, t), lc = lastCross(lX, t);
    const short = {
      trend: trendAt(sF, sS, t),
      cross: sc < 0 ? null : { dir: sX[sc] > 0 ? "bullish" : "bearish", index: sc, barsAgo: t - sc, vr: vr[sc] },
    };
    const long = {
      trend: trendAt(lF, lS, t),
      cross: lc < 0 ? null : { dir: lX[lc] > 0 ? "bullish" : "bearish", index: lc, barsAgo: t - lc, vr: vr[lc] },
    };
    const fresh = short.cross && short.cross.barsAgo < p.lookback;
    const confirmed = !!(fresh && short.cross.vr != null && short.cross.vr >= p.volThreshold);
    let signal;
    if (confirmed && short.cross.dir === "bullish" && long.trend === "up") signal = "BUY";
    else if (confirmed && short.cross.dir === "bearish" && long.trend === "down") signal = "SELL";
    else if (short.trend != null && short.trend === long.trend) signal = "WATCH";
    else signal = "NEUTRAL";
    return { t, short, long, volumeRatio: vr[t], confirmed, signal };
  }

  // Bars on which a BUY/SELL signal first fires (the confirmed crossover bar itself),
  // with forward returns for an honest look at what followed.
  function signalEvents(pre, horizons) {
    horizons = horizons || [5, 20];
    const { p, close, sX, lF, lS, vr } = pre;
    const out = [];
    for (let i = 0; i < close.length; i++) {
      if (sX[i] === 0 || vr[i] == null || vr[i] < p.volThreshold) continue;
      const lt = trendAt(lF, lS, i);
      let type = null;
      if (sX[i] > 0 && lt === "up") type = "BUY";
      else if (sX[i] < 0 && lt === "down") type = "SELL";
      if (!type) continue;
      const fwd = {};
      horizons.forEach(h => { fwd[h] = i + h < close.length ? close[i + h] / close[i] - 1 : null; });
      out.push({ index: i, type, vr: vr[i], close: close[i], fwd });
    }
    return out;
  }

  // Scalar Kalman filter, identical to neural_capm.finance.kalman_beta.compute_kalman_beta
  function kalmanBeta(s, m, Q, R, betaInit, Pinit) {
    Q = Q == null ? 1e-5 : Q;
    betaInit = betaInit == null ? 1.0 : betaInit;
    Pinit = Pinit == null ? 1.0 : Pinit;
    const n = s.length;
    if (R == null) {
      let ms = 0, mm = 0;
      for (let i = 0; i < n; i++) { ms += s[i]; mm += m[i]; }
      ms /= n; mm /= n;
      let cov = 0, varm = 0;
      for (let i = 0; i < n; i++) { cov += (s[i] - ms) * (m[i] - mm); varm += (m[i] - mm) ** 2; }
      const b = cov / varm;
      const res = s.map((v, i) => v - b * m[i]);
      const rm = res.reduce((a, v) => a + v, 0) / n;
      R = res.reduce((a, v) => a + (v - rm) ** 2, 0) / (n - 1);
    }
    let beta = betaInit, P = Pinit;
    const out = new Array(n);
    for (let i = 0; i < n; i++) {
      const x = m[i], y = s[i];
      const Pp = P + Q;
      const S = x * x * Pp + R;
      const K = (Pp * x) / S;
      beta = beta + K * (y - x * beta);
      P = (1 - K * x) * Pp;
      out[i] = beta;
    }
    return out;
  }

  // RMSE of beta_t * m_t against s_t, over indices where beta is defined
  function returnRmse(beta, s, m) {
    let se = 0, n = 0;
    for (let i = 0; i < s.length; i++) {
      const b = typeof beta === "number" ? beta : beta[i];
      if (b == null) continue;
      se += (s[i] - b * m[i]) ** 2; n++;
    }
    return n ? Math.sqrt(se / n) : null;
  }

  global.Signals = { DEFAULTS, sma, crossovers, volumeRatio, prepare, snapshotAt, signalEvents, kalmanBeta, returnRmse };
})(window);
