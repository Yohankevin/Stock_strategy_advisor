from __future__ import annotations

from datetime import date, timedelta

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from config import APP_TITLE, DEFAULT_LOOKBACK_DAYS, DEFAULT_SYMBOL, DISCLAIMER, REFRESH_SECONDS
from modules.advisor import StrategyAdvisor
from modules.data_provider import DataProvider
from modules.features import FeatureEngineer
from modules.report import ReportBuilder
from modules.scorer import DeepScorer

st.set_page_config(page_title=APP_TITLE, layout="wide")


def css():
    st.markdown(
        """
        <style>
        .stApp {
            background:
              radial-gradient(circle at 12% 6%, rgba(64,224,208,.18), transparent 26%),
              radial-gradient(circle at 88% 8%, rgba(99,102,241,.15), transparent 30%),
              linear-gradient(145deg, #030712 0%, #071015 46%, #0b1220 100%);
            color: #e9fbf8;
        }
        [data-testid="stSidebar"] {
            background: rgba(2, 8, 15, .94);
            border-right: 1px solid rgba(94,234,212,.18);
        }
        [data-testid="stHeader"] { background: transparent; }
        .block-container { max-width: 1440px; padding-top: 1.1rem; }
        h1, h2, h3 { letter-spacing: 0; color: #f3fffd; }
        div[data-testid="stMetric"] {
            background: linear-gradient(180deg, rgba(15,31,42,.86), rgba(7,18,28,.90));
            border: 1px solid rgba(94,234,212,.20);
            border-radius: 10px;
            padding: 16px 18px;
            box-shadow: 0 18px 45px rgba(0,0,0,.18), inset 0 1px 0 rgba(255,255,255,.04);
        }
        div[data-testid="stMetricValue"] { color: #5eead4; }
        .hero {
            border: 1px solid rgba(94,234,212,.24);
            background: linear-gradient(135deg, rgba(15,31,42,.86), rgba(11,18,32,.72));
            border-radius: 12px;
            padding: 22px 24px;
            margin-bottom: 18px;
        }
        .kicker { color:#5eead4; font-size:12px; text-transform:uppercase; }
        .title { font-size:34px; font-weight:780; margin-top:6px; }
        .sub { color:#9fb7bd; margin-top:8px; }
        .box {
            border-left: 3px solid #5eead4;
            background: rgba(94,234,212,.07);
            padding: 12px 14px;
            border-radius: 0 8px 8px 0;
            margin: 8px 0;
        }
        .risk {
            border: 1px solid rgba(248,113,113,.32);
            background: rgba(248,113,113,.08);
            border-radius: 10px;
            padding: 12px 14px;
            color: #ffe1e1;
        }
        .stButton > button, .stDownloadButton > button {
            border: 1px solid rgba(94,234,212,.48);
            border-radius: 8px;
            background: rgba(94,234,212,.10);
            color: #ecfeff;
            min-height: 42px;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )


@st.cache_data(ttl=REFRESH_SECONDS, show_spinner=False)
def load(symbol: str, days: int, adjust: str):
    provider = DataProvider()
    quote = provider.fetch_quote(symbol)
    raw = provider.fetch_history(symbol, date.today() - timedelta(days=days), date.today(), adjust)
    df = FeatureEngineer().enrich(raw)
    scores = DeepScorer().score(symbol, quote.name, df, quote)
    result = StrategyAdvisor().generate(symbol, quote.name, df, quote.price, scores, "平衡型")
    return quote, df, scores, result


def kline(df: pd.DataFrame, title: str):
    fig = go.Figure()
    fig.add_trace(go.Candlestick(x=df["date"], open=df["open"], high=df["high"], low=df["low"], close=df["close"], name="K线"))
    for col, color in [("ma5", "#5eead4"), ("ma20", "#60a5fa"), ("ma60", "#f59e0b")]:
        fig.add_trace(go.Scatter(x=df["date"], y=df[col], mode="lines", line=dict(color=color, width=1.4), name=col.upper()))
    fig.update_layout(title=title, height=520, template="plotly_dark", paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(7,16,24,.72)", xaxis_rangeslider_visible=False, margin=dict(l=18, r=18, t=48, b=18))
    return fig


def money(v):
    return f"{v / 100000000:.2f} 亿" if abs(v) >= 100000000 else f"{v / 10000:.2f} 万"


css()
st.title(APP_TITLE)
st.markdown(f'<div class="risk">{DISCLAIMER}</div>', unsafe_allow_html=True)

with st.sidebar:
    st.subheader("策略参数")
    symbol = st.text_input("股票代码", DEFAULT_SYMBOL).strip().zfill(6)
    days = st.slider("历史样本（日）", 120, 900, DEFAULT_LOOKBACK_DAYS, 30)
    adjust = st.selectbox("复权方式", ["qfq", "hfq", ""], format_func=lambda x: {"qfq": "前复权", "hfq": "后复权", "": "不复权"}[x])
    investor_type = st.selectbox("投资者类型", ["稳健型", "平衡型", "进取型"], index=1)
    if st.button("刷新数据"):
        st.cache_data.clear()
        st.rerun()
    st.caption("部署到 Streamlit Cloud 后即可分享链接。")

try:
    quote, df, scores, result = load(symbol, days, adjust)
    result = StrategyAdvisor().generate(symbol, quote.name, df, quote.price, scores, investor_type)
except Exception as exc:
    st.error(f"数据或策略生成失败：{exc}")
    st.stop()

st.markdown(
    f"""
    <div class="hero">
      <div class="kicker">Strategy-Only Terminal</div>
      <div class="title">{quote.symbol} · {quote.name}</div>
      <div class="sub">数据源：{quote.source} / {df.attrs.get('source', '历史行情')} · 更新时间：{quote.update_time} · 评分自动生成</div>
    </div>
    """,
    unsafe_allow_html=True,
)

c1, c2, c3, c4, c5, c6 = st.columns(6)
c1.metric("建议操作", result["建议操作"])
c2.metric("综合评分", scores["total"]["score"])
c3.metric("风险评分", scores["risk"]["score"])
c4.metric("现价", f"{quote.price:.2f}", f"{quote.pct_change:.2f}%")
c5.metric("建议仓位", result["建议仓位"])
c6.metric("成交额", money(quote.amount))

st.subheader("深度评分拆解")
score_rows = []
labels = {"technical": "技术趋势", "volume_price": "量价资金", "chip": "筹码分布", "fundamental": "基本面估值", "policy": "政策环境", "sentiment": "媒体情绪", "risk": "风险水平", "total": "综合评分"}
for key, label in labels.items():
    score_rows.append({"评分项": label, "分数": scores[key]["score"], "依据": scores[key]["basis"]})
st.dataframe(pd.DataFrame(score_rows), use_container_width=True, hide_index=True)

left, right = st.columns([1.05, 1])
with left:
    st.plotly_chart(kline(df.tail(180), f"{quote.symbol} {quote.name} 价格趋势"), use_container_width=True)
with right:
    st.markdown("#### 策略解释")
    for key in ["信号依据", "核心优势", "主要雷点", "风险提示", "适合投资者类型"]:
        st.markdown(f'<div class="box"><b>{key}：</b>{result[key]}</div>', unsafe_allow_html=True)

st.subheader("买入 / 卖出 / 止损区间")
a, b, c = st.columns(3)
a.dataframe(pd.DataFrame([{k: v for k, v in result["建议买入区间"].items() if k != "steady_mid"}]), use_container_width=True, hide_index=True)
b.dataframe(pd.DataFrame([{k: v for k, v in result["建议卖出区间"].items() if k not in ["target_1", "target_2"]}]), use_container_width=True, hide_index=True)
c.dataframe(pd.DataFrame([result["止损价"]]), use_container_width=True, hide_index=True)

st.subheader("筹码分布近似")
profile = scores["volume_profile"].head(8).copy()
profile["volume_share"] = profile["volume_share"].map(lambda x: f"{x:.1%}")
st.dataframe(profile.rename(columns={"price_mid": "价格中枢", "volume_sum": "成交量", "volume_share": "成交占比"}), use_container_width=True, hide_index=True)

pdf = ReportBuilder().build_pdf(result, df)
st.download_button("下载策略报告 PDF", data=pdf, file_name=f"{quote.symbol}_{quote.name}_strategy_report.pdf", mime="application/pdf")

st.caption(DISCLAIMER)
