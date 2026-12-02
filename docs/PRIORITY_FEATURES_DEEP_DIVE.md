# Six Highest-Priority Features (17–22) — Technical & Mathematical Reference

## Feature 17: Error-Attributed Edge Re-Weighting
- **Module:** `backend/app/services/edge_reweighting.py`
- **API:** `POST /api/v1/priority/edge-reweighting`
- **DB Table:** `edge_weight_history`, `dependency_graphs`
- **Approach:** Evaluates recent $T$-day aligned return residuals $e_t = (w_{uv} \cdot s \cdot r_{u,t}) - r_{v,t}$ across each dependency edge $(u \to v)$. Computes the variance-normalized MSE gradient $\frac{\partial \mathcal{L}}{\partial w_{uv}} = \frac{\mathbb{E}[e_t \cdot s \cdot r_{u,t}]}{\max(\text{Var}(r_u), 10^{-5})}$ and applies a bounded update clamped to $|\Delta w| \le 0.12$ per step and $[0.05, 0.95]$ total range so valid relationships remain stable.
- **Limitations:** Attribution assumes linear spillover between daily returns and requires at least 15 aligned recent trading days.

## Feature 18: Conformal Shock-Loss Bands with Gated Actions
- **Module:** `backend/app/services/conformal_shock.py`
- **API:** `POST /api/v1/priority/conformal-shock`
- **DB Table:** `conformal_intervals`
- **Approach:** Split-conformal calibration over historical 5-day returns and volatility-conditioned point expectations. Non-conformity scores $s_i = |y_i - \hat{y}_i|$ yield the finite-sample quantile $q_{1-\alpha}$ at index $\lceil (n+1)(1-\alpha) \rceil / n$, validated empirically on a 30% chronological holdout slice. Gated action logic assigns `Action allowed`, `Action restricted`, `Action blocked`, or `Further analysis required` based on interval width, worst-case tail bound, active market regime, and data integrity flags.
- **Limitations:** Finite-sample conformal guarantees rely on approximate exchangeability and do not guarantee protection against unprecedented black-swan regime breaks.

## Feature 19: Behavioral Reaction Simulation with Capitulation Threshold
- **Module:** `backend/app/services/behavioral_sim.py`
- **API:** `POST /api/v1/priority/behavioral-sim`
- **DB Table:** `behavioral_simulations`
- **Approach:** Models hypothetical investor stress using prospect-theory loss aversion multipliers ($\lambda \in [1.45, 2.6]$ by investor risk category), concave drawdown pain $(L^{0.88} \cdot \lambda \cdot 1.35)$, excess volatility anxiety, and logarithmic stress-duration fatigue $\ln(1 + d) \cdot 4.5$, compared against a profile-calibrated capitulation threshold.
- **Limitations:** Outputs are strictly **simulated behavioral estimates** based on theoretical parameters, never observations of real users or guaranteed human reactions.

## Feature 20: Learned Propagation-Delay Windows
- **Module:** `backend/app/services/propagation_delay.py`
- **API:** `GET /api/v1/priority/propagation-delay`
- **DB Table:** `propagation_delay_estimates`
- **Approach:** Estimates empirical cross-correlation functions (CCF) over lags $k \in [0, 10]$ trading days conditioned on the active market volatility regime. Uses Fisher standard error $1.96 / \sqrt{N}$ to reject statistically insignificant lags and explicitly marks `evidence_sufficient = False` (returning `None` windows) whenever sample size $< 35$ or no lag passes significance.
- **Limitations:** Daily closing bars cannot resolve intraday (minute-level) contagion; insufficient-evidence pairs intentionally report unavailable estimates rather than dummy numbers.

## Feature 21: Error-Driven Multi-Layer Graph Arbitration
- **Module:** `backend/app/services/graph_arbitration.py`
- **API:** `GET /api/v1/priority/graph-arbitration`
- **DB Table:** `graph_arbitration_results`
- **Approach:** Integrates 5 distinct risk layers—(1) Asset Dependency Graph, (2) Market-Regime Graph, (3) Shock-Propagation Graph, (4) Risk-Exposure Graph, and (5) Prediction-Error Graph—normalizes each to $[0, 100]$, explicitly detects and lists pairwise cross-layer conflicts ($\Delta \ge 25$ and differing risk buckets), and resolves the final arbitrated decision via reliability-weighted averaging.
- **Limitations:** Layer reliabilities depend on recent forecast error variance and historical sample coverage.

## Feature 22: Simulation-in-the-Loop Action Ranking with Friction
- **Module:** `POST /api/v1/priority/action-ranking` (`backend/app/services/action_ranking.py`)
- **DB Table:** `action_rankings`
- **Approach:** Simulates 6 portfolio actions (`Hold`, `Reduce exposure`, `Increase diversification`, `Rebalance`, `Avoid additional exposure`, `Review a risky position`) before ranking. Incorporates Indian equity delivery transaction friction (12 bps base), liquidity-aware slippage scaled by order participation vs 20-day average turnover and volatility, investor risk tolerance, active market regime policy multipliers, graph shock risk, and conformal gate status.
- **Limitations:** Slippage and transaction cost estimates are analytical approximations; the system never executes real brokerage trades.
