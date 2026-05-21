from __future__ import annotations

import numpy as np
import pandas as pd


class FeatureEngineer:
    def enrich(self, df: pd.DataFrame) -> pd.DataFrame:
        data = df.copy().sort_values("date")
        data["ma5"] = data["close"].rolling(5).mean()
        data["ma20"] = data["close"].rolling(20).mean()
        data["ma60"] = data["close"].rolling(60).mean()
        data["vol_ma5"] = data["volume"].rolling(5).mean()
        data["vol_ma20"] = data["volume"].rolling(20).mean()
        data["rsi"] = self._rsi(data["close"], 14)
        fast = data["close"].ewm(span=12, adjust=False).mean()
        slow = data["close"].ewm(span=26, adjust=False).mean()
        data["macd"] = fast - slow
        data["macd_signal"] = data["macd"].ewm(span=9, adjust=False).mean()
        data["macd_hist"] = data["macd"] - data["macd_signal"]
        data["boll_mid"] = data["close"].rolling(20).mean()
        std = data["close"].rolling(20).std()
        data["boll_upper"] = data["boll_mid"] + 2 * std
        data["boll_lower"] = data["boll_mid"] - 2 * std
        tr = pd.concat(
            [
                data["high"] - data["low"],
                (data["high"] - data["close"].shift()).abs(),
                (data["low"] - data["close"].shift()).abs(),
            ],
            axis=1,
        ).max(axis=1)
        data["atr"] = tr.rolling(14).mean()
        data["volatility_20d"] = data["close"].pct_change().rolling(20).std() * np.sqrt(252)
        data["return_5d"] = data["close"].pct_change(5)
        data["return_20d"] = data["close"].pct_change(20)
        data["obv"] = (np.sign(data["close"].diff()).fillna(0) * data["volume"]).cumsum()
        typical = (data["high"] + data["low"] + data["close"]) / 3
        money_flow = typical * data["volume"]
        pos_flow = money_flow.where(typical > typical.shift(), 0).rolling(14).sum()
        neg_flow = money_flow.where(typical < typical.shift(), 0).rolling(14).sum()
        data["mfi"] = 100 - 100 / (1 + pos_flow / neg_flow.replace(0, np.nan))
        return data.reset_index(drop=True)

    @staticmethod
    def volume_profile(df: pd.DataFrame, bins: int = 12) -> pd.DataFrame:
        recent = df.tail(120).copy()
        cats = pd.cut(recent["close"], bins=bins)
        profile = recent.groupby(cats, observed=False)["volume"].sum().reset_index()
        profile["price_mid"] = profile["close"].apply(lambda x: float(x.mid)).astype(float)
        profile = profile.rename(columns={"volume": "volume_sum"})
        profile["volume_share"] = profile["volume_sum"] / profile["volume_sum"].sum()
        return profile[["price_mid", "volume_sum", "volume_share"]].sort_values("volume_sum", ascending=False)

    @staticmethod
    def _rsi(close: pd.Series, period: int) -> pd.Series:
        delta = close.diff()
        gain = delta.clip(lower=0).rolling(period).mean()
        loss = (-delta.clip(upper=0)).rolling(period).mean()
        return 100 - 100 / (1 + gain / loss.replace(0, np.nan))
