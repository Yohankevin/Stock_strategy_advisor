APP_TITLE = "AI Stock Strategy Advisor"
DEFAULT_SYMBOL = "600519"
DEFAULT_LOOKBACK_DAYS = 360
REFRESH_SECONDS = 60

DISCLAIMER = "本系统仅用于股票研究、量化学习和模拟决策，不构成任何投资建议。所有评分和价格区间均基于公开数据、历史行情和模型规则自动计算，历史表现不代表未来收益，用户应独立判断并自行承担风险。"

DATA_PARAMS = {
    "history_days": 900,
    "request_timeout": 18,
}

SCORING_PARAMS = {
    "weights": {
        "technical": 0.23,
        "volume_price": 0.18,
        "chip": 0.14,
        "fundamental": 0.15,
        "policy": 0.10,
        "sentiment": 0.08,
        "risk_inverse": 0.12,
    },
    "risk_high": 72,
    "risk_medium": 52,
    "buy_score": 80,
    "cautious_score": 70,
    "hold_score": 60,
}

STRATEGY_PARAMS = {
    "atr_period": 14,
    "atr_multiplier": 2.0,
    "fixed_stop_loss": 0.08,
    "low_vol_stop_loss": 0.06,
    "high_vol_stop_loss": 0.12,
    "aggressive_pullback": (0.03, 0.05),
    "steady_pullback": (0.05, 0.08),
    "target_1": 0.08,
    "target_2": 0.15,
}

POLICY_MEDIA_PARAMS = {
    "support_terms": ["政策", "支持", "鼓励", "促进", "推动", "加快", "发展", "创新", "补贴", "规划", "改革"],
    "risk_terms": ["监管", "整治", "限制", "禁止", "处罚", "风险", "规范", "调查", "压降", "收紧"],
}
