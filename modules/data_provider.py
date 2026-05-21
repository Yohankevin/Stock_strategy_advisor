from __future__ import annotations

from dataclasses import dataclass
from datetime import date

import pandas as pd
import requests


@dataclass
class Quote:
    symbol: str
    market_symbol: str
    name: str
    price: float
    pre_close: float
    open: float
    high: float
    low: float
    volume: float
    amount: float
    change: float
    pct_change: float
    turnover: float
    amplitude: float
    pe: float | None
    pb: float | None
    market_cap: float | None
    update_time: str
    source: str


class DataProvider:
    FALLBACK_NAMES = {
        "600519": "贵州茅台",
        "300750": "宁德时代",
        "002594": "比亚迪",
        "601318": "中国平安",
        "600036": "招商银行",
        "000001": "平安银行",
        "300059": "东方财富",
    }

    @staticmethod
    def normalize_symbol(symbol: str) -> str:
        return str(symbol).strip().zfill(6)

    @classmethod
    def to_market_symbol(cls, symbol: str) -> str:
        symbol = cls.normalize_symbol(symbol)
        return ("sh" if symbol.startswith(("5", "6", "9")) else "sz") + symbol

    def fetch_quote(self, symbol: str) -> Quote:
        symbol = self.normalize_symbol(symbol)
        market_symbol = self.to_market_symbol(symbol)
        response = requests.get(
            f"https://qt.gtimg.cn/q={market_symbol}",
            timeout=15,
            headers={"User-Agent": "Mozilla/5.0"},
        )
        response.raise_for_status()
        response.encoding = "gbk"
        text = response.text
        if '"' not in text or "~" not in text:
            raise ValueError("腾讯实时行情返回异常")
        parts = text.split('"', 1)[1].split("~")
        if len(parts) < 50:
            raise ValueError("腾讯实时行情字段不足")
        return Quote(
            symbol=symbol,
            market_symbol=market_symbol,
            name=parts[1],
            price=self._num(parts, 3),
            pre_close=self._num(parts, 4),
            open=self._num(parts, 5),
            volume=self._num(parts, 6),
            high=self._num(parts, 33),
            low=self._num(parts, 34),
            amount=self._num(parts, 37) * 10000,
            change=self._num(parts, 31),
            pct_change=self._num(parts, 32),
            turnover=self._num(parts, 38),
            pe=self._optional(parts, 39),
            amplitude=self._num(parts, 43),
            market_cap=self._optional(parts, 45),
            pb=self._optional(parts, 46),
            update_time=parts[30],
            source="腾讯实时行情",
        )

    def fetch_history(self, symbol: str, start_date, end_date, adjust: str = "qfq") -> pd.DataFrame:
        symbol = self.normalize_symbol(symbol)
        errors = []
        try:
            return self._fetch_tencent_history(symbol, start_date, end_date, adjust)
        except Exception as exc:
            errors.append(f"腾讯历史行情：{exc}")
        try:
            return self._fetch_akshare_history(symbol, start_date, end_date, adjust)
        except Exception as exc:
            errors.append(f"AkShare：{exc}")
        raise RuntimeError("真实历史行情获取失败：" + "；".join(errors))

    def _fetch_tencent_history(self, symbol: str, start_date, end_date, adjust: str) -> pd.DataFrame:
        market_symbol = self.to_market_symbol(symbol)
        fq = "qfq" if adjust == "qfq" else "hfq" if adjust == "hfq" else ""
        fq_suffix = f",{fq}" if fq else ""
        params = {
            "param": f"{market_symbol},day,{pd.to_datetime(start_date).strftime('%Y-%m-%d')},{pd.to_datetime(end_date).strftime('%Y-%m-%d')},900{fq_suffix}"
        }
        response = requests.get(
            "https://web.ifzq.gtimg.cn/appstock/app/fqkline/get",
            params=params,
            timeout=20,
            headers={"User-Agent": "Mozilla/5.0"},
        )
        response.raise_for_status()
        payload = response.json()
        rows = payload.get("data", {}).get(market_symbol, {}).get(f"{fq}day") or payload.get("data", {}).get(market_symbol, {}).get("day")
        if not rows:
            raise ValueError("返回空数据")
        df = pd.DataFrame(rows).iloc[:, :6]
        df.columns = ["date", "open", "close", "high", "low", "volume"]
        df["amount"] = 0.0
        df = self._normalize_history(df)
        df.attrs["source"] = "腾讯历史行情"
        return self._history_only(df)

    def _fetch_akshare_history(self, symbol: str, start_date, end_date, adjust: str) -> pd.DataFrame:
        import akshare as ak

        raw = ak.stock_zh_a_hist(
            symbol=symbol,
            period="daily",
            start_date=pd.to_datetime(start_date).strftime("%Y%m%d"),
            end_date=pd.to_datetime(end_date).strftime("%Y%m%d"),
            adjust=adjust,
        )
        if raw is None or raw.empty:
            raise ValueError("返回空数据")
        df = raw.rename(columns={"日期": "date", "开盘": "open", "最高": "high", "最低": "low", "收盘": "close", "成交量": "volume", "成交额": "amount"})
        df = self._normalize_history(df)
        df.attrs["source"] = "AkShare"
        return self._history_only(df)

    def get_name(self, symbol: str) -> str:
        try:
            return self.fetch_quote(symbol).name
        except Exception:
            return self.FALLBACK_NAMES.get(self.normalize_symbol(symbol), f"代码 {self.normalize_symbol(symbol)}")

    @staticmethod
    def _normalize_history(df: pd.DataFrame) -> pd.DataFrame:
        data = df.copy()
        for col in ["date", "open", "high", "low", "close", "volume", "amount"]:
            if col not in data:
                data[col] = 0.0 if col != "date" else pd.NaT
        data = data[["date", "open", "high", "low", "close", "volume", "amount"]]
        data["date"] = pd.to_datetime(data["date"])
        for col in ["open", "high", "low", "close", "volume", "amount"]:
            data[col] = pd.to_numeric(data[col], errors="coerce")
        data = data.dropna(subset=["date", "close"]).sort_values("date").drop_duplicates("date")
        data["pct_change"] = data["close"].pct_change().fillna(0) * 100
        return data.reset_index(drop=True)

    @staticmethod
    def _history_only(df: pd.DataFrame) -> pd.DataFrame:
        attrs = dict(df.attrs)
        data = df[pd.to_datetime(df["date"]) < pd.Timestamp(date.today()).normalize()].copy()
        data.attrs.update(attrs)
        return data

    @staticmethod
    def _num(parts: list[str], index: int) -> float:
        try:
            return float(parts[index])
        except Exception:
            return 0.0

    @staticmethod
    def _optional(parts: list[str], index: int) -> float | None:
        try:
            value = float(parts[index])
            return value if value != 0 else None
        except Exception:
            return None
