import React, { useEffect, useState } from 'react';
import { AnimatePresence, motion } from 'framer-motion';
import {
  Activity,
  Briefcase,
  Cpu,
  GitBranch,
  HelpCircle,
  Lock,
  Radio,
  ShieldCheck,
  Sparkles,
  UserCheck,
} from 'lucide-react';
import { api, getWsUrl, setToken } from './api/client';
import { StatusBadge } from './components/common/GlassUI';
import { GovernanceWorkspace } from './components/features/GovernanceWorkspace';
import { GraphRiskWorkspace } from './components/features/GraphRiskWorkspace';
import { MarketWorkspace } from './components/features/MarketWorkspace';
import { PortfolioWorkspace } from './components/features/PortfolioWorkspace';
import { PriorityEnginesWorkspace } from './components/features/PriorityEnginesWorkspace';

type TabKey = 'market' | 'portfolio' | 'graph' | 'priority' | 'governance';

const NAV_ITEMS: { key: TabKey; label: string; short: string; icon: React.ComponentType<any>; badge?: string }[] = [
  { key: 'market', label: 'Market, AI & News', short: 'Market', icon: Activity },
  { key: 'portfolio', label: 'Risk, Portfolio & Paper', short: 'Portfolio', icon: Briefcase },
  { key: 'graph', label: 'Network, Regime & Stress', short: 'Graph Risk', icon: GitBranch },
  { key: 'priority', label: 'Priority Engines (17–22)', short: 'Priority', icon: Cpu, badge: 'TOP 6' },
  { key: 'governance', label: 'Integrity, Audit & Status', short: 'Audit', icon: ShieldCheck },
];

const QUICK_STOCKS = ['RELIANCE.NS', 'TCS.NS', 'HDFCBANK.NS', 'INFY.NS', 'ICICIBANK.NS', 'SBIN.NS', 'ITC.NS'];

export default function App() {
  const [activeTab, setActiveTab] = useState<TabKey>('market');
  const [selectedSymbol, setSelectedSymbol] = useState('RELIANCE.NS');
  const [beginnerMode, setBeginnerMode] = useState(true);
  const [riskCategory, setRiskCategory] = useState('Moderate');
  const [wsConnected, setWsConnected] = useState(false);
  const [liveQuotes, setLiveQuotes] = useState<Record<string, any>>({});
  const [marketStatusMsg, setMarketStatusMsg] = useState('Checking NSE/BSE session...');
  const [user, setUser] = useState<any>(null);
  const [authOpen, setAuthOpen] = useState(false);
  const [authMode, setAuthMode] = useState<'login' | 'register'>('login');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [fullName, setFullName] = useState('');
  const [authError, setAuthError] = useState<string | null>(null);

  useEffect(() => {
    api.me().then(setUser).catch(() => setUser(null));
  }, []);

  useEffect(() => {
    let ws: WebSocket | null = null;
    let reconnectTimer: number | undefined;
    let alive = true;

    const connect = () => {
      try {
        ws = new WebSocket(getWsUrl('^NSEI,RELIANCE.NS,TCS.NS,HDFCBANK.NS,INFY.NS'));
        ws.onopen = () => {
          if (alive) setWsConnected(true);
        };
        ws.onmessage = (evt) => {
          try {
            const data = JSON.parse(evt.data);
            if (data.market_status?.status) {
              setMarketStatusMsg(
                data.market_status.is_open ? 'NSE/BSE Open (Delayed Feed)' : 'NSE/BSE Closed (Historical EOD)'
              );
            }
            if (Array.isArray(data.quotes)) {
              const next: Record<string, any> = {};
              data.quotes.forEach((q: any) => {
                if (q.symbol && !q.error) next[q.symbol] = q;
              });
              setLiveQuotes((prev) => ({ ...prev, ...next }));
            }
          } catch {
            // ignore malformed frame
          }
        };
        ws.onclose = () => {
          if (alive) {
            setWsConnected(false);
            reconnectTimer = window.setTimeout(connect, 10000);
          }
        };
      } catch {
        setWsConnected(false);
      }
    };

    connect();
    return () => {
      alive = false;
      if (reconnectTimer) clearTimeout(reconnectTimer);
      if (ws) ws.close();
    };
  }, []);

  const handleAuthSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setAuthError(null);
    try {
      const res =
        authMode === 'login'
          ? await api.login({ email, password })
          : await api.register({ email, full_name: fullName, password });
      setToken(res.access_token);
      setUser(res.user);
      setAuthOpen(false);
    } catch (err: any) {
      setAuthError(err.message);
    }
  };

  return (
    <div className="min-h-screen pb-24 lg:pb-8">
      <div className="aurora-bg" />

      <div className="mx-auto flex max-w-[1440px] gap-6 px-4 pt-4 sm:px-6 lg:pt-6">
        {/* Desktop Liquid Glass Sidebar */}
        <aside className="hidden w-64 shrink-0 lg:block">
          <div className="liquid-glass sticky top-6 rounded-3xl p-4">
            <div className="mb-5 flex items-center gap-2.5 px-2">
              <div className="flex h-10 w-10 items-center justify-center rounded-2xl bg-gradient-to-br from-sky-400 to-indigo-500 text-slate-950 shadow-lg">
                <Sparkles className="h-5 w-5" />
              </div>
              <div>
                <h1 className="text-sm font-bold tracking-tight text-white">LiquidQuant AI</h1>
                <p className="text-[11px] text-slate-400">NSE / BSE Planner</p>
              </div>
            </div>

            <nav className="space-y-1.5" aria-label="Primary navigation">
              {NAV_ITEMS.map((item) => {
                const Icon = item.icon;
                const active = activeTab === item.key;
                return (
                  <button
                    key={item.key}
                    type="button"
                    onClick={() => setActiveTab(item.key)}
                    className={`flex w-full items-center justify-between rounded-2xl px-3 py-2.5 text-left text-xs font-medium transition ${
                      active
                        ? 'bg-gradient-to-r from-sky-400/25 to-indigo-400/20 text-white border border-sky-400/35 shadow-sm'
                        : 'text-slate-300 hover:bg-white/10 hover:text-white'
                    }`}
                  >
                    <span className="flex items-center gap-2.5">
                      <Icon className={`h-4 w-4 ${active ? 'text-sky-300' : 'text-slate-400'}`} />
                      {item.label}
                    </span>
                    {item.badge && (
                      <span className="rounded-full bg-indigo-500/30 px-2 py-0.5 text-[9px] font-bold text-indigo-200">
                        {item.badge}
                      </span>
                    )}
                  </button>
                );
              })}
            </nav>

            <div className="mt-5 border-t border-white/10 pt-4">
              <div className="mb-2 px-2 text-[10px] font-semibold uppercase tracking-wider text-slate-400">
                Quick Stock Focus
              </div>
              <div className="flex flex-wrap gap-1.5 px-1">
                {QUICK_STOCKS.map((s) => (
                  <button
                    key={s}
                    type="button"
                    onClick={() => setSelectedSymbol(s)}
                    className={`rounded-full px-2.5 py-1 text-[11px] font-medium transition ${
                      selectedSymbol === s
                        ? 'bg-sky-400 text-slate-950'
                        : 'bg-white/5 text-slate-300 hover:bg-white/15'
                    }`}
                  >
                    {s.replace('.NS', '')}
                  </button>
                ))}
              </div>
            </div>

            <div className="mt-5 rounded-2xl border border-white/10 bg-white/5 p-3 text-[11px] text-slate-300">
              <div className="font-semibold text-white">Educational Advisory Mode</div>
              <p className="mt-1 leading-relaxed text-slate-400">
                All forecasts, graphs, and virtual trades are analytical planning tools—no real orders are placed.
              </p>
            </div>
          </div>
        </aside>

        {/* Main Content Area */}
        <main className="min-w-0 flex-1 space-y-5">
          {/* Dynamic Island-style Top Liquid Bar */}
          <header className="liquid-glass flex flex-wrap items-center justify-between gap-3 rounded-3xl px-4 py-3 sm:px-5">
            <div className="flex flex-wrap items-center gap-2.5">
              <span className="inline-flex items-center gap-1.5 rounded-full bg-white/10 px-3 py-1 text-xs font-medium text-white">
                <Radio className={`h-3.5 w-3.5 ${wsConnected ? 'text-emerald-400 animate-pulse' : 'text-amber-300'}`} />
                {wsConnected ? 'WS Stream Connected' : 'REST Sync Active'}
              </span>
              <StatusBadge label={marketStatusMsg} tone="sky" />
              <StatusBadge label={`Focus: ${selectedSymbol.replace('.NS', '')}`} tone="indigo" />
            </div>

            <div className="flex items-center gap-2">
              <button
                type="button"
                onClick={() => setBeginnerMode((v) => !v)}
                className={`inline-flex items-center gap-1.5 rounded-full px-3 py-1.5 text-xs font-medium transition ${
                  beginnerMode
                    ? 'bg-emerald-500/20 text-emerald-200 border border-emerald-400/35'
                    : 'bg-white/10 text-slate-300 border border-white/15'
                }`}
              >
                <HelpCircle className="h-3.5 w-3.5" />
                Beginner Guide: {beginnerMode ? 'ON' : 'OFF'}
              </button>

              {user ? (
                <button
                  type="button"
                  onClick={() => {
                    setToken(null);
                    setUser(null);
                  }}
                  className="liquid-pill inline-flex items-center gap-1.5 rounded-full px-3 py-1.5 text-xs text-white"
                >
                  <UserCheck className="h-3.5 w-3.5 text-emerald-300" />
                  {user.full_name} (Sign out)
                </button>
              ) : (
                <button
                  type="button"
                  onClick={() => setAuthOpen(true)}
                  className="liquid-pill inline-flex items-center gap-1.5 rounded-full px-3 py-1.5 text-xs text-sky-100 hover:text-white"
                >
                  <Lock className="h-3.5 w-3.5" />
                  Sign In
                </button>
              )}
            </div>
          </header>

          {/* Animated Workspace Body */}
          <AnimatePresence mode="wait">
            <motion.div
              key={activeTab}
              initial={{ opacity: 0, y: 10 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0, y: -8 }}
              transition={{ duration: 0.22 }}
            >
              {activeTab === 'market' && (
                <MarketWorkspace
                  selectedSymbol={selectedSymbol}
                  onSelectSymbol={setSelectedSymbol}
                  beginnerMode={beginnerMode}
                  liveQuotes={liveQuotes}
                />
              )}
              {activeTab === 'portfolio' && (
                <PortfolioWorkspace
                  beginnerMode={beginnerMode}
                  selectedSymbol={selectedSymbol}
                  onRiskCategoryChange={setRiskCategory}
                />
              )}
              {activeTab === 'graph' && (
                <GraphRiskWorkspace
                  beginnerMode={beginnerMode}
                  selectedSymbol={selectedSymbol}
                />
              )}
              {activeTab === 'priority' && (
                <PriorityEnginesWorkspace
                  beginnerMode={beginnerMode}
                  selectedSymbol={selectedSymbol}
                  riskCategory={riskCategory}
                />
              )}
              {activeTab === 'governance' && (
                <GovernanceWorkspace selectedSymbol={selectedSymbol} />
              )}
            </motion.div>
          </AnimatePresence>
        </main>
      </div>

      {/* Mobile Bottom Liquid Glass Dock */}
      <nav className="fixed bottom-3 left-3 right-3 z-40 flex items-center justify-around rounded-3xl px-2 py-2 lg:hidden liquid-glass">
        {NAV_ITEMS.map((item) => {
          const Icon = item.icon;
          const active = activeTab === item.key;
          return (
            <button
              key={item.key}
              type="button"
              onClick={() => setActiveTab(item.key)}
              className={`flex flex-col items-center gap-0.5 rounded-2xl px-2.5 py-1.5 text-[10px] font-medium ${
                active ? 'bg-sky-400/20 text-sky-200' : 'text-slate-400'
              }`}
            >
              <Icon className="h-4 w-4" />
              <span>{item.short}</span>
            </button>
          );
        })}
      </nav>

      {/* Optional Account Modal */}
      {authOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-4 backdrop-blur-md">
          <div className="liquid-glass w-full max-w-sm rounded-3xl p-6">
            <h2 className="text-lg font-bold text-white">
              {authMode === 'login' ? 'Sign In to LiquidQuant AI' : 'Create Investor Account'}
            </h2>
            <p className="mt-1 text-xs text-slate-300">Save custom watchlists and risk assessments securely.</p>
            {authError && (
              <div className="mt-3 rounded-xl bg-rose-500/20 p-2.5 text-xs text-rose-200">{authError}</div>
            )}
            <form onSubmit={handleAuthSubmit} className="mt-4 space-y-3 text-xs">
              {authMode === 'register' && (
                <input
                  type="text"
                  required
                  placeholder="Full Name"
                  value={fullName}
                  onChange={(e) => setFullName(e.target.value)}
                  className="w-full rounded-xl border border-white/15 bg-white/5 px-3 py-2 text-white"
                />
              )}
              <input
                type="email"
                required
                placeholder="Email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                className="w-full rounded-xl border border-white/15 bg-white/5 px-3 py-2 text-white"
              />
              <input
                type="password"
                required
                minLength={8}
                placeholder="Password (min 8 chars)"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                className="w-full rounded-xl border border-white/15 bg-white/5 px-3 py-2 text-white"
              />
              <div className="flex gap-2">
                <button
                  type="submit"
                  className="flex-1 rounded-xl bg-sky-400 py-2 font-semibold text-slate-950"
                >
                  {authMode === 'login' ? 'Sign In' : 'Register'}
                </button>
                <button
                  type="button"
                  onClick={() => setAuthOpen(false)}
                  className="rounded-xl bg-white/10 px-4 py-2 text-slate-200"
                >
                  Cancel
                </button>
              </div>
            </form>
            <button
              type="button"
              onClick={() => setAuthMode((m) => (m === 'login' ? 'register' : 'login'))}
              className="mt-3 text-xs text-sky-300 hover:underline"
            >
              {authMode === 'login' ? 'Need an account? Register' : 'Already have an account? Sign In'}
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
