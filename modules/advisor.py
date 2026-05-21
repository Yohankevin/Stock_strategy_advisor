from __future__ import annotations

import numpy as np
import pandas as pd

from config import DISCLAIMER, SCORING_PARAMS, STRATEGY_PARAMS
from modules.features import FeatureEngineer


class StrategyAdvisor:
    def generate(self, symbol: str, name: str, df: pd.DataFrame, quote_price: float, scores: dict, investor_type: str) -> dict:
        if len(df) < 80:
            raise ValueError("历史数据不足，至少需要 80 个交易日。")
        latest, prev = df.iloc[-1], df.iloc[-2]
        price = float(quote_price or latest["close"])
        support = self._support(df)
        resistance = self._resistance(df)
        action = self._action(scores, latest)
        buy = self._buy_plan(price, support, latest)
        sell = self._sell_plan(buy["steady_mid"], resistance, latest)
        stop = self._stop_plan(buy["steady_mid"], support, latest)
        position = self._position(scores, investor_type)
        return {
            "股票代码": symbol,
            "股票名称": name,
            "当前参考价": round(price, 2),
            "建议操作": action,
            "建议买入区间": buy,
            "第一目标价": round(sell["target_1"], 2),
            "第二目标价": round(sell["target_2"], 2),
            "建议卖出区间": sell,
            "止损价": stop,
            "建议仓位": position,
            "信号依据": self._rationale(latest, prev, scores),
            "核心优势": self._strengths(scores),
            "主要雷点": self._weaknesses(scores, latest),
            "风险提示": f"若跌破最终止损价 {stop['最终建议止损价']} 或跌破 MA20，应停止加仓并控制仓位。本结果不承诺收益。",
            "适合投资者类型": self._fit(investor_type, scores["risk"]["score"]),
            "评分": scores,
            "支撑压力": support | resistance,
            "免责声明": DISCLAIMER,
        }

    @staticmethod
    def _support(df: pd.DataFrame) -> dict:
        profile = FeatureEngineer.volume_profile(df)
        dense = float(profile.iloc[0]["price_mid"]) if not profile.empty else float(df.iloc[-1]["close"])
        latest = df.iloc[-1]
        return {
            "20日低点": round(float(df.tail(20)["low"].min()), 2),
            "MA20": round(float(latest["ma20"]), 2),
            "BOLL下轨": round(float(latest["boll_lower"]), 2),
            "成交密集区": round(dense, 2),
        }

    @staticmethod
    def _resistance(df: pd.DataFrame) -> dict:
        latest = df.iloc[-1]
        return {
            "20日高点": round(float(df.tail(20)["high"].max()), 2),
            "60日高点": round(float(df.tail(60)["high"].max()), 2),
            "BOLL上轨": round(float(latest["boll_upper"]), 2),
        }

    def _buy_plan(self, price: float, support: dict, latest: pd.Series) -> dict:
        p = STRATEGY_PARAMS
        ag_low, ag_high = price * (1 - p["aggressive_pullback"][1]), price * (1 - p["aggressive_pullback"][0])
        st_low, st_high = price * (1 - p["steady_pullback"][1]), price * (1 - p["steady_pullback"][0])
        support_avg = np.mean([support["20日低点"], support["MA20"], support["BOLL下轨"], support["成交密集区"]])
        pull_low, pull_high = min(st_low, support_avg * 0.99), max(st_high, support_avg * 1.01)
        return {
            "激进买入价": f"{ag_low:.2f}-{ag_high:.2f}",
            "稳健买入价": f"{st_low:.2f}-{st_high:.2f}",
            "回调买入价": f"{pull_low:.2f}-{pull_high:.2f}",
            "不建议追高价位": round(max(price * 1.03, float(latest["boll_upper"])), 2),
            "依据": "结合当前价回调、MA20、20日低点、BOLL下轨和成交密集区。",
            "steady_mid": (st_low + st_high) / 2,
        }

    @staticmethod
    def _sell_plan(buy_price: float, resistance: dict, latest: pd.Series) -> dict:
        t1 = buy_price * (1 + STRATEGY_PARAMS["target_1"])
        t2 = buy_price * (1 + STRATEGY_PARAMS["target_2"])
        pressure = np.mean([resistance["20日高点"], resistance["60日高点"], resistance["BOLL上轨"]])
        return {
            "第一目标价": round(t1, 2),
            "第二目标价": round(t2, 2),
            "压力位卖出价": f"{min(t1, pressure):.2f}-{max(t2, pressure):.2f}",
            "止盈价": round(max(t1, pressure * 0.98), 2),
            "移动止盈价": round(max(t1 * 0.96, buy_price * 1.04), 2),
            "依据": "结合20/60日高点、BOLL上轨、8%/15%目标价和移动止盈。",
            "target_1": t1,
            "target_2": t2,
        }

    @staticmethod
    def _stop_plan(buy_price: float, support: dict, latest: pd.Series) -> dict:
        vol = float(latest["volatility_20d"] or 0)
        ratio = STRATEGY_PARAMS["high_vol_stop_loss"] if vol > 0.35 else STRATEGY_PARAMS["low_vol_stop_loss"] if vol < 0.18 else STRATEGY_PARAMS["fixed_stop_loss"]
        fixed = buy_price * (1 - ratio)
        technical = min(support["MA20"], support["20日低点"], support["BOLL下轨"])
        atr_stop = buy_price - STRATEGY_PARAMS["atr_multiplier"] * float(latest["atr"])
        final = max(min(fixed, technical), atr_stop)
        return {
            "固定止损价": round(fixed, 2),
            "技术止损价": round(technical, 2),
            "波动率止损价": round(atr_stop, 2),
            "最终建议止损价": round(final, 2),
            "最大可承受亏损比例": f"{ratio:.0%}",
            "依据": "综合固定比例、关键技术位和2倍ATR。",
        }

    @staticmethod
    def _action(scores: dict, latest: pd.Series) -> str:
        total, risk = scores["total"]["score"], scores["risk"]["score"]
        if latest["close"] < latest["ma20"] and latest["macd"] < latest["macd_signal"]:
            return "止损 / 卖出" if risk >= SCORING_PARAMS["risk_medium"] else "卖出"
        if risk >= SCORING_PARAMS["risk_high"]:
            return "观望"
        if total >= SCORING_PARAMS["buy_score"]:
            return "买入"
        if total >= SCORING_PARAMS["cautious_score"]:
            return "谨慎买入 / 等待回调"
        if total >= SCORING_PARAMS["hold_score"]:
            return "持有"
        return "观望"

    @staticmethod
    def _position(scores: dict, investor_type: str) -> str:
        total, risk = scores["total"]["score"], scores["risk"]["score"]
        if risk >= SCORING_PARAMS["risk_high"]:
            return "10%以内"
        if total >= 82 and risk < SCORING_PARAMS["risk_medium"]:
            return "30%-50%" if investor_type != "稳健型" else "20%-30%"
        if total >= 70:
            return "20%-30%"
        return "10%-20%"

    @staticmethod
    def _rationale(latest: pd.Series, prev: pd.Series, scores: dict) -> str:
        return f"综合评分 {scores['total']['score']}，风险评分 {scores['risk']['score']}。MA5 {'高于' if latest['ma5'] > latest['ma20'] else '低于'} MA20，MACD {'多头' if latest['macd'] > latest['macd_signal'] else '空头'}，RSI {latest['rsi']:.1f}。"

    @staticmethod
    def _strengths(scores: dict) -> str:
        items = [k for k, label in [("technical", "技术结构"), ("volume_price", "量价结构"), ("chip", "筹码结构"), ("fundamental", "基本面"), ("policy", "政策环境"), ("sentiment", "媒体情绪")] if scores[k]["score"] >= 70 for k in [k]]
        labels = {"technical": "技术结构较好", "volume_price": "量价配合较好", "chip": "筹码压力较小", "fundamental": "估值/稳定性较好", "policy": "政策环境较友好", "sentiment": "舆情偏正面"}
        return "、".join(labels[i] for i in items) or "暂无明显高确定性优势"

    @staticmethod
    def _weaknesses(scores: dict, latest: pd.Series) -> str:
        risks = []
        if scores["risk"]["score"] >= 60:
            risks.append("综合风险偏高")
        if scores["chip"]["score"] < 55:
            risks.append("上方筹码压力或密集区位置不理想")
        if scores["volume_price"]["score"] < 55:
            risks.append("量价结构未确认")
        if latest["rsi"] > 70:
            risks.append("RSI偏热")
        return "、".join(risks) or "仍需关注市场系统性波动"

    @staticmethod
    def _fit(investor_type: str, risk_score: float) -> str:
        if risk_score >= SCORING_PARAMS["risk_high"]:
            return "仅适合高风险承受能力且能严格止损的投资者；稳健型投资者建议观望。"
        return f"较适合{investor_type}投资者按仓位和止损规则执行。"
