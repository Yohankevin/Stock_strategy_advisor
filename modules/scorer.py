from __future__ import annotations

import pandas as pd

from config import SCORING_PARAMS
from modules.data_provider import Quote
from modules.features import FeatureEngineer


class DeepScorer:
    def score(self, symbol: str, name: str, df: pd.DataFrame, quote: Quote | None) -> dict:
        profile = FeatureEngineer.volume_profile(df)
        scores = {
            "technical": self._technical(df),
            "volume_price": self._volume_price(df),
            "chip": self._chip(df, profile),
            "fundamental": self._fundamental(df, quote),
            "policy": self._policy(symbol, name),
            "sentiment": self._sentiment(symbol, df),
            "risk": self._risk(df, quote),
        }
        weights = SCORING_PARAMS["weights"]
        total = (
            scores["technical"]["score"] * weights["technical"]
            + scores["volume_price"]["score"] * weights["volume_price"]
            + scores["chip"]["score"] * weights["chip"]
            + scores["fundamental"]["score"] * weights["fundamental"]
            + scores["policy"]["score"] * weights["policy"]
            + scores["sentiment"]["score"] * weights["sentiment"]
            + (100 - scores["risk"]["score"]) * weights["risk_inverse"]
        )
        scores["total"] = {"score": round(float(total), 1), "basis": "按技术、量价、筹码、基本面、政策、情绪和风险加权计算。"}
        scores["volume_profile"] = profile
        return scores

    @staticmethod
    def _technical(df: pd.DataFrame) -> dict:
        latest, prev = df.iloc[-1], df.iloc[-2]
        score, basis = 50, []
        if latest["close"] > latest["ma5"] > latest["ma20"] > latest["ma60"]:
            score += 22; basis.append("价格站上 MA5/MA20/MA60，均线多头排列")
        elif latest["close"] > latest["ma20"]:
            score += 10; basis.append("价格位于 MA20 上方")
        else:
            score -= 10; basis.append("价格低于 MA20")
        if prev["macd"] <= prev["macd_signal"] and latest["macd"] > latest["macd_signal"]:
            score += 12; basis.append("MACD 金叉")
        elif latest["macd"] > latest["macd_signal"]:
            score += 6; basis.append("MACD 多头区间")
        else:
            score -= 6; basis.append("MACD 空头区间")
        if latest["rsi"] > 75:
            score -= 12; basis.append(f"RSI {latest['rsi']:.1f} 偏热")
        elif latest["rsi"] < 35:
            score += 6; basis.append(f"RSI {latest['rsi']:.1f} 偏冷")
        return {"score": clip(score), "basis": "；".join(basis)}

    @staticmethod
    def _volume_price(df: pd.DataFrame) -> dict:
        latest = df.iloc[-1]
        score, basis = 50, []
        vol_ratio = safe(latest["volume"]) / max(safe(latest["vol_ma20"]), 1)
        if latest["return_5d"] > 0 and vol_ratio > 1.2:
            score += 16; basis.append(f"近 5 日上涨且量能为 20 日均量 {vol_ratio:.2f} 倍")
        elif latest["return_5d"] < 0 and vol_ratio > 1.2:
            score -= 14; basis.append(f"近 5 日下跌且放量，量能为 20 日均量 {vol_ratio:.2f} 倍")
        if latest["obv"] > df["obv"].rolling(20).mean().iloc[-1]:
            score += 8; basis.append("OBV 高于 20 日均值，资金累积迹象较好")
        else:
            score -= 5; basis.append("OBV 未站上 20 日均值")
        if latest["mfi"] > 80:
            score -= 8; basis.append(f"MFI {latest['mfi']:.1f} 偏热")
        elif latest["mfi"] > 55:
            score += 6; basis.append(f"MFI {latest['mfi']:.1f} 资金流偏正")
        return {"score": clip(score), "basis": "；".join(basis)}

    @staticmethod
    def _chip(df: pd.DataFrame, profile: pd.DataFrame) -> dict:
        latest = df.iloc[-1]
        price = latest["close"]
        score, basis = 50, []
        dense_price = float(profile.iloc[0]["price_mid"]) if not profile.empty else price
        distance = (price - dense_price) / price if price else 0
        above_share = profile[profile["price_mid"] > price]["volume_share"].sum() if not profile.empty else 0
        below_share = profile[profile["price_mid"] <= price]["volume_share"].sum() if not profile.empty else 0
        if abs(distance) < 0.04:
            score += 8; basis.append(f"当前价接近近 120 日成交密集区 {dense_price:.2f}")
        if below_share > 0.62:
            score += 14; basis.append(f"价格下方筹码占比约 {below_share:.0%}，潜在承接较强")
        if above_share > 0.45:
            score -= 12; basis.append(f"价格上方套牢/压力筹码占比约 {above_share:.0%}")
        if price > df["high"].tail(60).max() * 0.97:
            score -= 6; basis.append("接近 60 日高位，筹码获利兑现压力上升")
        return {"score": clip(score), "basis": "；".join(basis)}

    @staticmethod
    def _fundamental(df: pd.DataFrame, quote: Quote | None) -> dict:
        score, basis = 60, []
        if quote and quote.pe:
            if 0 < quote.pe <= 20:
                score += 12; basis.append(f"PE {quote.pe:.2f} 相对温和")
            elif quote.pe > 60:
                score -= 12; basis.append(f"PE {quote.pe:.2f} 偏高")
        else:
            basis.append("PE 缺失，估值项中性")
        if quote and quote.pb:
            if 0 < quote.pb <= 2:
                score += 8; basis.append(f"PB {quote.pb:.2f} 较低")
            elif quote.pb > 6:
                score -= 8; basis.append(f"PB {quote.pb:.2f} 偏高")
        if quote and quote.market_cap and quote.market_cap >= 1000:
            score += 6; basis.append("总市值较大，稳定性加分")
        if df.iloc[-1]["return_20d"] < -0.12:
            score -= 5; basis.append("近 20 日表现偏弱")
        return {"score": clip(score), "basis": "；".join(basis)}

    def _policy(self, symbol: str, name: str) -> dict:
        fallback = self._policy_fallback(symbol, name)
        titles = self._policy_news_titles(symbol, name)
        if not titles:
            return fallback

        support_terms = ["政策", "支持", "鼓励", "促进", "推动", "加快", "发展", "创新", "补贴", "规划", "改革", "扩内需", "提振"]
        risk_terms = ["监管", "整治", "限制", "禁止", "处罚", "风险", "规范", "调查", "压降", "收紧", "问询"]
        industry_terms = self._industry_terms(name)
        text = " ".join(titles)
        support_hits = sum(text.count(term) for term in support_terms)
        risk_hits = sum(text.count(term) for term in risk_terms)
        industry_hits = sum(text.count(term) for term in industry_terms)
        score = 58 + min(support_hits * 2.2, 22) + min(industry_hits * 1.6, 12) - min(risk_hits * 2.6, 24)
        basis = (
            f"政策评分来自新浪财经/东方财富等媒体报道标题代理；抓取标题 {len(titles)} 条；"
            f"政策支持词 {support_hits} 次，行业相关词 {industry_hits} 次，监管/风险词 {risk_hits} 次；"
            f"代表标题：" + "；".join(titles[:3])
        )
        return {"score": clip(score), "basis": basis}

    @staticmethod
    def _policy_news_titles(symbol: str, name: str) -> list[str]:
        try:
            import akshare as ak

            news = ak.stock_news_em(symbol=symbol)
            if news is None or news.empty:
                return []
            title_col = next((c for c in news.columns if "标题" in str(c) or str(c).lower() == "title"), None)
            if not title_col:
                return []
            titles = news[title_col].dropna().astype(str).head(50).tolist()
            policy_related = [
                title
                for title in titles
                if any(word in title for word in ["政策", "国务院", "发改委", "工信部", "证监会", "央行", "财政部", "监管", "规划", "改革", "支持"])
                or any(word in title for word in DeepScorer._industry_terms(name))
            ]
            return policy_related or titles[:20]
        except Exception:
            return []

    @staticmethod
    def _policy_fallback(symbol: str, name: str) -> dict:
        score, basis = 62, ["未获取到足够政策媒体报道，按板块属性近似"]
        if symbol.startswith("688"):
            score += 6; basis.append("科创板属性")
        if symbol.startswith("300"):
            score += 3; basis.append("创业板属性")
        if any(k in name for k in ["新能源", "电池", "芯片", "软件", "通信", "医药", "机器人"]):
            score += 10; basis.append("命中政策支持方向关键词")
        if any(k in name for k in ["银行", "地产", "证券", "保险", "白酒"]):
            score -= 4; basis.append("命中强监管或周期敏感方向关键词")
        return {"score": clip(score), "basis": "；".join(basis)}

    @staticmethod
    def _industry_terms(name: str) -> list[str]:
        mapping = {
            "科技": ["科技", "芯片", "半导体", "软件", "人工智能", "通信", "机器人", "算力", "数据"],
            "新能源": ["新能源", "电池", "光伏", "风电", "储能", "电力", "能源"],
            "汽车": ["汽车", "整车", "零部件", "智能驾驶", "新能源汽车"],
            "金融": ["银行", "证券", "保险", "金融", "信托", "期货"],
            "医药": ["医药", "医疗", "生物", "疫苗", "医院", "健康"],
            "消费": ["白酒", "食品", "饮料", "消费", "零售", "旅游"],
            "地产": ["地产", "房地产", "建筑", "建材", "水泥"],
        }
        terms = []
        for key, values in mapping.items():
            if key in name or any(value in name for value in values):
                terms.extend(values)
        return terms or ["经济", "产业", "市场", "行业"]

    @staticmethod
    def _sentiment(symbol: str, df: pd.DataFrame) -> dict:
        try:
            import akshare as ak
            news = ak.stock_news_em(symbol=symbol)
            title_col = next((c for c in news.columns if "标题" in str(c) or str(c).lower() == "title"), None)
            titles = news[title_col].astype(str).head(30).tolist() if title_col else []
        except Exception:
            titles = []
        pos_words = ["增长", "突破", "回购", "增持", "盈利", "合作", "上调", "改善"]
        neg_words = ["亏损", "减持", "处罚", "调查", "下滑", "诉讼", "风险", "下调"]
        if titles:
            text = " ".join(titles)
            pos, neg = sum(text.count(w) for w in pos_words), sum(text.count(w) for w in neg_words)
            return {"score": clip(55 + min(pos * 4, 20) - min(neg * 5, 25)), "basis": f"新闻标题正面词 {pos} 次，负面词 {neg} 次"}
        latest = df.iloc[-1]
        proxy = 55 + safe(latest["return_5d"]) * 100
        return {"score": clip(proxy), "basis": "新闻不可用，使用近 5 日价格表现做代理"}

    @staticmethod
    def _risk(df: pd.DataFrame, quote: Quote | None) -> dict:
        latest = df.iloc[-1]
        score, basis = 30, []
        vol = safe(latest["volatility_20d"])
        drawdown = safe((df["close"] / df["close"].cummax() - 1).tail(120).min())
        if vol > 0.45:
            score += 30; basis.append(f"20 日年化波动率 {vol:.2%} 很高")
        elif vol > 0.30:
            score += 18; basis.append(f"20 日年化波动率 {vol:.2%} 偏高")
        if drawdown < -0.25:
            score += 18; basis.append(f"近 120 日最大回撤 {drawdown:.2%} 较大")
        elif drawdown < -0.15:
            score += 10; basis.append(f"近 120 日最大回撤 {drawdown:.2%} 中等")
        if latest["close"] < latest["ma20"]:
            score += 10; basis.append("收盘价低于 MA20")
        if latest["rsi"] > 75:
            score += 12; basis.append(f"RSI {latest['rsi']:.1f} 过热")
        if quote and quote.turnover > 12:
            score += 8; basis.append(f"换手率 {quote.turnover:.2f}% 偏高")
        return {"score": clip(score), "basis": "；".join(basis) or "未触发主要风险阈值"}


def safe(value) -> float:
    try:
        if pd.isna(value):
            return 0.0
        return float(value)
    except Exception:
        return 0.0


def clip(value: float) -> float:
    return round(float(min(max(value, 0), 100)), 1)
