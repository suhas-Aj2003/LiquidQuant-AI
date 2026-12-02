import React, { useEffect, useState } from 'react';
import {
  Activity,
  BookmarkPlus,
  Newspaper,
  RefreshCw,
  Search,
  Sparkles,
  TrendingDown,
  TrendingUp,
} from 'lucide-react';
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { api } from '../../api/client';
import {
  BeginnerGuide,
  ErrorBanner,
  FeatureHeader,
  GlassCard,
  LoadingSkeleton,
  StatusBadge,
} from '../common/GlassUI';

export function MarketWorkspace({
  selectedSymbol,
  onSelectSymbol,
  beginnerMode,
  liveQuotes,
}: {
  selectedSymbol: string;
  onSelectSymbol: (sym: string) => void;
  beginnerMode: boolean;
  liveQuotes: Record<string, any>;
}) {
  const [overview, setOverview] = useState<any>(null);
  const [watchlist, setWatchlist] = useState<any[]>([]);
  const [instruments, setInstruments] = useState<any[]>([]);
  const [searchTerm, setSearchTerm] = useState('');
  const [quote, setQuote] = useState<any>(null);
  const [history, setHistory] = useState<any>(null);
  const [indicators, setIndicators] = useState<any>(null);
  const [forecast, setForecast] = useState<any>(null);
  const [news, setNews] = useState<any>(null);
  const [horizon, setHorizon] = useState<number>(5);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadMarketBase = async () => {
    try {
      const [ov, wl, inst] = await Promise.all([
        api.marketOverview(),
        api.getWatchlist(),
        api.listInstruments(),
      ]);
      setOverview(ov);
      setWatchlist(wl.items || []);
      setInstruments(inst.instruments || []);
    } catch (e: any) {
      setError(e.message);
    }
  };

  const loadSymbolDetails = async (sym: string, hDays: number) => {
    setLoading(true);
    setError(null);
    try {
      const [q, hist, ind, fc, nw] = await Promise.all([
        api.quote(sym),
        api.history(sym, '6mo'),
        api.indicators(sym),
        api.forecast(sym, hDays),
        api.news(sym),
      ]);
      setQuote(q);
      setHistory(hist);
      setIndicators(ind);
      setForecast(fc);
      setNews(nw);
    } catch (e: any) {
      setError(e.message);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadMarketBase();
  }, []);

  useEffect(() => {
    loadSymbolDetails(selectedSymbol, horizon);
  }, [selectedSymbol, horizon]);

  const handleSearchFilter = async (val: string) => {
    setSearchTerm(val);
    try {
      const res = await api.listInstruments(val);
      setInstruments(res.instruments || []);
    } catch {
      // ignore transient search error
    }
  };

  const handleAddWatchlist = async () => {
    try {
      await api.addWatchlist(selectedSymbol);
      const wl = await api.getWatchlist();
      setWatchlist(wl.items || []);
    } catch (e: any) {
      setError(e.message);
    }
  };

  const mergedQuote = liveQuotes[selectedSymbol] || quote;

  return (
    <div className="space-y-6">
      {error && <ErrorBanner message={error} />}

      {/* Market Overview + Benchmarks + Search + Watchlist */}
      <div className="grid gap-5 lg:grid-cols-12">
        <GlassCard className="lg:col-span-8">
          <FeatureHeader
            featureNum={1}
            title="Market Overview & Validated NSE/BSE Data Pipeline"
            subtitle="Real OHLCV ingestion with duplicate removal, anomaly detection & honest delayed/historical timestamps"
            statusText={overview?.market_status?.is_open ? 'Delayed Feed (~15m)' : 'Historical Close (Market Closed)'}
          />
          {!overview ? (
            <LoadingSkeleton rows={3} />
          ) : (
            <div className="space-y-4">
              <div className="rounded-2xl border border-white/10 bg-white/5 px-3.5 py-2.5 text-xs text-slate-200">
                <span className="font-semibold text-sky-300">Market Status:</span> {overview.market_status.message}
              </div>

              <div className="grid gap-3 sm:grid-cols-2">
                {(overview.benchmarks || []).map((b: any) => (
                  <div key={b.symbol} className="liquid-glass-soft rounded-2xl p-3.5">
                    <div className="flex items-center justify-between">
                      <span className="text-xs font-medium text-slate-300">{b.display_symbol || b.symbol}</span>
                      <StatusBadge label={b.data_mode || 'historical'} tone="sky" />
                    </div>
                    <div className="mt-1.5 flex items-baseline justify-between">
                      <span className="font-mono text-xl font-semibold tabular-nums text-white">
                        {b.price ? b.price.toLocaleString('en-IN') : 'N/A'}
                      </span>
                      {b.change_pct !== undefined && (
                        <span className={`font-mono text-xs font-medium ${b.change_pct >= 0 ? 'text-emerald-300' : 'text-rose-300'}`}>
                          {b.change_pct >= 0 ? '+' : ''}{b.change_pct}%
                        </span>
                      )}
                    </div>
                  </div>
                ))}
              </div>

              <div className="grid gap-2.5 sm:grid-cols-3">
                {(overview.top_stocks || []).map((s: any) => {
                  const active = s.symbol === selectedSymbol;
                  const live = liveQuotes[s.symbol] || s;
                  return (
                    <button
                      key={s.symbol}
                      type="button"
                      onClick={() => onSelectSymbol(s.symbol)}
                      className={`rounded-2xl border p-3 text-left transition ${
                        active
                          ? 'border-sky-400/50 bg-sky-500/15'
                          : 'border-white/10 bg-white/5 hover:bg-white/10'
                      }`}
                    >
                      <div className="flex items-center justify-between">
                        <span className="text-xs font-semibold text-white">{live.display_symbol || s.symbol}</span>
                        <span className={`text-[11px] font-mono ${(live.change_pct || 0) >= 0 ? 'text-emerald-300' : 'text-rose-300'}`}>
                          {(live.change_pct || 0) >= 0 ? '+' : ''}{live.change_pct ?? 0}%
                        </span>
                      </div>
                      <div className="mt-1 font-mono text-sm tabular-nums text-slate-100">
                        ₹{live.price ? live.price.toLocaleString('en-IN') : '—'}
                      </div>
                    </button>
                  );
                })}
              </div>
            </div>
          )}
          <BeginnerGuide
            beginnerMode={beginnerMode}
            what="Live/delayed price summary of major Indian stock indexes (NIFTY 50, SENSEX) and blue-chip NSE/BSE companies."
            why="Checking validated data first avoids making decisions on stale, duplicated, or corrupted prices."
            impact="Shows clearly whether markets are open or closed so you never mistake yesterday's close for live trading."
            helps="Click any stock card to inspect its AI forecast, news mood, and technical trends."
            limits="Free provider feeds are ~15 minutes delayed during open hours and never substitute for paid tick-level exchange terminals."
          />
        </GlassCard>

        {/* Stock Search & Watchlist */}
        <GlassCard className="lg:col-span-4" delay={0.05}>
          <div className="mb-3 flex items-center justify-between">
            <h3 className="text-base font-semibold text-white">Stock Search &amp; Watchlist</h3>
            <button
              type="button"
              onClick={handleAddWatchlist}
              className="liquid-pill inline-flex items-center gap-1 rounded-full px-2.5 py-1 text-xs text-sky-200 hover:text-white"
            >
              <BookmarkPlus className="h-3.5 w-3.5" /> Save {selectedSymbol.replace('.NS', '')}
            </button>
          </div>

          <div className="relative mb-3">
            <Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
            <input
              type="text"
              value={searchTerm}
              onChange={(e) => handleSearchFilter(e.target.value)}
              placeholder="Search NSE / BSE stock or sector..."
              className="w-full rounded-2xl border border-white/15 bg-white/5 py-2 pl-9 pr-3 text-xs text-white placeholder-slate-400 focus:border-sky-400/50 focus:outline-none"
            />
          </div>

          <div className="max-h-40 space-y-1.5 overflow-y-auto pr-1">
            {instruments.slice(0, 12).map((inst) => (
              <button
                key={inst.symbol}
                type="button"
                onClick={() => onSelectSymbol(inst.symbol)}
                className={`flex w-full items-center justify-between rounded-xl px-2.5 py-1.5 text-left text-xs transition ${
                  inst.symbol === selectedSymbol ? 'bg-sky-500/20 text-white' : 'hover:bg-white/10 text-slate-300'
                }`}
              >
                <div>
                  <span className="font-medium text-white">{inst.display_symbol}</span>
                  <span className="ml-1.5 text-[10px] text-slate-400">{inst.exchange}</span>
                </div>
                <span className="truncate pl-2 text-[10px] text-slate-400">{inst.sector}</span>
              </button>
            ))}
          </div>

          <div className="mt-4 border-t border-white/10 pt-3">
            <div className="mb-2 text-xs font-medium text-slate-300">Your Watchlist</div>
            <div className="space-y-1.5">
              {watchlist.map((w: any) => (
                <button
                  key={w.symbol}
                  type="button"
                  onClick={() => onSelectSymbol(w.symbol)}
                  className="flex w-full items-center justify-between rounded-xl bg-white/5 px-2.5 py-1.5 text-xs hover:bg-white/10"
                >
                  <span className="font-medium text-white">{w.display_symbol || w.symbol}</span>
                  <span className="font-mono text-slate-200">₹{w.price ?? '—'}</span>
                </button>
              ))}
            </div>
          </div>
        </GlassCard>
      </div>

      {/* Selected Stock Info + Feature 2 Forecasting */}
      <div className="grid gap-5 lg:grid-cols-12">
        <GlassCard className="lg:col-span-7" delay={0.08}>
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <div className="flex items-center gap-2">
                <h3 className="text-xl font-bold text-white">
                  {mergedQuote?.company_name || selectedSymbol}
                </h3>
                <StatusBadge label={mergedQuote?.exchange || 'NSE'} tone="sky" />
                <StatusBadge label={mergedQuote?.freshness_label || 'Historical'} tone="amber" />
              </div>
              <p className="mt-0.5 text-xs text-slate-300">
                {mergedQuote?.sector} • Last verified bar: {mergedQuote?.data_timestamp?.slice(0, 10) || '—'}
              </p>
            </div>
            <div className="text-right">
              <div className="font-mono text-2xl font-bold tabular-nums text-white">
                ₹{mergedQuote?.price ? mergedQuote.price.toLocaleString('en-IN') : '—'}
              </div>
              <div className={`inline-flex items-center gap-1 text-xs font-medium ${(mergedQuote?.change_pct || 0) >= 0 ? 'text-emerald-300' : 'text-rose-300'}`}>
                {(mergedQuote?.change_pct || 0) >= 0 ? <TrendingUp className="h-3.5 w-3.5" /> : <TrendingDown className="h-3.5 w-3.5" />}
                {mergedQuote?.change_pct >= 0 ? '+' : ''}{mergedQuote?.change_pct ?? 0}% vs prev close
              </div>
            </div>
          </div>

          <div className="mt-4 h-64 w-full">
            {loading || !history ? (
              <LoadingSkeleton rows={4} />
            ) : (
              <ResponsiveContainer width="100%" height="100%">
                <AreaChart data={history.bars.slice(-90)}>
                  <defs>
                    <linearGradient id="priceGrad" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="5%" stopColor="#38bdf8" stopOpacity={0.4} />
                      <stop offset="95%" stopColor="#38bdf8" stopOpacity={0.0} />
                    </linearGradient>
                  </defs>
                  <CartesianGrid strokeDasharray="3 3" stroke="rgba(255,255,255,0.07)" />
                  <XAxis dataKey="date" tick={{ fill: '#94a3b8', fontSize: 10 }} tickFormatter={(v) => v.slice(5)} />
                  <YAxis domain={['auto', 'auto']} tick={{ fill: '#94a3b8', fontSize: 10 }} />
                  <Tooltip
                    contentStyle={{
                      backgroundColor: 'rgba(9, 16, 34, 0.92)',
                      border: '1px solid rgba(255,255,255,0.16)',
                      borderRadius: '14px',
                      fontSize: '12px',
                    }}
                  />
                  <Area type="monotone" dataKey="close" stroke="#38bdf8" strokeWidth={2} fill="url(#priceGrad)" />
                </AreaChart>
              </ResponsiveContainer>
            )}
          </div>
          {history?.anomalies?.length > 0 && (
            <div className="mt-2 rounded-xl bg-amber-500/10 px-3 py-1.5 text-[11px] text-amber-200">
              Data cleaning notes: {history.anomalies.join(' | ')}
            </div>
          )}
        </GlassCard>

        {/* Feature 2: 4-Model AI Forecasting */}
        <GlassCard className="lg:col-span-5" delay={0.1}>
          <FeatureHeader
            featureNum={2}
            title="AI Price Direction Forecasting"
            subtitle="4 trained models: Random Forest, XGBoost, LSTM & Linear Regression"
          />
          <div className="mb-3 flex items-center gap-2">
            <span className="text-xs text-slate-300">Horizon:</span>
            {[1, 5, 10, 20].map((d) => (
              <button
                key={d}
                type="button"
                onClick={() => setHorizon(d)}
                className={`rounded-full px-3 py-1 text-xs font-medium transition ${
                  horizon === d ? 'bg-sky-500 text-slate-950' : 'bg-white/10 text-slate-200 hover:bg-white/20'
                }`}
              >
                {d}D
              </button>
            ))}
          </div>

          {loading || !forecast ? (
            <LoadingSkeleton rows={4} />
          ) : (
            <div className="space-y-3">
              <div className="liquid-glass-soft rounded-2xl p-3.5">
                <div className="flex items-center justify-between">
                  <span className="text-xs text-slate-300">Ensemble Estimate ({forecast.horizon_days}D)</span>
                  <StatusBadge label={`Confidence ${forecast.confidence_score}%`} tone="indigo" />
                </div>
                <div className="mt-1 flex items-baseline justify-between">
                  <span className="font-mono text-2xl font-bold text-white">
                    ₹{forecast.ensemble_predicted_price.toLocaleString('en-IN')}
                  </span>
                  <span className={`font-mono text-sm font-semibold ${forecast.ensemble_return_pct >= 0 ? 'text-emerald-300' : 'text-rose-300'}`}>
                    {forecast.ensemble_return_pct >= 0 ? '+' : ''}{forecast.ensemble_return_pct}%
                  </span>
                </div>
                <div className="mt-1 text-[11px] text-slate-300">
                  90% Statistical Range: ₹{forecast.prediction_band.lower_bound.toLocaleString('en-IN')} – ₹{forecast.prediction_band.upper_bound.toLocaleString('en-IN')}
                </div>
              </div>

              <div className="space-y-1.5">
                {(forecast.models || []).map((m: any) => (
                  <div key={m.model_name} className="flex items-center justify-between rounded-xl bg-white/5 px-3 py-2 text-xs">
                    <div>
                      <div className="font-medium text-white">{m.model_name}</div>
                      <div className="text-[10px] text-slate-400">OOS Dir Acc: {m.directional_accuracy_pct}% • RMSE: {m.rmse}</div>
                    </div>
                    <div className="text-right font-mono">
                      <div className="text-slate-100">₹{m.predicted_price.toLocaleString('en-IN')}</div>
                      <div className={`text-[11px] ${m.predicted_return_pct >= 0 ? 'text-emerald-300' : 'text-rose-300'}`}>
                        {m.predicted_return_pct >= 0 ? '+' : ''}{m.predicted_return_pct}%
                      </div>
                    </div>
                  </div>
                ))}
              </div>
              <p className="text-xs leading-relaxed text-slate-300">{forecast.explanation}</p>
            </div>
          )}
          <BeginnerGuide
            beginnerMode={beginnerMode}
            what="Four independent machine learning models study recent trends, momentum, and volatility to estimate a likely price range."
            why="Combining multiple models reduces blind spots compared to relying on a single guess."
            impact="Shows both the estimated price and a 90% uncertainty range so you see how wide the possibilities are."
            helps="Use this as a sanity check alongside risk controls—never as a guaranteed price target."
            limits="Stock prices react to unexpected news and macro events that past patterns cannot foresee."
          />
        </GlassCard>
      </div>

      {/* Feature 4 Technical Indicators + Feature 3 News Sentiment */}
      <div className="grid gap-5 lg:grid-cols-12">
        <GlassCard className="lg:col-span-7" delay={0.12}>
          <FeatureHeader
            featureNum={4}
            title="Technical Indicators & Momentum Engine"
            subtitle="SMA-20/50, EMA-12/26, Wilder RSI-14, MACD, Bollinger Bands, ATR, OBV & VWAP"
          />
          {loading || !indicators ? (
            <LoadingSkeleton rows={4} />
          ) : (
            <div className="space-y-4">
              <div className="rounded-2xl border border-white/10 bg-white/5 p-3 text-xs text-slate-200">
                <Sparkles className="mr-1.5 inline h-3.5 w-3.5 text-sky-300" />
                {indicators.summary.beginner_summary}
              </div>
              <div className="grid grid-cols-2 gap-2.5 sm:grid-cols-4">
                {[
                  ['RSI (14)', indicators.indicators.rsi_14?.toFixed(1), indicators.summary.rsi_signal.split(' ')[0]],
                  ['SMA 20 / 50', `${indicators.indicators.sma_20?.toFixed(0) ?? '—'} / ${indicators.indicators.sma_50?.toFixed(0) ?? '—'}`, indicators.summary.trend_signal],
                  ['Support / Resist', `₹${indicators.indicators.support_level?.toFixed(0)} / ₹${indicators.indicators.resistance_level?.toFixed(0)}`, '20D Range'],
                  ['ATR-14 / VWAP', `₹${indicators.indicators.atr_14?.toFixed(1)} / ₹${indicators.indicators.vwap_20?.toFixed(0)}`, 'Swing & Avg'],
                ].map(([label, val, note]) => (
                  <div key={String(label)} className="liquid-glass-soft rounded-2xl p-3">
                    <div className="text-[11px] text-slate-400">{label}</div>
                    <div className="mt-1 font-mono text-sm font-semibold text-white">{val}</div>
                    <div className="text-[10px] text-sky-300">{note}</div>
                  </div>
                ))}
              </div>
              <div className="h-52 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={indicators.series}>
                    <CartesianGrid strokeDasharray="3 3" stroke="rgba(255,255,255,0.06)" />
                    <XAxis dataKey="date" tick={{ fill: '#94a3b8', fontSize: 10 }} tickFormatter={(v) => v.slice(5)} />
                    <YAxis domain={['auto', 'auto']} tick={{ fill: '#94a3b8', fontSize: 10 }} />
                    <Tooltip contentStyle={{ backgroundColor: '#091022', borderRadius: '12px', border: '1px solid rgba(255,255,255,0.15)', fontSize: '11px' }} />
                    <Line type="monotone" dataKey="close" stroke="#f8fafc" dot={false} strokeWidth={2} name="Close" />
                    <Line type="monotone" dataKey="sma_20" stroke="#38bdf8" dot={false} strokeWidth={1.5} name="SMA 20" />
                    <Line type="monotone" dataKey="bb_upper" stroke="#818cf8" dot={false} strokeDasharray="4 4" name="Upper Band" />
                    <Line type="monotone" dataKey="bb_lower" stroke="#818cf8" dot={false} strokeDasharray="4 4" name="Lower Band" />
                  </LineChart>
                </ResponsiveContainer>
              </div>
            </div>
          )}
          <BeginnerGuide
            beginnerMode={beginnerMode}
            what="Mathematical averages and momentum gauges computed directly from historical closing prices and volume."
            why="Helps spot whether a stock is calmly trending, stretched too high (overbought), or swinging wildly."
            impact="Support and resistance levels highlight recent price floors and ceilings."
            helps="Prevents buying right after an overheated spike."
            limits="Technical indicators look backward at past prices; they lag sudden news shocks."
          />
        </GlassCard>

        <GlassCard className="lg:col-span-5" delay={0.14}>
          <FeatureHeader
            featureNum={3}
            title="Financial News Sentiment Analysis"
            subtitle="Permitted news feeds, duplicate filtering, recency weighting & tone scoring"
          />
          {loading || !news ? (
            <LoadingSkeleton rows={4} />
          ) : (
            <div className="space-y-3">
              <div className="flex items-center justify-between rounded-2xl bg-white/5 px-3.5 py-2.5 text-xs">
                <div>
                  <span className="text-slate-300">Overall Tone:</span>{' '}
                  <span className="font-semibold uppercase text-white">{news.overall_sentiment}</span>
                </div>
                <StatusBadge
                  label={`Score ${news.weighted_score >= 0 ? '+' : ''}${news.weighted_score}`}
                  tone={news.overall_sentiment === 'positive' ? 'emerald' : news.overall_sentiment === 'negative' ? 'rose' : 'slate'}
                />
              </div>
              <p className="text-xs text-slate-300">{news.explanation}</p>
              <div className="max-h-64 space-y-2 overflow-y-auto pr-1">
                {news.articles.length === 0 ? (
                  <div className="rounded-2xl bg-white/5 p-4 text-center text-xs text-slate-400">
                    No recent permitted headlines returned for {selectedSymbol}.
                  </div>
                ) : (
                  news.articles.map((a: any) => (
                    <div key={a.id} className="liquid-glass-soft rounded-2xl p-3">
                      <div className="flex items-start justify-between gap-2">
                        <a
                          href={a.url || '#'}
                          target="_blank"
                          rel="noreferrer"
                          className="text-xs font-medium text-white hover:text-sky-300"
                        >
                          {a.title}
                        </a>
                        <StatusBadge
                          label={a.sentiment_label}
                          tone={a.sentiment_label === 'positive' ? 'emerald' : a.sentiment_label === 'negative' ? 'rose' : 'slate'}
                        />
                      </div>
                      <div className="mt-1 text-[10px] text-slate-400">
                        {a.source} • {a.published_at.slice(0, 10)} • Relevance {(a.relevance_score * 100).toFixed(0)}%
                      </div>
                      <div className="mt-1 text-[11px] text-slate-300">{a.explanation}</div>
                    </div>
                  ))
                )}
              </div>
            </div>
          )}
          <BeginnerGuide
            beginnerMode={beginnerMode}
            what="Reads recent financial headlines mentioning this company and scores whether news tone is optimistic, cautious, or neutral."
            why="Investor perception often reacts quickly to earnings, regulations, or major contracts."
            impact="Duplicate headlines are removed so one story is not counted twice."
            helps="Gives quick context behind why a stock may be moving today."
            limits="Headline tone is not fundamental valuation; positive news can already be priced in."
          />
        </GlassCard>
      </div>
    </div>
  );
}
