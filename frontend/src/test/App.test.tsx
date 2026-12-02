import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import App from '../App';

describe('LiquidQuant AI Dashboard', () => {
  beforeEach(() => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue({
        ok: true,
        text: async () =>
          JSON.stringify({
            instruments: [],
            items: [],
            benchmarks: [],
            top_stocks: [],
            bars: [],
            models: [],
            articles: [],
            market_status: { is_open: false, message: 'Closed' },
            summary: { beginner_summary: 'Neutral', rsi_signal: 'Balanced', trend_signal: 'Sideways' },
            indicators: {},
            series: [],
            prediction_band: { lower_bound: 100, upper_bound: 110 },
            ensemble_predicted_price: 105,
            ensemble_return_pct: 1.2,
            confidence_score: 70,
            horizon_days: 5,
            weighted_score: 0.1,
            overall_sentiment: 'neutral',
            holdings: [],
            transactions: [],
            total_portfolio_value: 1000000,
            cash_balance: 1000000,
            unrealized_pnl: 0,
            realized_pnl: 0,
            allocations: [],
            efficient_frontier: [],
            modifications: [],
            updated_edges: [],
            rankings: [],
            simulation_assumptions: { market_regime: 'Sideways', conformal_gate: 'Action allowed', estimated_slippage_bps: 6 },
            estimates: [],
            active_layers: [],
            conflicting_signals: [],
          }),
      }),
    );
  });

  it('renders LiquidQuant AI shell, navigation tabs, and Beginner Guide toggle', async () => {
    render(<App />);
    await waitFor(() => expect(screen.getByText('LiquidQuant AI')).toBeInTheDocument());
    expect(screen.getByText('Priority Engines (17–22)')).toBeInTheDocument();
    const toggle = screen.getByText(/Beginner Guide: ON/i);
    fireEvent.click(toggle);
    expect(screen.getByText(/Beginner Guide: OFF/i)).toBeInTheDocument();
  });

  it('switches cleanly to Priority Engines (17-22) workspace', async () => {
    render(<App />);
    const btn = screen.getByText('Priority Engines (17–22)');
    fireEvent.click(btn);
    await waitFor(() => expect(screen.getByText(/Simulation-in-the-Loop Action Ranking/i)).toBeInTheDocument());
  });
});
