import React, { useEffect, useState } from 'react';
import { Briefcase, PieChart as PieIcon, Play, RotateCcw, ShieldCheck } from 'lucide-react';
import { Cell, Pie, PieChart, ResponsiveContainer, Scatter, ScatterChart, Tooltip, XAxis, YAxis, CartesianGrid } from 'recharts';
import { api } from '../../api/client';
import {
  BeginnerGuide,
  ErrorBanner,
  FeatureHeader,
  GlassCard,
  LoadingSkeleton,
  StatusBadge,
  SuccessBanner,
} from '../common/GlassUI';

const PIE_COLORS = ['#38bdf8', '#818cf8', '#34d399', '#fbbf24', '#f472b6', '#a78bfa', '#2dd4bf', '#fb7185', '#60a5fa', '#4ade80'];

export function PortfolioWorkspace({
  beginnerMode,
  selectedSymbol,
  onRiskCategoryChange,
}: {
  beginnerMode: boolean;
  selectedSymbol: string;
  onRiskCategoryChange: (cat: string) => void;
}) {
  const [duration, setDuration] = useState(5);
  const [objective, setObjective] = useState('balanced_growth');
  const [tolerance, setTolerance] = useState('moderate');
  const [amount, setAmount] = useState(500000);
  const [goal, setGoal] = useState('Long-term wealth creation');
  const [liquidity, setLiquidity] = useState('medium');

  const [riskResult, setRiskResult] = useState<any>(null);
  const [constructed, setConstructed] = useState<any>(null);
  const [optObj, setOptObj] = useState('max_sharpe');
  const [optimized, setOptimized] = useState<any>(null);

  const [virtualPort, setVirtualPort] = useState<any>(null);
  const [tradeSymbol, setTradeSymbol] = useState(selectedSymbol);
  const [tradeQty, setTradeQty] = useState(10);
  const [tradeSide, setTradeSide] = useState<'BUY' | 'SELL'>('BUY');
  const [statusMsg, setStatusMsg] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    setTradeSymbol(selectedSymbol);
  }, [selectedSymbol]);

  const loadInitial = async () => {
    try {
      const [vp, opt] = await Promise.all([
        api.getVirtualPortfolio(),
        api.optimizePortfolio({ objective: 'max_sharpe' }),
      ]);
      setVirtualPort(vp);
      setOptimized(opt);
    } catch (e: any) {
      setError(e.message);
    }
  };

  useEffect(() => {
    loadInitial();
  }, []);

  const handleAssessAndBuild = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const rp = await api.assessRisk({
        investment_duration_years: duration,
        investment_objective: objective,
        risk_tolerance: tolerance,
        investment_amount: amount,
        financial_goal: goal,
        liquidity_need: liquidity,
      });
      setRiskResult(rp);
      onRiskCategoryChange(rp.risk_category);
      const port = await api.constructPortfolio({
        capital: amount,
        risk_category: rp.risk_category,
        financial_goal: goal,
        risk_profile_id: rp.profile_id,
      });
      setConstructed(port);
    } catch (err: any) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  const handleOptimize = async (obj: string) => {
    setOptObj(obj);
    setError(null);
    try {
      const res = await api.optimizePortfolio({ objective: obj });
      setOptimized(res);
    } catch (err: any) {
      setError(err.message);
    }
  };

  const handleVirtualTrade = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setStatusMsg(null);
    try {
      const res = await api.placeVirtualOrder({
        symbol: tradeSymbol,
        side: tradeSide,
        quantity: tradeQty,
      });
      setVirtualPort(res);
      setStatusMsg(`Simulated ${tradeSide} ${tradeQty} ${tradeSymbol} recorded in paper portfolio.`);
    } catch (err: any) {
      setError(err.message);
    }
  };

  const handleResetVirtual = async () => {
    try {
      const res = await api.resetVirtualPortfolio(1000000);
      setVirtualPort(res);
      setStatusMsg('Virtual paper portfolio reset to ₹10,00,000 simulated capital.');
    } catch (err: any) {
      setError(err.message);
    }
  };

  return (
    <div className="space-y-6">
      {error && <ErrorBanner message={error} />}
      {statusMsg && <SuccessBanner message={statusMsg} />}

      {/* Features 5 & 6: Risk Assessment + Personalized Portfolio Construction */}
      <div className="grid gap-5 lg:grid-cols-12">
        <GlassCard className="lg:col-span-5">
          <FeatureHeader
            featureNum={5}
            title="Investor Risk-Profile Assessment"
            subtitle="Tailors recommendations to your horizon, comfort & cash needs (no sensitive banking info asked)"
          />
          <form onSubmit={handleAssessAndBuild} className="space-y-3 text-xs">
            <div className="grid grid-cols-2 gap-3">
              <label className="block">
                <span className="text-slate-300">Duration (Years)</span>
                <input
                  type="number"
                  min={1}
                  max={40}
                  value={duration}
                  onChange={(e) => setDuration(Number(e.target.value))}
                  className="mt-1 w-full rounded-xl border border-white/15 bg-white/5 px-3 py-2 text-white"
                />
              </label>
              <label className="block">
                <span className="text-slate-300">Capital (₹)</span>
                <input
                  type="number"
                  min={5000}
                  step={5000}
                  value={amount}
                  onChange={(e) => setAmount(Number(e.target.value))}
                  className="mt-1 w-full rounded-xl border border-white/15 bg-white/5 px-3 py-2 text-white"
                />
              </label>
            </div>
            <div className="grid grid-cols-2 gap-3">
              <label className="block">
                <span className="text-slate-300">Risk Tolerance</span>
                <select
                  value={tolerance}
                  onChange={(e) => setTolerance(e.target.value)}
                  className="mt-1 w-full rounded-xl border border-white/15 bg-[#0b1328] px-3 py-2 text-white"
                >
                  <option value="low">Low (Prefer stability)</option>
                  <option value="moderate">Moderate (Balanced)</option>
                  <option value="high">High (Can ride swings)</option>
                </select>
              </label>
              <label className="block">
                <span className="text-slate-300">Liquidity Need</span>
                <select
                  value={liquidity}
                  onChange={(e) => setLiquidity(e.target.value)}
                  className="mt-1 w-full rounded-xl border border-white/15 bg-[#0b1328] px-3 py-2 text-white"
                >
                  <option value="high">High (May need cash soon)</option>
                  <option value="medium">Medium</option>
                  <option value="low">Low (Can stay invested)</option>
                </select>
              </label>
            </div>
            <label className="block">
              <span className="text-slate-300">Objective</span>
              <select
                value={objective}
                onChange={(e) => setObjective(e.target.value)}
                className="mt-1 w-full rounded-xl border border-white/15 bg-[#0b1328] px-3 py-2 text-white"
              >
                <option value="capital_preservation">Capital Preservation</option>
                <option value="steady_income">Steady Income</option>
                <option value="balanced_growth">Balanced Growth</option>
                <option value="wealth_creation">Long-Term Wealth Creation</option>
              </select>
            </label>
            <label className="block">
              <span className="text-slate-300">Financial Goal</span>
              <input
                type="text"
                value={goal}
                onChange={(e) => setGoal(e.target.value)}
                className="mt-1 w-full rounded-xl border border-white/15 bg-white/5 px-3 py-2 text-white"
              />
            </label>
            <button
              type="submit"
              disabled={busy}
              className="w-full rounded-2xl bg-gradient-to-r from-sky-400 to-indigo-400 px-4 py-2.5 text-xs font-semibold text-slate-950 transition hover:opacity-95 disabled:opacity-50"
            >
              {busy ? 'Calculating Profile & Portfolio...' : 'Assess Risk & Build Personalized Portfolio'}
            </button>
          </form>

          {riskResult && (
            <div className="mt-4 liquid-glass-soft rounded-2xl p-3.5 text-xs">
              <div className="flex items-center justify-between">
                <span className="font-semibold text-white">Assigned: {riskResult.risk_category}</span>
                <StatusBadge label={`${riskResult.beginner_risk_label} (${riskResult.risk_score}/100)`} tone="sky" />
              </div>
              <p className="mt-2 text-slate-300">{riskResult.explanation}</p>
            </div>
          )}
          <BeginnerGuide
            beginnerMode={beginnerMode}
            what="Measures how much temporary market drop you can comfortably handle without panic."
            why="Investing beyond your comfort zone is the #1 reason beginners sell at the worst time."
            impact="Sets your risk score and guides how cautious or growth-focused your portfolio should be."
            helps="Keeps your plan realistic for your timeline."
            limits="Your real-life situation can change; update your profile whenever goals shift."
          />
        </GlassCard>

        <GlassCard className="lg:col-span-7" delay={0.05}>
          <FeatureHeader
            featureNum={6}
            title="Personalized Portfolio Construction"
            subtitle="Diversified NSE allocations tailored to your risk score with clear per-stock reasons"
          />
          {!constructed ? (
            <div className="rounded-2xl border border-dashed border-white/15 p-8 text-center text-xs text-slate-300">
              Submit your risk assessment on the left to generate a personalized, sector-capped NSE portfolio allocation.
            </div>
          ) : (
            <div className="space-y-4">
              <div className="grid grid-cols-3 gap-3">
                <div className="liquid-glass-soft rounded-2xl p-3">
                  <div className="text-[11px] text-slate-400">Est. Annual Volatility</div>
                  <div className="font-mono text-base font-semibold text-white">{constructed.expected_volatility_pct}%</div>
                </div>
                <div className="liquid-glass-soft rounded-2xl p-3">
                  <div className="text-[11px] text-slate-400">Diversification Score</div>
                  <div className="font-mono text-base font-semibold text-emerald-300">{constructed.diversification_score}/100</div>
                </div>
                <div className="liquid-glass-soft rounded-2xl p-3">
                  <div className="text-[11px] text-slate-400">Profile</div>
                  <div className="font-mono text-base font-semibold text-sky-300">{constructed.risk_category}</div>
                </div>
              </div>

              <p className="text-xs text-slate-200">{constructed.explanation}</p>

              <div className="grid gap-4 sm:grid-cols-12">
                <div className="h-52 sm:col-span-5">
                  <ResponsiveContainer width="100%" height="100%">
                    <PieChart>
                      <Pie data={constructed.allocations} dataKey="weight_pct" nameKey="display_symbol" innerRadius={44} outerRadius={78} paddingAngle={2}>
                        {constructed.allocations.map((_: any, i: number) => (
                          <Cell key={i} fill={PIE_COLORS[i % PIE_COLORS.length]} />
                        ))}
                      </Pie>
                      <Tooltip contentStyle={{ backgroundColor: '#091022', borderRadius: '12px', fontSize: '11px' }} />
                    </PieChart>
                  </ResponsiveContainer>
                </div>
                <div className="max-h-52 space-y-1.5 overflow-y-auto pr-1 sm:col-span-7">
                  {constructed.allocations.map((a: any) => (
                    <div key={a.symbol} className="rounded-xl bg-white/5 px-3 py-2 text-xs">
                      <div className="flex items-center justify-between">
                        <span className="font-semibold text-white">{a.display_symbol} <span className="text-[10px] text-slate-400">({a.sector})</span></span>
                        <span className="font-mono text-sky-300">{a.weight_pct}% • ₹{a.allocated_amount.toLocaleString('en-IN')}</span>
                      </div>
                      <div className="mt-0.5 text-[10px] text-slate-300">{a.rationale}</div>
                    </div>
                  ))}
                </div>
              </div>
              <div className="rounded-xl border border-amber-400/20 bg-amber-500/10 px-3 py-2 text-[11px] text-amber-200">
                {constructed.disclaimer}
              </div>
            </div>
          )}
        </GlassCard>
      </div>

      {/* Features 7 & 8: Optimization + Virtual Capital Simulation */}
      <div className="grid gap-5 lg:grid-cols-12">
        <GlassCard className="lg:col-span-6" delay={0.08}>
          <FeatureHeader
            featureNum={7}
            title="Portfolio Optimization & Efficient Frontier"
            subtitle="SciPy SLSQP optimization balancing expected returns, covariance & allocation caps"
          />
          <div className="mb-3 flex flex-wrap gap-2">
            {[
              ['max_sharpe', 'Best Risk-Adjusted (Sharpe)'],
              ['min_volatility', 'Lowest Volatility'],
              ['risk_parity', 'Equal Risk Parity'],
            ].map(([key, label]) => (
              <button
                key={key}
                type="button"
                onClick={() => handleOptimize(key)}
                className={`rounded-full px-3 py-1 text-xs font-medium transition ${
                  optObj === key ? 'bg-sky-400 text-slate-950' : 'bg-white/10 text-slate-200 hover:bg-white/20'
                }`}
              >
                {label}
              </button>
            ))}
          </div>

          {!optimized ? (
            <LoadingSkeleton rows={4} />
          ) : (
            <div className="space-y-3">
              <div className="grid grid-cols-3 gap-2.5 text-xs">
                <div className="liquid-glass-soft rounded-xl p-2.5">
                  <div className="text-[10px] text-slate-400">Hist. Return</div>
                  <div className="font-mono font-semibold text-emerald-300">{optimized.expected_return_pct}%</div>
                </div>
                <div className="liquid-glass-soft rounded-xl p-2.5">
                  <div className="text-[10px] text-slate-400">Volatility ({optimized.volatility_label})</div>
                  <div className="font-mono font-semibold text-white">{optimized.expected_volatility_pct}%</div>
                </div>
                <div className="liquid-glass-soft rounded-xl p-2.5">
                  <div className="text-[10px] text-slate-400">Sharpe Ratio</div>
                  <div className="font-mono font-semibold text-sky-300">{optimized.sharpe_ratio}</div>
                </div>
              </div>

              <div className="h-44 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <ScatterChart>
                    <CartesianGrid strokeDasharray="3 3" stroke="rgba(255,255,255,0.07)" />
                    <XAxis type="number" dataKey="volatility_pct" name="Volatility %" unit="%" tick={{ fill: '#94a3b8', fontSize: 10 }} />
                    <YAxis type="number" dataKey="expected_return_pct" name="Return %" unit="%" tick={{ fill: '#94a3b8', fontSize: 10 }} />
                    <Tooltip contentStyle={{ backgroundColor: '#091022', borderRadius: '12px', fontSize: '11px' }} />
                    <Scatter name="Efficient Frontier" data={optimized.efficient_frontier} fill="#38bdf8" />
                  </ScatterChart>
                </ResponsiveContainer>
              </div>

              <div className="grid grid-cols-2 gap-2 text-xs">
                {optimized.allocations.map((a: any) => (
                  <div key={a.symbol} className="flex items-center justify-between rounded-xl bg-white/5 px-2.5 py-1.5">
                    <span className="text-slate-200">{a.symbol.replace('.NS', '')}</span>
                    <span className="font-mono text-sky-300">{a.weight_pct}%</span>
                  </div>
                ))}
              </div>
              <p className="text-xs text-slate-300">{optimized.explanation}</p>
            </div>
          )}
        </GlassCard>

        <GlassCard className="lg:col-span-6" delay={0.1}>
          <FeatureHeader
            featureNum={8}
            title="Virtual-Capital Paper Trading Simulation"
            subtitle="Practice buying & selling NSE stocks with virtual ₹ — zero real brokerage connection"
            statusText="Simulation Only"
          />
          {!virtualPort ? (
            <LoadingSkeleton rows={4} />
          ) : (
            <div className="space-y-3">
              <div className="rounded-2xl border border-indigo-400/25 bg-indigo-500/10 px-3 py-2 text-[11px] text-indigo-100">
                {virtualPort.simulation_notice}
              </div>

              <div className="grid grid-cols-2 gap-2.5 sm:grid-cols-4 text-xs">
                <div className="liquid-glass-soft rounded-xl p-2.5">
                  <div className="text-[10px] text-slate-400">Total Value</div>
                  <div className="font-mono font-semibold text-white">₹{virtualPort.total_portfolio_value.toLocaleString('en-IN')}</div>
                </div>
                <div className="liquid-glass-soft rounded-xl p-2.5">
                  <div className="text-[10px] text-slate-400">Cash</div>
                  <div className="font-mono font-semibold text-sky-300">₹{virtualPort.cash_balance.toLocaleString('en-IN')}</div>
                </div>
                <div className="liquid-glass-soft rounded-xl p-2.5">
                  <div className="text-[10px] text-slate-400">Unrealized P&amp;L</div>
                  <div className={`font-mono font-semibold ${virtualPort.unrealized_pnl >= 0 ? 'text-emerald-300' : 'text-rose-300'}`}>
                    ₹{virtualPort.unrealized_pnl.toLocaleString('en-IN')}
                  </div>
                </div>
                <div className="liquid-glass-soft rounded-xl p-2.5">
                  <div className="text-[10px] text-slate-400">Realized P&amp;L</div>
                  <div className={`font-mono font-semibold ${virtualPort.realized_pnl >= 0 ? 'text-emerald-300' : 'text-rose-300'}`}>
                    ₹{virtualPort.realized_pnl.toLocaleString('en-IN')}
                  </div>
                </div>
              </div>

              <form onSubmit={handleVirtualTrade} className="flex flex-wrap items-end gap-2 text-xs">
                <input
                  type="text"
                  value={tradeSymbol}
                  onChange={(e) => setTradeSymbol(e.target.value.toUpperCase())}
                  className="w-32 rounded-xl border border-white/15 bg-white/5 px-2.5 py-2 font-mono text-white"
                  placeholder="RELIANCE.NS"
                />
                <select
                  value={tradeSide}
                  onChange={(e) => setTradeSide(e.target.value as 'BUY' | 'SELL')}
                  className="rounded-xl border border-white/15 bg-[#0b1328] px-2.5 py-2 text-white"
                >
                  <option value="BUY">BUY</option>
                  <option value="SELL">SELL</option>
                </select>
                <input
                  type="number"
                  min={1}
                  value={tradeQty}
                  onChange={(e) => setTradeQty(Number(e.target.value))}
                  className="w-20 rounded-xl border border-white/15 bg-white/5 px-2.5 py-2 font-mono text-white"
                />
                <button
                  type="submit"
                  className="inline-flex items-center gap-1 rounded-xl bg-emerald-400 px-3.5 py-2 font-semibold text-slate-950 hover:bg-emerald-300"
                >
                  <Play className="h-3.5 w-3.5" /> Simulate
                </button>
                <button
                  type="button"
                  onClick={handleResetVirtual}
                  className="inline-flex items-center gap-1 rounded-xl bg-white/10 px-3 py-2 text-slate-200 hover:bg-white/20"
                >
                  <RotateCcw className="h-3.5 w-3.5" /> Reset
                </button>
              </form>

              {virtualPort.holdings.length > 0 && (
                <div className="max-h-32 space-y-1.5 overflow-y-auto">
                  {virtualPort.holdings.map((h: any) => (
                    <div key={h.symbol} className="flex items-center justify-between rounded-xl bg-white/5 px-3 py-1.5 text-xs">
                      <span>{h.symbol.replace('.NS', '')} ({h.quantity} @ ₹{h.avg_cost})</span>
                      <span className={`font-mono ${h.unrealized_pnl >= 0 ? 'text-emerald-300' : 'text-rose-300'}`}>
                        ₹{h.unrealized_pnl.toLocaleString('en-IN')} ({h.return_pct}%)
                      </span>
                    </div>
                  ))}
                </div>
              )}

              {virtualPort.transactions.length > 0 && (
                <div className="max-h-28 space-y-1 overflow-y-auto border-t border-white/10 pt-2 text-[11px] text-slate-300">
                  {virtualPort.transactions.slice(0, 6).map((t: any) => (
                    <div key={t.id} className="flex justify-between">
                      <span>{t.side} {t.quantity} {t.symbol.replace('.NS', '')} @ ₹{t.execution_price}</span>
                      <span className="font-mono">₹{t.total_value.toLocaleString('en-IN')}</span>
                    </div>
                  ))}
                </div>
              )}
            </div>
          )}
        </GlassCard>
      </div>
    </div>
  );
}
