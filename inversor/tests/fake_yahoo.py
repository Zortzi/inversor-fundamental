"""Simulador mínimo de yfinance (mismos nombres de filas y formato) para pruebas sin internet."""
import hashlib

import numpy as np
import pandas as pd

SECTORES = ["Technology", "Healthcare", "Financial Services", "Industrials", "Energy", "Consumer Defensive"]
PAISES = [("United States", "USD", "USD"), ("Germany", "EUR", "EUR"), ("United Kingdom", "GBp", "GBP"),
          ("Switzerland", "CHF", "CHF"), ("Japan", "JPY", "JPY"), ("France", "EUR", "EUR")]
FX_EUR = {"USD": 0.85, "EUR": 1.0, "GBP": 1.17, "CHF": 1.06, "JPY": 0.0058}


def _rng(simbolo):
    return np.random.default_rng(int(hashlib.md5(simbolo.encode()).hexdigest()[:8], 16))


class _Hist:
    def __init__(self, v):
        self.v = v

    def __getitem__(self, k):
        return pd.Series([self.v, self.v])


class FakeTicker:
    def __init__(self, simbolo):
        self.s = simbolo
        if simbolo.endswith("=X"):
            par = simbolo[:-2]
            o, d = par[:3], par[3:]
            self._fx = FX_EUR.get(o, 1.0) / FX_EUR.get(d, 1.0)
            return
        r = _rng(simbolo)
        self.r = r
        self.malo = simbolo.startswith("MALO")
        pais, mon, monfin = PAISES[int(r.integers(len(PAISES)))]
        sector = SECTORES[int(r.integers(len(SECTORES)))]
        precio = float(r.uniform(20, 300))
        acciones = float(r.uniform(1e8, 2e9))
        self.info = {
            "currentPrice": precio * (100 if mon == "GBp" else 1), "currency": mon, "financialCurrency": monfin,
            "country": pais, "sector": sector, "industry": "Demo", "longName": f"Empresa demo {simbolo[4:]}",
            "sharesOutstanding": acciones, "recommendationMean": float(r.uniform(1.5, 3.5)),
            "targetMeanPrice": precio * float(r.uniform(0.8, 1.4)) * (100 if mon == "GBp" else 1),
            "numberOfAnalystOpinions": int(r.integers(0, 30)), "dividendYield": 2.0,
        }
        if self.malo:
            self.info = {}
        fechas = [pd.Timestamp(f"{y}-12-31") for y in (2025, 2024, 2023, 2022)]
        ing0 = float(r.uniform(2e9, 5e10))
        crec = float(r.uniform(-0.02, 0.15))
        ing = [ing0 * (1 + crec) ** k for k in (3, 2, 1, 0)]
        margen = float(r.uniform(0.02, 0.3))
        ni = [x * margen for x in ing]
        ebit = [x * margen * 1.4 for x in ing]
        ebitda = [x * margen * 1.8 for x in ing]
        act = [x * float(r.uniform(0.8, 1.6)) for x in ing]
        pat = [a * float(r.uniform(0.2, 0.6)) for a in act]
        deuda = [a * float(r.uniform(0.05, 0.4)) for a in act]
        cfo = [n * 1.3 for n in ni]
        capex = [-c * 0.4 for c in cfo]
        d = lambda v: dict(zip(fechas, v))  # noqa: E731
        self.income_stmt = pd.DataFrame({
            "Total Revenue": d(ing), "Gross Profit": d([x * 0.4 for x in ing]), "EBIT": d(ebit),
            "EBITDA": d(ebitda), "Net Income": d(ni), "Pretax Income": d([n * 1.25 for n in ni]),
            "Tax Provision": d([n * 0.25 for n in ni]), "Interest Expense": d([e * 0.05 for e in ebit]),
            "Diluted EPS": d([n / acciones for n in ni]),
            "Selling General And Administration": d([x * 0.15 for x in ing]),
        }).T
        self.balance_sheet = pd.DataFrame({
            "Total Assets": d(act), "Stockholders Equity": d(pat), "Total Debt": d(deuda),
            "Cash Cash Equivalents And Short Term Investments": d([a * 0.1 for a in act]),
            "Current Assets": d([a * 0.4 for a in act]), "Current Liabilities": d([a * 0.25 for a in act]),
            "Total Liabilities Net Minority Interest": d([a - p for a, p in zip(act, pat)]),
            "Accounts Receivable": d([x * 0.12 for x in ing]), "Net PPE": d([a * 0.3 for a in act]),
            "Long Term Debt": d([x * 0.8 for x in deuda]),
            "Retained Earnings": d([p * 0.6 for p in pat]), "Ordinary Shares Number": d([acciones] * 4),
        }).T
        self.cashflow = pd.DataFrame({
            "Operating Cash Flow": d(cfo), "Capital Expenditure": d(capex),
            "Depreciation And Amortization": d([e - b for e, b in zip(ebitda, ebit)]),
        }).T

    def history(self, period="5d"):
        return pd.DataFrame({"Close": [self._fx, self._fx]})
