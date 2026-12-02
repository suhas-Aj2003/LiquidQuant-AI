import React, { useState } from 'react';
import { motion } from 'framer-motion';
import { AlertTriangle, CheckCircle2, ChevronDown, ChevronUp, HelpCircle, Sparkles } from 'lucide-react';

export function GlassCard({
  children,
  className = '',
  delay = 0,
}: {
  children: React.ReactNode;
  className?: string;
  delay?: number;
}) {
  return (
    <motion.section
      initial={{ opacity: 0, y: 14 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.36, delay, ease: [0.22, 1, 0.36, 1] }}
      className={`liquid-glass rounded-3xl p-5 sm:p-6 ${className}`}
    >
      {children}
    </motion.section>
  );
}

export function StatusBadge({
  label,
  tone = 'sky',
}: {
  label: string;
  tone?: 'sky' | 'emerald' | 'amber' | 'rose' | 'indigo' | 'slate';
}) {
  const styles: Record<string, string> = {
    sky: 'bg-sky-500/15 text-sky-200 border-sky-400/30',
    emerald: 'bg-emerald-500/15 text-emerald-200 border-emerald-400/30',
    amber: 'bg-amber-500/15 text-amber-200 border-amber-400/30',
    rose: 'bg-rose-500/15 text-rose-200 border-rose-400/30',
    indigo: 'bg-indigo-500/15 text-indigo-200 border-indigo-400/30',
    slate: 'bg-white/10 text-slate-200 border-white/20',
  };
  return (
    <span className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-xs font-medium ${styles[tone]}`}>
      {label}
    </span>
  );
}

export function FeatureHeader({
  featureNum,
  title,
  subtitle,
  priority = false,
  statusText = 'Backend Active',
}: {
  featureNum?: number;
  title: string;
  subtitle: string;
  priority?: boolean;
  statusText?: string;
}) {
  return (
    <div className="mb-4 flex flex-wrap items-start justify-between gap-2">
      <div>
        <div className="flex flex-wrap items-center gap-2">
          {featureNum !== undefined && (
            <span className="rounded-full bg-white/10 px-2 py-0.5 font-mono text-[11px] text-slate-300">
              Feature #{featureNum}
            </span>
          )}
          {priority && (
            <StatusBadge label="Highest Priority Engine" tone="indigo" />
          )}
          <StatusBadge label={statusText} tone="emerald" />
        </div>
        <h3 className="mt-1.5 text-lg font-semibold tracking-tight text-white">{title}</h3>
        <p className="text-xs text-slate-300/80">{subtitle}</p>
      </div>
    </div>
  );
}

export function BeginnerGuide({
  beginnerMode,
  what,
  why,
  impact,
  helps,
  limits,
}: {
  beginnerMode: boolean;
  what: string;
  why: string;
  impact: string;
  helps: string;
  limits: string;
}) {
  const [open, setOpen] = useState(false);
  if (!beginnerMode) return null;

  return (
    <div className="mt-4 rounded-2xl border border-sky-400/20 bg-sky-500/5 px-3.5 py-2.5 text-xs">
      <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        className="flex w-full items-center justify-between text-left font-medium text-sky-200 hover:text-white"
      >
        <span className="inline-flex items-center gap-1.5">
          <HelpCircle className="h-3.5 w-3.5 text-sky-300" />
          Beginner Guide: What does this mean &amp; how does it help?
        </span>
        {open ? <ChevronUp className="h-4 w-4" /> : <ChevronDown className="h-4 w-4" />}
      </button>
      {open && (
        <div className="mt-2.5 grid gap-2 border-t border-white/10 pt-2.5 text-slate-200/90 sm:grid-cols-2">
          <div><span className="font-semibold text-sky-200">What it means:</span> {what}</div>
          <div><span className="font-semibold text-sky-200">Why it matters:</span> {why}</div>
          <div><span className="font-semibold text-sky-200">Possible impact:</span> {impact}</div>
          <div><span className="font-semibold text-sky-200">How it helps you:</span> {helps}</div>
          <div className="sm:col-span-2 text-amber-200/90">
            <span className="font-semibold">Limitations:</span> {limits}
          </div>
        </div>
      )}
    </div>
  );
}

export function LoadingSkeleton({ rows = 3 }: { rows?: number }) {
  return (
    <div className="space-y-2.5 animate-pulse">
      {Array.from({ length: rows }).map((_, i) => (
        <div key={i} className="h-9 rounded-2xl bg-white/10" />
      ))}
    </div>
  );
}

export function ErrorBanner({ message }: { message: string }) {
  return (
    <div className="flex items-start gap-2.5 rounded-2xl border border-rose-400/30 bg-rose-500/10 p-3 text-xs text-rose-100">
      <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-rose-300" />
      <div>{message}</div>
    </div>
  );
}

export function SuccessBanner({ message }: { message: string }) {
  return (
    <div className="flex items-start gap-2.5 rounded-2xl border border-emerald-400/30 bg-emerald-500/10 p-3 text-xs text-emerald-100">
      <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-emerald-300" />
      <div>{message}</div>
    </div>
  );
}

export function PriorityCallout({ text }: { text: string }) {
  return (
    <div className="flex items-center gap-2 rounded-2xl border border-indigo-400/25 bg-indigo-500/10 px-3 py-2 text-xs text-indigo-100">
      <Sparkles className="h-3.5 w-3.5 shrink-0 text-indigo-300" />
      <span>{text}</span>
    </div>
  );
}
