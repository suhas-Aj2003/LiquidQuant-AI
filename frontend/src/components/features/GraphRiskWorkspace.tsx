import React, { useEffect, useState } from 'react';
import { Activity, GitBranch, ShieldAlert, Zap } from 'lucide-react';
import { api } from '../../api/client';
import {
  BeginnerGuide,
  ErrorBanner,
  FeatureHeader,
  GlassCard,
  LoadingSkeleton,
  StatusBadge,
} from '../common/GlassUI';

export function GraphRiskWorkspace({
  beginnerMode,
  selectedSymbol,
}: {
  beginnerMode: boolean;
  selectedSymbol: string;
}) {
  const [network, setNetwork] = useState<any>(null);
  const [regime, setRegime] = useState<any>(null);
  const [controls, setControls] = useState<any>(null);
  const [shockSource, setShockSource] = useState(selectedSymbol);
  const [shockPct, setShockPct] = useState(-10);
  const [shockSim, setShockSim] = useState<any>(null);
  const [stressType, setStressType] = useState('single_stock_drop');
  const [stressResult, setStressResult] = useState<any>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!selectedSymbol.startsWith('^')) setShockSource(selectedSymbol);
  }, [selectedSymbol]);

  const loadAll = async () => {
    setError(null);
    try {
      const [net, reg, ctrl, sh, st] = await Promise.all([
        api.dependencyNetwork(90),
        api.marketRegime(),
        api.regimeControls(),
        api.shockPropagation({ source_symbol: 'HDFCBANK.NS', shock_pct: -10 }),
        api.stressTest({ scenario_type: 'market_wide_stress', portfolio_value: 1000000, shock_magnitude_pct: -12 }),
      ]);
      setNetwork(net);
      setRegime(reg);
      setControls(ctrl);
      setShockSim(sh);
      setStressResult(st);
    } catch (e: any) {
      setError(e.message);
    }
  };

  useEffect(() => {
    loadAll();
  }, []);

  const runShock = async () => {
    try {
      const res = await api.shockPropagation({ source_symbol: shockSource, shock_pct: shockPct });
      setShockSim(res);
    } catch (e: any) {
      setError(e.message);
    }
  };

  const runStress = async () => {
    try {
      const res = await api.stressTest({
        scenario_type: stressType,
        portfolio_value: 1000000,
        target_symbol: shockSource,
        target_sector: 'Banking',
        shock_magnitude_pct: shockPct,
      });
      setStressResult(res);
    } catch (e: any) {
      setError(e.message);
    }
  };

  // Compute circular node coordinates for interactive SVG graph
  const nodes = network?.nodes || [];
  const nodePositions: Record<string, { x: number; y: number }> = {};
  nodes.forEach((n: any, idx: number) => {
    const angle = (2 * Math.PI * idx) / Math.max(nodes.length, 1) - Math.PI / 2;
    nodePositions[n.id] = {
      x: 180 + 125 * Math.cos(angle),
      y: 145 + 105 * Math.sin(angle),
    };
  });

  return (
    <div className="space-y-6">
      {error && <ErrorBanner message={error} />}

      {/* Feature 9: Dependency Network + Features 10 & 11: Regime & Controls */}
      <div className="grid gap-5 lg:grid-cols-12">
        <GlassCard className="lg:col-span-7">
          <FeatureHeader
            featureNum={9}
            title="Inter-Asset Dependency Network"
            subtitle="Rolling correlation & lag-1 directional stock influence graph (correlation ≠ causation)"
          />
          {!network ? (
            <LoadingSkeleton rows={4} />
          ) : (
            <div className="grid gap-4 sm:grid-cols-12">
              <div className="liquid-glass-soft flex items-center justify-center rounded-2xl p-2 sm:col-span-6">
                <svg viewBox="0 0 360 290" className="h-64 w-full">
                  {(network.edges || []).slice(0, 22).map((e: any, idx: number) => {
                    const p1 = nodePositions[e.source];
                    const p2 = nodePositions[e.target];
                    if (!p1 || !p2) return null;
                    return (
                      <line
                        key={idx}
                        x1={p1.x}
                        y1={p1.y}
                        x2={p2.x}
                        y2={p2.y}
                        stroke={e.sign === 'positive' ? 'rgba(56, 189, 248, 0.45)' : 'rgba(251, 113, 133, 0.45)'}
                        strokeWidth={Math.max(1, e.weight * 4)}
                      />
                    );
                  })}
                  {nodes.map((n: any) => {
                    const p = nodePositions[n.id];
                    return (
                      <g key={n.id}>
                        <circle cx={p.x} cy={p.y} r={14} fill="rgba(15, 23, 42, 0.9)" stroke="#38bdf8" strokeWidth={1.8} />
                        <text x={p.x} y={p.y + 3} textAnchor="middle" fontSize="8" fill="#f8fafc" fontWeight="600">
                          {n.label.slice(0, 5)}
                        </text>
                      </g>
                    );
                  })}
                </svg>
              </div>
              <div className="max-h-64 space-y-1.5 overflow-y-auto pr-1 sm:col-span-6 text-xs">
                {(network.edges || []).slice(0, 10).map((e: any, i: number) => (
                  <div key={i} className="rounded-xl bg-white/5 px-3 py-2">
                    <div className="flex items-center justify-between font-medium text-white">
                      <span>{e.source.replace('.NS', '')} → {e.target.replace('.NS', '')}</span>
                      <span className="font-mono text-sky-300">w={e.weight}</span>
                    </div>
                    <div className="mt-0.5 text-[10px] text-slate-300">{e.reason}</div>
                  </div>
                ))}
              </div>
              <div className="sm:col-span-12 text-xs text-slate-300">{network.explanation}</div>
            </div>
          )}
          <BeginnerGuide
            beginnerMode={beginnerMode}
            what="A visual map showing which Indian stocks tend to move up or down together."
            why="If all your stocks move together, diversification won't protect you during a selloff."
            impact="Helps spot hidden links (like banks moving together during interest rate news)."
            helps="Pick stocks from different clusters to balance risk."
            limits="Moving together in the past does not mean one stock directly causes the other to move."
          />
        </GlassCard>

        <div className="space-y-5 lg:col-span-5">
          <GlassCard delay={0.05}>
            <FeatureHeader
              featureNum={10}
              title="Market-Regime Detection"
              subtitle="GaussianMixture + trend/volatility classification on NIFTY 50"
            />
            {!regime ? (
              <LoadingSkeleton rows={3} />
            ) : (
              <div className="space-y-2.5 text-xs">
                <div className="flex items-center justify-between">
                  <span className="text-lg font-bold text-white">{regime.regime_label}</span>
                  <StatusBadge
                    label={`${regime.beginner_label} (${regime.confidence_pct}%)`}
                    tone={regime.regime_label === 'Bullish' || regime.regime_label === 'Low Volatility' ? 'emerald' : regime.regime_label === 'Stress' ? 'rose' : 'amber'}
                  />
                </div>
                <div className="grid grid-cols-3 gap-2">
                  <div className="liquid-glass-soft rounded-xl p-2">
                    <div className="text-[10px] text-slate-400">20D Return</div>
                    <div className="font-mono font-semibold text-white">{regime.indicators.return_20d_pct}%</div>
                  </div>
                  <div className="liquid-glass-soft rounded-xl p-2">
                    <div className="text-[10px] text-slate-400">20D Volatility</div>
                    <div className="font-mono font-semibold text-white">{regime.indicators.annualized_vol_20d_pct}%</div>
                  </div>
                  <div className="liquid-glass-soft rounded-xl p-2">
                    <div className="text-[10px] text-slate-400">60D Drawdown</div>
                    <div className="font-mono font-semibold text-white">{regime.indicators.drawdown_60d_pct}%</div>
                  </div>
                </div>
                <p className="text-slate-300">{regime.explanation}</p>
              </div>
            )}
          </GlassCard>

          <GlassCard delay={0.08}>
            <FeatureHeader
              featureNum={11}
              title="Regime-Conditioned Risk Controls"
              subtitle="Dynamic exposure limits & unsuitable strategy warnings (no auto-trades)"
            />
            {!controls ? (
              <LoadingSkeleton rows={3} />
            ) : (
              <div className="space-y-2.5 text-xs">
                <div className="grid grid-cols-2 gap-2">
                  <div className="liquid-glass-soft rounded-xl p-2.5">
                    <div className="text-[10px] text-slate-400">Max Single Stock Cap</div>
                    <div className="font-mono font-semibold text-sky-300">{controls.risk_limits.max_single_position_pct}%</div>
                  </div>
                  <div className="liquid-glass-soft rounded-xl p-2.5">
                    <div className="text-[10px] text-slate-400">Max Equity Exposure</div>
                    <div className="font-mono font-semibold text-sky-300">{controls.risk_limits.max_equity_exposure_pct}%</div>
                  </div>
                </div>
                <div className="rounded-xl bg-rose-500/10 px-3 py-2 text-[11px] text-rose-200">
                  <span className="font-semibold">Unsuitable now:</span> {controls.unsuitable_strategies.join(' • ')}
                </div>
                <p className="text-slate-300">{controls.explanation}</p>
              </div>
            )}
          </GlassCard>
        </div>
      </div>

      {/* Feature 12: Shock Propagation & Feature 13: Counterfactual Stress Scenarios */}
      <div className="grid gap-5 lg:grid-cols-12">
        <GlassCard className="lg:col-span-6" delay={0.1}>
          <FeatureHeader
            featureNum={12}
            title="Graph-Based Shock Propagation Simulation"
            subtitle="Damped multi-hop contagion path estimator across connected NSE stocks"
            statusText="Scenario Model"
          />
          <div className="mb-3 flex flex-wrap gap-2 text-xs">
            <select
              value={shockSource}
              onChange={(e) => setShockSource(e.target.value)}
              className="rounded-xl border border-white/15 bg-[#0b1328] px-3 py-1.5 text-white"
            >
              {nodes.map((n: any) => (
                <option key={n.id} value={n.id}>{n.label}</option>
              ))}
            </select>
            <input
              type="number"
              min={-50}
              max={50}
              value={shockPct}
              onChange={(e) => setShockPct(Number(e.target.value))}
              className="w-24 rounded-xl border border-white/15 bg-white/5 px-2.5 py-1.5 font-mono text-white"
            />
            <button
              type="button"
              onClick={runShock}
              className="rounded-xl bg-sky-400 px-3.5 py-1.5 font-semibold text-slate-950 hover:bg-sky-300"
            >
              Simulate Shock
            </button>
          </div>
          {shockSim && (
            <div className="space-y-2.5 text-xs">
              <div className="liquid-glass-soft rounded-xl p-3">
                Estimated Portfolio Spillover: <span className="font-mono font-bold text-rose-300">{shockSim.portfolio_impact_pct}%</span>
              </div>
              <div className="max-h-40 space-y-1 overflow-y-auto">
                {shockSim.propagation_paths.slice(0, 6).map((p: any, idx: number) => (
                  <div key={idx} className="flex justify-between rounded-lg bg-white/5 px-2.5 py-1.5">
                    <span className="text-slate-200">{p.path} (hop {p.hop})</span>
                    <span className="font-mono text-rose-300">{p.estimated_impact_pct}%</span>
                  </div>
                ))}
              </div>
              <p className="text-[11px] text-slate-300">{shockSim.assumptions}</p>
            </div>
          )}
        </GlassCard>

        <GlassCard className="lg:col-span-6" delay={0.12}>
          <FeatureHeader
            featureNum={13}
            title="Counterfactual Portfolio Stress Scenarios"
            subtitle="Test 'what-if' crashes across stocks, sectors, volatility spikes & market-wide shocks"
          />
          <div className="mb-3 flex flex-wrap gap-2 text-xs">
            <select
              value={stressType}
              onChange={(e) => setStressType(e.target.value)}
              className="rounded-xl border border-white/15 bg-[#0b1328] px-3 py-1.5 text-white"
            >
              <option value="single_stock_drop">Major Stock Drops 10%</option>
              <option value="sector_decline">Banking Sector Declines</option>
              <option value="volatility_spike">Market Volatility Spikes</option>
              <option value="correlated_selloff">Correlated Selloff</option>
              <option value="market_wide_stress">Market-Wide Stress Event</option>
            </select>
            <button
              type="button"
              onClick={runStress}
              className="rounded-xl bg-indigo-400 px-3.5 py-1.5 font-semibold text-slate-950 hover:bg-indigo-300"
            >
              Run Stress Test
            </button>
          </div>
          {stressResult && (
            <div className="space-y-2.5 text-xs">
              <div className="grid grid-cols-3 gap-2">
                <div className="liquid-glass-soft rounded-xl p-2.5">
                  <div className="text-[10px] text-slate-400">Before</div>
                  <div className="font-mono font-semibold text-white">₹{stressResult.portfolio_before.toLocaleString('en-IN')}</div>
                </div>
                <div className="liquid-glass-soft rounded-xl p-2.5">
                  <div className="text-[10px] text-slate-400">After Scenario</div>
                  <div className="font-mono font-semibold text-amber-200">₹{stressResult.portfolio_after.toLocaleString('en-IN')}</div>
                </div>
                <div className="liquid-glass-soft rounded-xl p-2.5">
                  <div className="text-[10px] text-slate-400">Est. Impact</div>
                  <div className="font-mono font-semibold text-rose-300">{stressResult.estimated_loss_pct}%</div>
                </div>
              </div>
              <div className="space-y-1">
                {stressResult.most_affected_assets.slice(0, 4).map((a: any) => (
                  <div key={a.symbol} className="flex justify-between rounded-lg bg-white/5 px-2.5 py-1.5">
                    <span>{a.label} ({a.sector})</span>
                    <span className="font-mono text-rose-300">₹{a.loss_amount.toLocaleString('en-IN')} ({a.impact_pct}%)</span>
                  </div>
                ))}
              </div>
              <p className="text-[11px] text-slate-300">{stressResult.beginner_explanation}</p>
            </div>
          )}
        </GlassCard>
      </div>
    </div>
  );
}
