import React, { useEffect, useState } from 'react';
import { Award, Clock, Cpu, GitCompare, ShieldAlert, Sliders } from 'lucide-react';
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { api } from '../../api/client';
import {
  BeginnerGuide,
  ErrorBanner,
  FeatureHeader,
  GlassCard,
  LoadingSkeleton,
  PriorityCallout,
  StatusBadge,
} from '../common/GlassUI';

export function PriorityEnginesWorkspace({
  beginnerMode,
  selectedSymbol,
  riskCategory,
}: {
  beginnerMode: boolean;
  selectedSymbol: string;
  riskCategory: string;
}) {
  const [edgeReweight, setEdgeReweight] = useState<any>(null);
  const [conformal, setConformal] = useState<any>(null);
  const [coverage, setCoverage] = useState(0.9);
  const [confShock, setConfShock] = useState(-10);

  const [behLoss, setBehLoss] = useState(14);
  const [behVol, setBehVol] = useState(24);
  const [behDays, setBehDays] = useState(15);
  const [behavioral, setBehavioral] = useState<any>(null);

  const [delays, setDelays] = useState<any>(null);
  const [arbitration, setArbitration] = useState<any>(null);

  const [posVal, setPosVal] = useState(200000);
  const [actionRank, setActionRank] = useState<any>(null);

  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  const activeSym = selectedSymbol.startsWith('^') ? 'RELIANCE.NS' : selectedSymbol;

  const runAllPriority = async () => {
    setLoading(true);
    setError(null);
    try {
      const [ew, cf, bh, dl, arb, ar] = await Promise.all([
        api.edgeReweighting({ learning_rate: 0.45, lookback_days: 30 }),
        api.conformalShock({ symbol: activeSym, shock_pct: confShock, coverage_level: coverage }),
        api.behavioralSim({
          risk_category: riskCategory,
          portfolio_loss_pct: behLoss,
          market_volatility_pct: behVol,
          stress_duration_days: behDays,
        }),
        api.propagationDelay(activeSym),
        api.graphArbitration(activeSym),
        api.actionRanking({
          symbol: activeSym,
          position_value: posVal,
          portfolio_value: 1000000,
          risk_category: riskCategory,
        }),
      ]);
      setEdgeReweight(ew);
      setConformal(cf);
      setBehavioral(bh);
      setDelays(dl);
      setArbitration(arb);
      setActionRank(ar);
    } catch (e: any) {
      setError(e.message);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    runAllPriority();
  }, [activeSym, riskCategory]);

  const rerunConformal = async () => {
    try {
      const res = await api.conformalShock({ symbol: activeSym, shock_pct: confShock, coverage_level: coverage });
      setConformal(res);
    } catch (e: any) {
      setError(e.message);
    }
  };

  const rerunBehavioral = async () => {
    try {
      const res = await api.behavioralSim({
        risk_category: riskCategory,
        portfolio_loss_pct: behLoss,
        market_volatility_pct: behVol,
        stress_duration_days: behDays,
      });
      setBehavioral(res);
    } catch (e: any) {
      setError(e.message);
    }
  };

  const rerunRanking = async () => {
    try {
      const res = await api.actionRanking({
        symbol: activeSym,
        position_value: posVal,
        portfolio_value: 1000000,
        risk_category: riskCategory,
      });
      setActionRank(res);
    } catch (e: any) {
      setError(e.message);
    }
  };

  return (
    <div className="space-y-6">
      <PriorityCallout text="Highest-Priority Core Intelligence Engines (Features 17–22): Real quantitative graph adaptation, conformal uncertainty gating, behavioral capitulation modeling, lag estimation, 5-layer conflict arbitration, and friction-aware simulation ranking." />

      {error && <ErrorBanner message={error} />}

      {/* Feature 22: Simulation-in-the-Loop Action Ranking with Friction (Top Highlight) */}
      <GlassCard>
        <FeatureHeader
          featureNum={22}
          priority
          title="Simulation-in-the-Loop Action Ranking with Friction"
          subtitle={`Simulates 6 candidate decisions for ${activeSym} including brokerage/STT, slippage, liquidity, regime & conformal uncertainty`}
          statusText="Highest Priority #22"
        />
        <div className="mb-4 flex flex-wrap items-center gap-3 text-xs">
          <label className="flex items-center gap-2">
            <span className="text-slate-300">Position Size (₹):</span>
            <input
              type="number"
              min={10000}
              step={25000}
              value={posVal}
              onChange={(e) => setPosVal(Number(e.target.value))}
              className="w-32 rounded-xl border border-white/15 bg-white/5 px-3 py-1.5 font-mono text-white"
            />
          </label>
          <StatusBadge label={`Profile: ${riskCategory}`} tone="sky" />
          <button
            type="button"
            onClick={rerunRanking}
            className="rounded-xl bg-gradient-to-r from-sky-400 to-indigo-400 px-4 py-1.5 font-semibold text-slate-950"
          >
            Re-Simulate &amp; Rank Actions
          </button>
        </div>

        {loading || !actionRank ? (
          <LoadingSkeleton rows={4} />
        ) : (
          <div className="space-y-4">
            <div className="liquid-glass-soft flex flex-wrap items-center justify-between gap-3 rounded-2xl p-4">
              <div>
                <div className="text-xs text-slate-300">Top Simulated Recommendation</div>
                <div className="mt-0.5 flex items-center gap-2 text-xl font-bold text-white">
                  <Award className="h-5 w-5 text-emerald-300" />
                  {actionRank.recommended_action}
                </div>
              </div>
              <div className="text-xs text-slate-300">
                Regime: <span className="font-semibold text-white">{actionRank.simulation_assumptions.market_regime}</span> •
                Gate: <span className="font-semibold text-sky-300">{actionRank.simulation_assumptions.conformal_gate}</span> •
                Slippage: <span className="font-mono text-white">{actionRank.simulation_assumptions.estimated_slippage_bps} bps</span>
              </div>
            </div>

            <div className="grid gap-2.5 md:grid-cols-2">
              {actionRank.rankings.map((r: any) => (
                <div
                  key={r.action}
                  className={`rounded-2xl border p-3.5 text-xs ${
                    r.rank === 1 ? 'border-emerald-400/40 bg-emerald-500/10' : 'border-white/10 bg-white/5'
                  }`}
                >
                  <div className="flex items-center justify-between">
                    <span className="font-semibold text-white">
                      #{r.rank} {r.action}
                    </span>
                    <span className="font-mono text-sky-300">Score {r.score}</span>
                  </div>
                  <div className="mt-1.5 flex flex-wrap gap-3 font-mono text-[11px] text-slate-300">
                    <span>Post-Shock Risk: {r.estimated_risk_pct}%</span>
                    <span>Friction: ₹{r.friction_costs.total_friction_inr} ({r.friction_costs.friction_pct}%)</span>
                  </div>
                  <p className="mt-1.5 text-[11px] text-slate-300">{r.rationale}</p>
                </div>
              ))}
            </div>
            <p className="text-xs text-slate-200">{actionRank.explanation}</p>
          </div>
        )}
        <BeginnerGuide
          beginnerMode={beginnerMode}
          what="Before suggesting an action (like Hold, Reduce Exposure, or Rebalance), the engine tests each option in a mini simulation with trading fees and market uncertainty."
          why="Trading isn't free—taxes, brokerage, and price slippage can eat returns if you trade too often."
          impact="Ranks actions from best to worst so you see both the #1 choice and the alternatives."
          helps="Protects you from unnecessary churn and guides calmer decisions."
          limits="No trades are ever executed automatically; you make the final decision."
        />
      </GlassCard>

      {/* Feature 17 & Feature 18 */}
      <div className="grid gap-5 lg:grid-cols-12">
        <GlassCard className="lg:col-span-6" delay={0.05}>
          <FeatureHeader
            featureNum={17}
            priority
            title="Error-Attributed Edge Re-Weighting"
            subtitle="Bounded MSE error attribution across graph connections with stability clamping & version history"
            statusText="Priority #17"
          />
          {loading || !edgeReweight ? (
            <LoadingSkeleton rows={4} />
          ) : (
            <div className="space-y-3 text-xs">
              <div className="flex items-center justify-between rounded-xl bg-white/5 px-3 py-2">
                <span>Graph Version <span className="font-mono text-sky-300">v{edgeReweight.graph_version}</span></span>
                <span>Modified Edges: <span className="font-mono text-emerald-300">{edgeReweight.modified_count}</span></span>
              </div>
              <div className="max-h-56 space-y-2 overflow-y-auto pr-1">
                {edgeReweight.modifications.slice(0, 8).map((m: any, idx: number) => (
                  <div key={idx} className="liquid-glass-soft rounded-2xl p-3">
                    <div className="flex items-center justify-between font-medium text-white">
                      <span>{m.source_label} → {m.target_label}</span>
                      <span className="font-mono text-sky-300">
                        {m.previous_weight} → {m.updated_weight} ({m.delta >= 0 ? '+' : ''}{m.delta})
                      </span>
                    </div>
                    <div className="mt-1 flex items-center gap-2 text-[10px] text-slate-400">
                      <span>MSE Error: {m.attributed_error_mse}</span>
                      {m.stability_clamped && <StatusBadge label="Stability Clamped" tone="amber" />}
                    </div>
                    <p className="mt-1 text-[11px] text-slate-300">{m.reason}</p>
                  </div>
                ))}
              </div>
              <p className="text-[11px] text-slate-300">{edgeReweight.explanation}</p>
            </div>
          )}
        </GlassCard>

        <GlassCard className="lg:col-span-6" delay={0.08}>
          <FeatureHeader
            featureNum={18}
            priority
            title="Conformal Shock-Loss Bands & Gated Actions"
            subtitle="Statistically calibrated split-conformal loss bounds with automatic safety gating"
            statusText="Priority #18"
          />
          <div className="mb-3 flex flex-wrap items-center gap-3 text-xs">
            <label className="flex items-center gap-1.5">
              <span>Coverage:</span>
              <select
                value={coverage}
                onChange={(e) => setCoverage(Number(e.target.value))}
                className="rounded-xl border border-white/15 bg-[#0b1328] px-2.5 py-1 text-white"
              >
                <option value={0.85}>85%</option>
                <option value={0.9}>90%</option>
                <option value={0.95}>95%</option>
              </select>
            </label>
            <label className="flex items-center gap-1.5">
              <span>Shock %:</span>
              <input
                type="number"
                min={-40}
                max={0}
                value={confShock}
                onChange={(e) => setConfShock(Number(e.target.value))}
                className="w-20 rounded-xl border border-white/15 bg-white/5 px-2 py-1 font-mono text-white"
              />
            </label>
            <button
              type="button"
              onClick={rerunConformal}
              className="rounded-xl bg-sky-400 px-3 py-1 font-semibold text-slate-950"
            >
              Calibrate Band
            </button>
          </div>
          {loading || !conformal ? (
            <LoadingSkeleton rows={4} />
          ) : (
            <div className="space-y-3 text-xs">
              <div className="flex items-center justify-between rounded-2xl bg-white/5 p-3">
                <span className="text-slate-300">Safety Gate Output</span>
                <StatusBadge
                  label={conformal.gate_status}
                  tone={
                    conformal.gate_status === 'Action allowed'
                      ? 'emerald'
                      : conformal.gate_status === 'Action restricted'
                      ? 'amber'
                      : 'rose'
                  }
                />
              </div>
              <div className="grid grid-cols-3 gap-2">
                <div className="liquid-glass-soft rounded-xl p-2.5">
                  <div className="text-[10px] text-slate-400">Worst Bound ({conformal.coverage_level_pct}%)</div>
                  <div className="font-mono font-semibold text-rose-300">{conformal.lower_loss_pct}%</div>
                </div>
                <div className="liquid-glass-soft rounded-xl p-2.5">
                  <div className="text-[10px] text-slate-400">Point Estimate</div>
                  <div className="font-mono font-semibold text-white">{conformal.point_loss_estimate_pct}%</div>
                </div>
                <div className="liquid-glass-soft rounded-xl p-2.5">
                  <div className="text-[10px] text-slate-400">Holdout Coverage</div>
                  <div className="font-mono font-semibold text-emerald-300">{conformal.empirical_holdout_coverage_pct}%</div>
                </div>
              </div>
              <p className="text-slate-200">{conformal.gate_reason}</p>
              <p className="text-[11px] text-slate-300">{conformal.beginner_explanation}</p>
              <div className="text-[10px] text-amber-200/80">{conformal.disclaimer}</div>
            </div>
          )}
        </GlassCard>
      </div>

      {/* Feature 19 & Feature 20 */}
      <div className="grid gap-5 lg:grid-cols-12">
        <GlassCard className="lg:col-span-5" delay={0.1}>
          <FeatureHeader
            featureNum={19}
            priority
            title="Behavioral Reaction & Capitulation Threshold"
            subtitle="Prospect-theory simulated investor stress vs capitulation threshold"
            statusText="Simulated Estimate"
          />
          <div className="mb-3 grid grid-cols-3 gap-2 text-xs">
            <label>
              <span className="text-[10px] text-slate-400">Drop %</span>
              <input
                type="number"
                value={behLoss}
                onChange={(e) => setBehLoss(Number(e.target.value))}
                className="mt-1 w-full rounded-xl border border-white/15 bg-white/5 px-2.5 py-1.5 font-mono text-white"
              />
            </label>
            <label>
              <span className="text-[10px] text-slate-400">Vol %</span>
              <input
                type="number"
                value={behVol}
                onChange={(e) => setBehVol(Number(e.target.value))}
                className="mt-1 w-full rounded-xl border border-white/15 bg-white/5 px-2.5 py-1.5 font-mono text-white"
              />
            </label>
            <label>
              <span className="text-[10px] text-slate-400">Days</span>
              <input
                type="number"
                value={behDays}
                onChange={(e) => setBehDays(Number(e.target.value))}
                className="mt-1 w-full rounded-xl border border-white/15 bg-white/5 px-2.5 py-1.5 font-mono text-white"
              />
            </label>
          </div>
          <button
            type="button"
            onClick={rerunBehavioral}
            className="mb-3 w-full rounded-xl bg-white/15 py-1.5 text-xs font-medium text-white hover:bg-white/25"
          >
            Update Stress Simulation
          </button>
          {behavioral && (
            <div className="space-y-2.5 text-xs">
              <div className="rounded-xl border border-indigo-400/25 bg-indigo-500/10 p-2 text-[10px] text-indigo-100">
                {behavioral.simulation_disclaimer}
              </div>
              <div className="flex justify-between">
                <span>Simulated Stress: <strong className="font-mono text-white">{behavioral.simulated_stress_score}/100</strong></span>
                <span>Threshold: <strong className="font-mono text-amber-300">{behavioral.capitulation_threshold}/100</strong></span>
              </div>
              <div className="h-3 w-full overflow-hidden rounded-full bg-white/10">
                <div
                  className={`h-full rounded-full transition-all ${
                    behavioral.distance_to_threshold <= 0 ? 'bg-rose-400' : behavioral.distance_to_threshold <= 15 ? 'bg-amber-400' : 'bg-emerald-400'
                  }`}
                  style={{ width: `${Math.min(100, behavioral.simulated_stress_score)}%` }}
                />
              </div>
              <div className="font-semibold text-white">{behavioral.potential_behavioral_response}</div>
              <p className="text-[11px] text-slate-300">{behavioral.explanation}</p>
            </div>
          )}
        </GlassCard>

        <GlassCard className="lg:col-span-7" delay={0.12}>
          <FeatureHeader
            featureNum={20}
            priority
            title="Learned Propagation-Delay Windows"
            subtitle={`Regime-conditioned lag window estimation from ${activeSym.replace('.NS', '')} to connected stocks`}
            statusText="Priority #20"
          />
          {loading || !delays ? (
            <LoadingSkeleton rows={4} />
          ) : (
            <div className="space-y-3 text-xs">
              <div className="text-slate-300">
                Active Regime Context: <StatusBadge label={delays.regime_context} tone="sky" />
              </div>
              <div className="max-h-60 space-y-2 overflow-y-auto pr-1">
                {delays.estimates.map((est: any) => (
                  <div key={est.target_symbol} className="liquid-glass-soft rounded-2xl p-3">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="font-semibold text-white">
                        {est.source_symbol.replace('.NS', '')} → {est.target_label}
                      </span>
                      <StatusBadge
                        label={est.delay_window}
                        tone={est.evidence_sufficient ? 'emerald' : 'amber'}
                      />
                    </div>
                    <div className="mt-1 flex gap-4 font-mono text-[10px] text-slate-400">
                      <span>Strength: {est.dependency_strength}</span>
                      <span>Uncertainty: {(est.uncertainty_score * 100).toFixed(0)}%</span>
                      <span>Samples: {est.historical_sample_count}d</span>
                    </div>
                    <p className="mt-1 text-[11px] text-slate-300">{est.explanation}</p>
                  </div>
                ))}
              </div>
            </div>
          )}
        </GlassCard>
      </div>

      {/* Feature 21: Error-Driven Multi-Layer Graph Arbitration */}
      <GlassCard delay={0.14}>
        <FeatureHeader
          featureNum={21}
          priority
          title="Error-Driven Multi-Layer Graph Arbitration"
          subtitle="Compares 5 graph layers, surfaces conflicting signals honestly & resolves via error-weighted reliability"
          statusText="Priority #21"
        />
        {loading || !arbitration ? (
          <LoadingSkeleton rows={4} />
        ) : (
          <div className="grid gap-5 lg:grid-cols-12 text-xs">
            <div className="h-56 lg:col-span-6">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={arbitration.active_layers} layout="vertical" margin={{ left: 30 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="rgba(255,255,255,0.06)" />
                  <XAxis type="number" domain={[0, 100]} tick={{ fill: '#94a3b8', fontSize: 10 }} />
                  <YAxis type="category" dataKey="layer" width={140} tick={{ fill: '#e2e8f0', fontSize: 10 }} />
                  <Tooltip contentStyle={{ backgroundColor: '#091022', borderRadius: '12px', fontSize: '11px' }} />
                  <Bar dataKey="risk_score" fill="#38bdf8" radius={[0, 8, 8, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
            <div className="space-y-3 lg:col-span-6">
              <div className="liquid-glass-soft rounded-2xl p-3.5">
                <div className="flex items-center justify-between">
                  <span className="text-slate-300">Arbitrated Decision</span>
                  <span className="font-mono font-bold text-sky-300">Risk {arbitration.arbitrated_risk_score}/100</span>
                </div>
                <div className="mt-1 text-base font-bold text-white">{arbitration.selected_decision}</div>
              </div>

              <div className="space-y-1.5">
                <div className="font-semibold text-slate-200">
                  Detected Cross-Layer Conflicts ({arbitration.conflicting_signals.length})
                </div>
                {arbitration.conflicting_signals.length === 0 ? (
                  <div className="rounded-xl bg-emerald-500/10 p-2.5 text-emerald-200">
                    All 5 graph layers broadly agree within conflict tolerance.
                  </div>
                ) : (
                  arbitration.conflicting_signals.slice(0, 4).map((c: any, idx: number) => (
                    <div key={idx} className="rounded-xl border border-amber-400/25 bg-amber-500/10 p-2 text-[11px] text-amber-100">
                      {c.layer_a}: <strong>{c.signal_a}</strong> vs {c.layer_b}: <strong>{c.signal_b}</strong> (gap {c.disagreement_gap})
                    </div>
                  ))
                )}
              </div>
              <p className="text-slate-300">{arbitration.explanation}</p>
            </div>
          </div>
        )}
      </GlassCard>
    </div>
  );
}
