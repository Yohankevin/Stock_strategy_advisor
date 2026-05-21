from __future__ import annotations

from io import BytesIO
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.cidfonts import UnicodeCIDFont
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Image, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from config import DISCLAIMER


class ReportBuilder:
    def __init__(self):
        self.font = self._font()

    def build_pdf(self, result: dict, df) -> bytes:
        buffer = BytesIO()
        doc = SimpleDocTemplate(buffer, pagesize=A4, rightMargin=1.3 * cm, leftMargin=1.3 * cm, topMargin=1.1 * cm, bottomMargin=1.1 * cm)
        styles = getSampleStyleSheet()
        title = ParagraphStyle("title", parent=styles["Title"], fontName=self.font, fontSize=18, leading=24, textColor=colors.HexColor("#0f766e"))
        h2 = ParagraphStyle("h2", parent=styles["Heading2"], fontName=self.font, fontSize=12, leading=16)
        body = ParagraphStyle("body", parent=styles["BodyText"], fontName=self.font, fontSize=9.2, leading=14)
        story = [
            Paragraph(f"{result['股票代码']} {result['股票名称']} 交易策略建议报告", title),
            Spacer(1, 8),
            Paragraph("本报告基于公开行情、历史指标和规则模型自动生成，不构成投资建议。", body),
            Spacer(1, 10),
            self._table([["建议操作", result["建议操作"]], ["当前参考价", result["当前参考价"]], ["建议仓位", result["建议仓位"]], ["第一目标价", result["第一目标价"]], ["第二目标价", result["第二目标价"]], ["最终止损价", result["止损价"]["最终建议止损价"]]]),
            Spacer(1, 8),
        ]
        chart = self._chart(df)
        if chart:
            story += [Paragraph("价格与均线图", h2), chart, Spacer(1, 8)]
        story += [
            Paragraph("评分拆解", h2),
            self._table([[k, v["score"], v["basis"]] for k, v in result["评分"].items() if isinstance(v, dict) and "score" in v]),
            Spacer(1, 8),
            Paragraph("买入区间", h2),
            self._table([[k, str(v)] for k, v in result["建议买入区间"].items() if k != "steady_mid"]),
            Spacer(1, 8),
            Paragraph("卖出区间", h2),
            self._table([[k, str(v)] for k, v in result["建议卖出区间"].items() if k not in ["target_1", "target_2"]]),
            Spacer(1, 8),
            Paragraph("止损策略", h2),
            self._table([[k, str(v)] for k, v in result["止损价"].items()]),
            Spacer(1, 8),
            Paragraph("解释", h2),
            Paragraph(f"<b>信号依据：</b>{result['信号依据']}", body),
            Paragraph(f"<b>核心优势：</b>{result['核心优势']}", body),
            Paragraph(f"<b>主要雷点：</b>{result['主要雷点']}", body),
            Paragraph(f"<b>风险提示：</b>{result['风险提示']}", body),
            Spacer(1, 8),
            Paragraph(f"<b>免责声明：</b>{DISCLAIMER}", body),
        ]
        doc.build(story)
        return buffer.getvalue()

    def _table(self, rows):
        table = Table(rows, colWidths=[3.5 * cm, 3.2 * cm, 9.5 * cm] if rows and len(rows[0]) == 3 else [4.5 * cm, 11.8 * cm])
        table.setStyle(TableStyle([
            ("FONTNAME", (0, 0), (-1, -1), self.font),
            ("FONTSIZE", (0, 0), (-1, -1), 8.5),
            ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#e0f2f1")),
            ("GRID", (0, 0), (-1, -1), 0.3, colors.HexColor("#94a3b8")),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("LEFTPADDING", (0, 0), (-1, -1), 5),
            ("RIGHTPADDING", (0, 0), (-1, -1), 5),
            ("TOPPADDING", (0, 0), (-1, -1), 4),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ]))
        return table

    @staticmethod
    def _chart(df):
        try:
            import matplotlib.pyplot as plt
        except Exception:
            return None
        data = df.tail(100)
        buffer = BytesIO()
        x = data["date"].to_numpy()
        plt.figure(figsize=(7.2, 3.0), dpi=140)
        plt.plot(x, data["close"].to_numpy(), label="Close", color="#0f766e", linewidth=1.5)
        plt.plot(x, data["ma20"].to_numpy(), label="MA20", color="#2563eb", linewidth=1.0)
        plt.plot(x, data["ma60"].to_numpy(), label="MA60", color="#f59e0b", linewidth=1.0)
        plt.grid(alpha=0.22)
        plt.legend(fontsize=8)
        plt.xticks(rotation=20, fontsize=7)
        plt.tight_layout()
        plt.savefig(buffer, format="png")
        plt.close()
        buffer.seek(0)
        return Image(buffer, width=16.2 * cm, height=6.7 * cm)

    @staticmethod
    def _font() -> str:
        try:
            pdfmetrics.registerFont(UnicodeCIDFont("STSong-Light"))
            return "STSong-Light"
        except Exception:
            pass

        for path in [Path("C:/Windows/Fonts/msyh.ttc"), Path("C:/Windows/Fonts/simsun.ttc"), Path("C:/Windows/Fonts/simhei.ttf")]:
            if path.exists():
                try:
                    pdfmetrics.registerFont(TTFont("ChineseFont", str(path)))
                    return "ChineseFont"
                except Exception:
                    pass
        return "Helvetica"
