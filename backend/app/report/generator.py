"""回测报告生成（Markdown）。"""
from __future__ import annotations

from app.schemas import BacktestRequest, BacktestResponse


def _pct(x: float) -> str:
    return f"{x * 100:.2f}%"


def render(req: BacktestRequest, resp: BacktestResponse) -> str:
    """生成 Markdown 报告。"""
    lines: list[str] = []
    lines.append(f"# 回测报告：{req.strategy_name or '未命名策略'}")
    lines.append("")
    lines.append("## 一、策略说明")
    lines.append(f"- 策略类型：`{req.rule.type}`")
    lines.append(f"- 参数：`{req.rule.params}`")
    if req.rule.description:
        lines.append(f"- 说明：{req.rule.description}")
    lines.append("")

    lines.append("## 二、回测设置")
    lines.append(f"- 标的：{', '.join(req.ts_codes)}")
    lines.append(f"- 区间：{req.start_date} ~ {req.end_date}")
    lines.append(f"- 初始资金：{req.initial_cash:,.2f}")
    lines.append(f"- 单边手续费：{_pct(req.commission)}")
    lines.append(f"- 滑点：{_pct(req.slippage)}")
    lines.append("")

    lines.append("## 三、核心指标")
    lines.append("| 指标 | 数值 |")
    lines.append("|---|---|")
    lines.append(f"| 期末资产 | {resp.final_value:,.2f} |")
    lines.append(f"| 总收益率 | {_pct(resp.total_return)} |")
    lines.append(f"| 年化收益率 | {_pct(resp.annual_return)} |")
    lines.append(f"| 最大回撤 | {_pct(resp.max_drawdown)} |")
    lines.append(f"| 夏普比率 | {resp.sharpe:.2f} |")
    lines.append(f"| 胜率 | {_pct(resp.win_rate)} |")
    lines.append(f"| 交易次数 | {resp.trade_count} |")
    lines.append("")

    lines.append("## 四、结论")
    if resp.total_return > 0.2:
        lines.append("- 总体表现 **较好**，策略在回测区间获得显著正收益。")
    elif resp.total_return > 0:
        lines.append("- 总体表现 **中性偏正**，策略小幅获利。")
    else:
        lines.append("- 总体表现 **不佳**，策略在回测区间出现亏损，建议调整参数或更换策略。")

    if resp.max_drawdown < -0.3:
        lines.append("- ⚠️ 最大回撤超过 30%，风险偏高。")
    elif resp.max_drawdown < -0.15:
        lines.append("- 最大回撤在 15%~30%，风险中等。")
    else:
        lines.append("- 最大回撤控制良好。")

    if resp.sharpe > 1:
        lines.append("- 夏普比率 > 1，风险调整后收益较优。")
    elif resp.sharpe > 0:
        lines.append("- 夏普比率 > 0，仅获得超过无风险利率的微弱回报。")
    else:
        lines.append("- 夏普比率 ≤ 0，风险调整后收益不足，需谨慎使用。")

    lines.append("")
    lines.append("## 五、最近交易（最多 10 条）")
    lines.append("| 日期 | 标的 | 动作 | 价格 | 数量 | 金额 |")
    lines.append("|---|---|---|---|---|---|")
    for t in resp.trades[-10:]:
        lines.append(
            f"| {t.date} | {t.ts_code} | {t.action} | {t.price:.4f} | {t.shares:.2f} | {t.amount:,.2f} |"
        )

    return "\n".join(lines)
