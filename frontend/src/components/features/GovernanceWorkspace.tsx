import React, { useEffect, useState } from 'react';
import { CheckCircle2, Database, FileCheck2, RefreshCw, ShieldCheck } from 'lucide-react';
import { api } from '../../api/client';
import { ErrorBanner, FeatureHeader, GlassCard, LoadingSkeleton, StatusBadge, SuccessBanner } from '../common/GlassUI';

export function GovernanceWorkspace({ selectedSymbol }: { selectedSymbol: string }) {
  const [provenance, setProvenance] = useState<any[]>([]);
  const [audit, setAudit] = useState<any>(null);
  const [recal, setRecal] = useState<any>(null);
  const [statusMatrix, setStatusMatrix] = useState<any>(null);
  const [error, setError] = useState<string | null>(null);
  const [msg, setMsg] = useState<string | null>(null);

  const loadAll = async () => {
    setError(null);
    try {
      const [pv, au, st] = await Promise.all([
        api.provenance(),
        api.auditLogs(),
        api.featureStatus(),
      ]);
      setProvenance(pv.records || []);
      setAudit(au);
      setStatusMatrix(st);
    } catch (e: any) {
      setError(e.message);
    }
  };

  useEffect(() => {
    loadAll();
  }, []);

  const handleRecalibrate = async () => {
    setError(null);
    setMsg(null);
    try {
      const sym = selectedSymbol.startsWith('^') ? 'RELIANCE.NS' : selectedSymbol;
      const res = await api.recalibrate(sym);
      setRecal(res);
      setMsg(res.recalibrated ? `Recalibrated ensemble to ${res.new_version}.` : res.reason);
      await loadAll();
    } catch (e: any) {
      setError(e.message);
    }
  };

  return (
    <div className="space-y-6">
      {error && <ErrorBanner message={error} />}
      {msg && <SuccessBanner message={msg} />}

      {/* Live 22-Feature Status Matrix */}
      <GlassCard>
        <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
          <div>
            <h3 className="text-lg font-semibold text-white">All 22 Features — Live Backend Integration Matrix</h3>
            <p className="text-xs text-slate-300">
              Active Storage Engine: <span className="font-mono text-sky-300">{statusMatrix?.database_backend || '—'}</span>
            </p>
          </div>
          <button
            type="button"
            onClick={loadAll}
            className="liquid-pill inline-flex items-center gap-1.5 rounded-full px-3 py-1.5 text-xs text-white"
          >
            <RefreshCw className="h-3.5 w-3.5" /> Refresh Integrity
          </button>
        </div>

        {!statusMatrix ? (
          <LoadingSkeleton rows={4} />
        ) : (
          <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-3 text-xs">
            {statusMatrix.features.map((f: any) => (
              <div key={f.id} className="liquid-glass-soft flex items-start justify-between gap-2 rounded-2xl p-3">
                <div>
                  <div className="font-medium text-white">#{f.id} {f.name}</div>
                  <div className="mt-0.5 text-[10px] text-slate-400">{f.engine}</div>
                </div>
                <StatusBadge label={f.status === 'priority' ? 'Priority' : 'Active'} tone={f.status === 'priority' ? 'indigo' : 'emerald'} />
              </div>
            ))}
          </div>
        )}
      </GlassCard>

      {/* Feature 14, 15, 16 */}
      <div className="grid gap-5 lg:grid-cols-12">
        <GlassCard className="lg:col-span-6" delay={0.05}>
          <FeatureHeader
            featureNum={14}
            title="Data Provenance & Integrity Verification"
            subtitle="Tracks data source, timestamps, model versions & SHA-256 integrity checksums"
          />
          <div className="max-h-72 space-y-2 overflow-y-auto pr-1 text-xs">
            {provenance.map((p) => (
              <div key={p.id} className="liquid-glass-soft rounded-2xl p-3">
                <div className="flex items-center justify-between">
                  <span className="font-medium text-white">{p.entity_type} • {p.entity_ref}</span>
                  <StatusBadge label={p.calculation_status} tone={p.calculation_status === 'verified' ? 'emerald' : 'amber'} />
                </div>
                <div className="mt-1 text-[10px] text-slate-400">
                  Source: {p.data_source} • Data {p.data_version} • Feature {p.feature_version}
                </div>
                <div className="mt-0.5 font-mono text-[10px] text-sky-300">SHA-256: {p.integrity_hash}</div>
              </div>
            ))}
          </div>
        </GlassCard>

        <GlassCard className="lg:col-span-6" delay={0.08}>
          <FeatureHeader
            featureNum={15}
            title="Tamper-Evident Audit & Human Oversight"
            subtitle="Append-only SHA-256 database hash chain (not a distributed blockchain)"
          />
          {audit && (
            <div className="space-y-3 text-xs">
              <div className="flex items-center justify-between rounded-2xl bg-emerald-500/10 p-3 text-emerald-100">
                <span>Hash Chain Verification ({audit.verification.total_records} records)</span>
                <StatusBadge label={audit.verification.chain_valid ? 'CHAIN VALID' : 'BROKEN'} tone={audit.verification.chain_valid ? 'emerald' : 'rose'} />
              </div>
              <div className="max-h-56 space-y-1.5 overflow-y-auto pr-1">
                {audit.logs.slice(0, 12).map((l: any) => (
                  <div key={l.seq_num} className="rounded-xl bg-white/5 px-3 py-2">
                    <div className="flex justify-between font-medium text-white">
                      <span>#{l.seq_num} {l.event_type}</span>
                      <span className="font-mono text-[10px] text-sky-300">{l.record_hash}</span>
                    </div>
                    <div className="text-[11px] text-slate-300">{l.summary}</div>
                  </div>
                ))}
              </div>
            </div>
          )}
        </GlassCard>
      </div>

      {/* Feature 16: Feedback Recalibration */}
      <GlassCard delay={0.1}>
        <FeatureHeader
          featureNum={16}
          title="Scenario-Error Feedback Recalibration"
          subtitle="Tracks rolling prediction errors and applies integrity-guarded ensemble recalibration"
        />
        <div className="mb-3 flex items-center gap-3 text-xs">
          <button
            type="button"
            onClick={handleRecalibrate}
            className="rounded-xl bg-gradient-to-r from-sky-400 to-emerald-400 px-4 py-2 font-semibold text-slate-950"
          >
            Run Controlled Recalibration ({selectedSymbol.startsWith('^') ? 'RELIANCE.NS' : selectedSymbol})
          </button>
        </div>
        {recal && (
          <div className="grid gap-3 sm:grid-cols-2 text-xs">
            <div className="liquid-glass-soft rounded-2xl p-3">
              <div className="font-semibold text-white">Calibrated Weights ({recal.new_version})</div>
              <div className="mt-2 space-y-1">
                {Object.entries(recal.calibrated_ensemble_weights || {}).map(([m, w]: any) => (
                  <div key={m} className="flex justify-between">
                    <span>{m}</span>
                    <span className="font-mono text-sky-300">{(w * 100).toFixed(1)}%</span>
                  </div>
                ))}
              </div>
            </div>
            <div className="liquid-glass-soft rounded-2xl p-3">
              <div className="font-semibold text-white">Detected Error Patterns</div>
              <ul className="mt-2 list-disc space-y-1 pl-4 text-slate-300">
                {recal.analysis.recurring_patterns.map((p: string, i: number) => (
                  <li key={i}>{p}</li>
                ))}
              </ul>
            </div>
          </div>
        )}
      </GlassCard>
    </div>
  );
}
