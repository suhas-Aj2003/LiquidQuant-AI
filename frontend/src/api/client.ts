const API_BASE = (import.meta.env.VITE_API_BASE_URL as string | undefined) || '/api/v1';

export function getWsUrl(symbols: string): string {
  const envWs = import.meta.env.VITE_WS_BASE_URL as string | undefined;
  if (envWs) {
    return `${envWs.replace(/\/$/, '')}/market?symbols=${encodeURIComponent(symbols)}`;
  }
  const proto = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
  return `${proto}//${window.location.host}/ws/market?symbols=${encodeURIComponent(symbols)}`;
}

function getToken(): string | null {
  try {
    return localStorage.getItem('lq_token');
  } catch {
    return null;
  }
}

export function setToken(token: string | null) {
  try {
    if (token) localStorage.setItem('lq_token', token);
    else localStorage.removeItem('lq_token');
  } catch {
    // ignore storage restrictions
  }
}

async function request<T>(path: string, options: RequestInit = {}): Promise<T> {
  const token = getToken();
  const headers: Record<string, string> = {
    'Content-Type': 'application/json',
    ...(options.headers as Record<string, string> | undefined),
  };
  if (token) {
    headers.Authorization = `Bearer ${token}`;
  }

  const res = await fetch(`${API_BASE}${path}`, { ...options, headers });
  const text = await res.text();
  let data: any = {};
  try {
    data = text ? JSON.parse(text) : {};
  } catch {
    data = { detail: text };
  }
  if (!res.ok) {
    throw new Error(data.detail || `Request failed with status ${res.status}`);
  }
  return data as T;
}

export const api = {
  health: () => request<any>('/health'),
  register: (body: { email: string; full_name: string; password: string }) =>
    request<any>('/auth/register', { method: 'POST', body: JSON.stringify(body) }),
  login: (body: { email: string; password: string }) =>
    request<any>('/auth/login', { method: 'POST', body: JSON.stringify(body) }),
  me: () => request<any>('/auth/me'),

  getWatchlist: () => request<any>('/watchlist'),
  addWatchlist: (symbol: string) =>
    request<any>('/watchlist', { method: 'POST', body: JSON.stringify({ symbol }) }),
  removeWatchlist: (symbol: string) =>
    request<any>(`/watchlist/${encodeURIComponent(symbol)}`, { method: 'DELETE' }),

  listInstruments: (q = '', exchange = '') =>
    request<any>(`/market/instruments?q=${encodeURIComponent(q)}&exchange=${encodeURIComponent(exchange)}`),
  marketOverview: () => request<any>('/market/overview'),
  quote: (symbol: string) => request<any>(`/market/quote/${encodeURIComponent(symbol)}`),
  history: (symbol: string, period = '1y', forceRefresh = false) =>
    request<any>(`/market/history/${encodeURIComponent(symbol)}?period=${period}&force_refresh=${forceRefresh}`),
  indicators: (symbol: string) => request<any>(`/market/indicators/${encodeURIComponent(symbol)}`),
  forecast: (symbol: string, horizonDays = 5) =>
    request<any>(`/market/forecast/${encodeURIComponent(symbol)}?horizon_days=${horizonDays}`),
  modelPerformance: () => request<any>('/market/models/performance'),
  news: (symbol: string) => request<any>(`/market/news/${encodeURIComponent(symbol)}`),

  assessRisk: (body: any) => request<any>('/portfolio/risk-profile', { method: 'POST', body: JSON.stringify(body) }),
  constructPortfolio: (body: any) => request<any>('/portfolio/construct', { method: 'POST', body: JSON.stringify(body) }),
  optimizePortfolio: (body: any) => request<any>('/portfolio/optimize', { method: 'POST', body: JSON.stringify(body) }),
  getVirtualPortfolio: () => request<any>('/portfolio/virtual'),
  placeVirtualOrder: (body: any) => request<any>('/portfolio/virtual/order', { method: 'POST', body: JSON.stringify(body) }),
  resetVirtualPortfolio: (initial_capital = 1000000) =>
    request<any>('/portfolio/virtual/reset', { method: 'POST', body: JSON.stringify({ initial_capital }) }),

  dependencyNetwork: (windowDays = 90) => request<any>(`/risk/dependency-network?window_days=${windowDays}`),
  marketRegime: () => request<any>('/risk/market-regime'),
  regimeControls: () => request<any>('/risk/regime-controls'),
  shockPropagation: (body: any) => request<any>('/risk/shock-propagation', { method: 'POST', body: JSON.stringify(body) }),
  stressTest: (body: any) => request<any>('/risk/stress-test', { method: 'POST', body: JSON.stringify(body) }),

  provenance: () => request<any>('/governance/provenance'),
  auditLogs: () => request<any>('/governance/audit-logs'),
  recalibrate: (symbol: string) => request<any>('/governance/recalibrate', { method: 'POST', body: JSON.stringify({ symbol }) }),
  featureStatus: () => request<any>('/governance/feature-status'),

  edgeReweighting: (body: any) => request<any>('/priority/edge-reweighting', { method: 'POST', body: JSON.stringify(body) }),
  conformalShock: (body: any) => request<any>('/priority/conformal-shock', { method: 'POST', body: JSON.stringify(body) }),
  behavioralSim: (body: any) => request<any>('/priority/behavioral-sim', { method: 'POST', body: JSON.stringify(body) }),
  propagationDelay: (sourceSymbol: string) =>
    request<any>(`/priority/propagation-delay?source_symbol=${encodeURIComponent(sourceSymbol)}`),
  graphArbitration: (symbol: string) =>
    request<any>(`/priority/graph-arbitration?symbol=${encodeURIComponent(symbol)}`),
  actionRanking: (body: any) => request<any>('/priority/action-ranking', { method: 'POST', body: JSON.stringify(body) }),
};
