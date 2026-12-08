# ReceiptBooks AI — Evaluation Report

> **Simulated LLM Notice:** All LLM metrics in offline mode are produced with a simulated deterministic MockProvider (SEED=42), not live model performance.

## 1. Ablation Comparison (10% Injected Error Rate)

| Mode | Posting Correctness | Ledger Error Rate | Auto-Post Rate | Review Rate |
|------|---------------------|-------------------|----------------|-------------|
| RULES_ONLY | 100.0% | 0.0% | 100.0% | 0.0% |
| LLM_ONLY | 87.5% | 12.5% | 100.0% | 0.0% |
| HYBRID | 100.0% | 0.0% | 93.75% | 6.25% |

## 2. Error-Rate Sweep (Simulated LLM)

| Mode | Error Rate | Ledger Error Rate | Auto-Post Rate |
|------|------------|-------------------|----------------|
| LLM_ONLY | 0% | 0.0% | 100.0% |
| HYBRID | 0% | 0.0% | 100.0% |
| LLM_ONLY | 5% | 6.25% | 100.0% |
| HYBRID | 5% | 0.0% | 96.25% |
| LLM_ONLY | 10% | 12.5% | 100.0% |
| HYBRID | 10% | 0.0% | 93.75% |
| LLM_ONLY | 20% | 22.5% | 100.0% |
| HYBRID | 20% | 0.0% | 81.25% |

## 3. Analytics & Ask Your Books
- **Ask Your Books (30-Q Benchmark):** 29/30 (96.67%), Traceability: 100.0%
- **Forecast 30-day Backtest:** Model MAPE 66.34% vs Naive 112.39%
- **Anomaly Detection:** 18 flagged (Precision 100.0%, Recall 75.0%, F1 85.71%)
- **Estimated Month-Close Time:** Manual 376.7 min vs Hybrid 2.8 min (134.5x faster)