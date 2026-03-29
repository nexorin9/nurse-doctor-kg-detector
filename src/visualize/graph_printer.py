"""
文字版可视化图表
提供 ASCII 字符绘制的矛盾关系图、统计柱状图、风险热力图
"""

from dataclasses import dataclass
from typing import List, Dict, Optional

from src.models.contradiction import (
    ContradictionEvent,
    ContradictionReport,
    RiskLevel,
    ContradictionType,
)


@dataclass
class VisualizeConfig:
    """可视化配置"""
    max_patients_shown: int = 20       # 最多显示的患者数
    max_contradictions_per_patient: int = 5  # 每个患者最多显示的矛盾数
    bar_width: int = 40               # 柱状图宽度
    show_details: bool = True          # 是否显示详细信息


# 风险等级对应的符号和颜色（文字版）
RISK_SYMBOLS = {
    RiskLevel.CRITICAL: "🔴",
    RiskLevel.HIGH: "🟠",
    RiskLevel.MEDIUM: "🟡",
    RiskLevel.LOW: "🟢",
    RiskLevel.INFO: "🔵",
}

RISK_ASCII_SYMBOLS = {
    RiskLevel.CRITICAL: "[X]",
    RiskLevel.HIGH: "[!]",
    RiskLevel.MEDIUM: "[~]",
    RiskLevel.LOW: "[.]",
    RiskLevel.INFO: "[i]",
}

RISK_COLORS = {
    RiskLevel.CRITICAL: "■",
    RiskLevel.HIGH: "▣",
    RiskLevel.MEDIUM: "▤",
    RiskLevel.LOW: "▥",
    RiskLevel.INFO: "▦",
}

# 矛盾类型中文名
TYPE_NAMES = {
    ContradictionType.DIET_MEDICATION: "饮食-用药",
    ContradictionType.ACTIVITY_MEDICATION: "活动-用药",
    ContradictionType.MONITORING_MEDICATION: "监测-用药",
    ContradictionType.DIET_ACTIVITY: "饮食-活动",
    ContradictionType.MEDICATION_MEDICATION: "用药-用药",
    ContradictionType.DIET_DISEASE: "饮食-疾病",
    ContradictionType.ACTIVITY_DISEASE: "活动-疾病",
    ContradictionType.UNKNOWN: "未知",
}


def print_contradiction_graph(
    contradictions: List[ContradictionEvent],
    config: Optional[VisualizeConfig] = None,
    use_emoji: bool = True,
) -> str:
    """
    打印文字版矛盾关系图（ASCII 图）

    显示患者-矛盾-风险等级的层级关系图

    Args:
        contradictions: 矛盾事件列表
        config: 可视化配置
        use_emoji: 是否使用 emoji 符号（Windows 终端可能不支持）

    Returns:
        图形字符串
    """
    config = config or VisualizeConfig()
    lines = []

    # 按患者分组
    patient_contradictions: Dict[str, List[ContradictionEvent]] = {}
    for c in contradictions:
        if c.patient_id not in patient_contradictions:
            patient_contradictions[c.patient_id] = []
        patient_contradictions[c.patient_id].append(c)

    # 按风险排序
    for pid in patient_contradictions:
        patient_contradictions[pid].sort(key=lambda c: c.get_risk_score(), reverse=True)

    # 限制显示数量
    patient_ids = list(patient_contradictions.keys())[:config.max_patients_shown]

    symbols = RISK_SYMBOLS if use_emoji else RISK_ASCII_SYMBOLS

    # 标题
    lines.append("")
    lines.append("╔══════════════════════════════════════════════════════════════╗")
    lines.append("║                   矛盾关系图（患者-矛盾-风险）              ║")
    lines.append("╚══════════════════════════════════════════════════════════════╝")
    lines.append("")

    if not contradictions:
        lines.append("  （无矛盾事件）")
        return "\n".join(lines)

    # 图例
    lines.append("  图例:")
    legend_items = []
    for level in [RiskLevel.CRITICAL, RiskLevel.HIGH, RiskLevel.MEDIUM, RiskLevel.LOW, RiskLevel.INFO]:
        sym = symbols[level]
        name = level.value.upper()
        legend_items.append(f"{sym}={name}")
    lines.append("    " + "  ".join(legend_items))
    lines.append("")
    lines.append("  ─────────────────────────────────────────────────────────────")
    lines.append("")

    # 按患者显示
    for i, patient_id in enumerate(patient_ids):
        events = patient_contradictions[patient_id]
        # 取风险最高的几个
        top_events = events[:config.max_contradictions_per_patient]

        # 患者节点
        critical_count = sum(1 for e in events if e.risk_level == RiskLevel.CRITICAL)
        high_count = sum(1 for e in events if e.risk_level == RiskLevel.HIGH)
        risk_indicator = ""
        if critical_count > 0:
            risk_indicator = f" ⚠️{critical_count}危急"
        elif high_count > 0:
            risk_indicator = f" ⚠️{high_count}高危"

        lines.append(f"  ┌─ 患者: {patient_id}{risk_indicator}")
        lines.append(f"  │ 矛盾数: {len(events)}")

        for j, event in enumerate(top_events):
            sym = symbols.get(event.risk_level, "[?]")
            type_name = TYPE_NAMES.get(event.contradiction_type, event.contradiction_type.value)

            # 矛盾描述（截断）
            desc = event.description[:30] + "..." if len(event.description) > 30 else event.description
            if not desc:
                desc = f"{event.nursing_diagnosis_text[:15]} ↔ {event.medical_order_text[:15]}"

            # 护理诊断和医嘱（截断）
            nursing = event.nursing_diagnosis_text[:20]
            order = event.medical_order_text[:20]

            connector = "├" if j < len(top_events) - 1 else "└"
            lines.append(f"  {connector}─ {sym} [{type_name}] {desc}")
            lines.append(f"  │        护理: {nursing}")
            lines.append(f"  │        医嘱: {order}")

        if len(events) > config.max_contradictions_per_patient:
            remaining = len(events) - config.max_contradictions_per_patient
            lines.append(f"  └─ ... 还有 {remaining} 条矛盾")

        lines.append("")

    if len(patient_ids) < len(patient_contradictions):
        remaining = len(patient_contradictions) - len(patient_ids)
        lines.append(f"  ... 还有 {remaining} 个患者存在矛盾未显示")
        lines.append("")

    lines.append("  ─────────────────────────────────────────────────────────────")

    return "\n".join(lines)


def print_contradiction_bar_chart(
    report: ContradictionReport,
    config: Optional[VisualizeConfig] = None,
    use_unicode: bool = True,
) -> str:
    """
    打印文字版柱状图（矛盾统计）

    Args:
        report: 矛盾报告
        config: 可视化配置
        use_unicode: 是否使用 Unicode 字符绘制

    Returns:
        图形字符串
    """
    config = config or VisualizeConfig()
    lines = []

    bar_char = "█" if use_unicode else "#"
    empty_char = "░" if use_unicode else "-"

    # 标题
    lines.append("")
    lines.append("╔══════════════════════════════════════════════════════════════╗")
    lines.append("║                        矛盾统计图                            ║")
    lines.append("╚══════════════════════════════════════════════════════════════╝")
    lines.append("")

    # 风险等级分布
    lines.append("  【风险等级分布】")
    lines.append("  " + "-" * 50)

    risk_order = [RiskLevel.CRITICAL, RiskLevel.HIGH, RiskLevel.MEDIUM, RiskLevel.LOW, RiskLevel.INFO]
    risk_stats = report.summary_by_risk or {}

    # 计算最大值用于归一化
    max_risk_count = max(risk_stats.values()) if risk_stats else 1
    max_risk_count = max(max_risk_count, 1)  # 避免除零

    for level in risk_order:
        count = risk_stats.get(level.value, 0)
        level_name = level.value.upper()
        bar_len = int(config.bar_width * count / max_risk_count) if max_risk_count > 0 else 0
        bar = bar_char * bar_len + empty_char * (config.bar_width - bar_len)
        symbol = RISK_ASCII_SYMBOLS.get(level, "[?]")
        lines.append(f"  {symbol} {level_name:8s} |{bar}| {count}")

    lines.append("")

    # 矛盾类型分布
    lines.append("  【矛盾类型分布】")
    lines.append("  " + "-" * 50)

    type_stats = report.summary_by_type or {}

    if type_stats:
        max_type_count = max(type_stats.values())
        for ctype, count in type_stats.items():
            type_name = TYPE_NAMES.get(ContradictionType(ctype), ctype)
            bar_len = int(config.bar_width * count / max_type_count) if max_type_count > 0 else 0
            bar = bar_char * bar_len + empty_char * (config.bar_width - bar_len)
            lines.append(f"  {type_name:12s} |{bar}| {count}")
    else:
        lines.append("  （无数据）")

    lines.append("")

    # 科室分布
    dept_stats = report.summary_by_department or {}
    if dept_stats:
        lines.append("  【科室分布】")
        lines.append("  " + "-" * 50)

        max_dept_count = max(dept_stats.values())
        for dept, count in list(dept_stats.items())[:10]:  # 最多显示10个科室
            bar_len = int(config.bar_width * count / max_dept_count) if max_dept_count > 0 else 0
            bar = bar_char * bar_len + empty_char * (config.bar_width - bar_len)
            lines.append(f"  {dept:12s} |{bar}| {count}")

        if len(dept_stats) > 10:
            lines.append(f"  ... 还有 {len(dept_stats) - 10} 个科室未显示")

    lines.append("")
    lines.append("  ─────────────────────────────────────────────────────────────")

    return "\n".join(lines)


def print_risk_heatmap(
    contradictions: List[ContradictionEvent],
    config: Optional[VisualizeConfig] = None,
) -> str:
    """
    打印文字版风险热力图

    矩阵显示：患者 × 矛盾类型 的风险分布

    Args:
        contradictions: 矛盾事件列表
        config: 可视化配置

    Returns:
        图形字符串
    """
    config = config or VisualizeConfig()
    lines = []

    # 按患者和矛盾类型分组
    patient_types: Dict[str, Dict[ContradictionType, List[ContradictionEvent]]] = {}

    for c in contradictions:
        if c.patient_id not in patient_types:
            patient_types[c.patient_id] = {}
        if c.contradiction_type not in patient_types[c.patient_id]:
            patient_types[c.patient_id][c.contradiction_type] = []
        patient_types[c.patient_id][c.contradiction_type].append(c)

    # 获取所有出现的矛盾类型
    all_types = set()
    for pt in patient_types.values():
        all_types.update(pt.keys())
    type_list = sorted(all_types, key=lambda t: t.value)

    # 限制显示的患者数
    patient_ids = list(patient_types.keys())[:config.max_patients_shown]

    # 标题
    lines.append("")
    lines.append("╔══════════════════════════════════════════════════════════════╗")
    lines.append("║                       风险热力图                             ║")
    lines.append("║              患者 × 矛盾类型 风险分布                       ║")
    lines.append("╚══════════════════════════════════════════════════════════════╝")
    lines.append("")

    if not contradictions:
        lines.append("  （无矛盾事件）")
        return "\n".join(lines)

    # 图例
    lines.append("  图例：风险等级热力值")
    legend_items = []
    for level in [RiskLevel.CRITICAL, RiskLevel.HIGH, RiskLevel.MEDIUM, RiskLevel.LOW, RiskLevel.INFO]:
        heat = RISK_COLORS[level]
        name = level.value.upper()
        legend_items.append(f"{heat}={name}")
    lines.append("    " + "  ".join(legend_items))
    lines.append("")

    # 计算每个矛盾的风险指数（用于热力值）
    risk_heat_values = {
        RiskLevel.CRITICAL: 5,
        RiskLevel.HIGH: 4,
        RiskLevel.MEDIUM: 3,
        RiskLevel.LOW: 2,
        RiskLevel.INFO: 1,
    }

    # 类型简称映射
    type_short = {
        ContradictionType.DIET_MEDICATION: "饮食-用药",
        ContradictionType.ACTIVITY_MEDICATION: "活动-用药",
        ContradictionType.MONITORING_MEDICATION: "监测-用药",
        ContradictionType.DIET_ACTIVITY: "饮食-活动",
        ContradictionType.MEDICATION_MEDICATION: "用药-用药",
        ContradictionType.DIET_DISEASE: "饮食-疾病",
        ContradictionType.ACTIVITY_DISEASE: "活动-疾病",
        ContradictionType.UNKNOWN: "未知",
    }

    # 表头
    type_headers = [type_short.get(t, t.value)[:4] for t in type_list]
    header_line = "  患者ID       " + "".join(f"{h:^8s}" for h in type_headers)
    lines.append(header_line)
    lines.append("  " + "-" * (14 + 8 * len(type_list)))

    # 热力矩阵
    for patient_id in patient_ids:
        row_values = []
        for ctype in type_list:
            events = patient_types[patient_id].get(ctype, [])
            if not events:
                row_values.append("    -   ")
            else:
                # 取最高风险
                max_risk = max(events, key=lambda e: e.get_risk_score()).risk_level
                heat_val = risk_heat_values.get(max_risk, 0)
                count = len(events)
                # 热力符号
                if heat_val >= 5:
                    heat_sym = "■×"  # 危急
                elif heat_val >= 4:
                    heat_sym = "▣×"  # 高
                elif heat_val >= 3:
                    heat_sym = "▤×"  # 中
                elif heat_val >= 2:
                    heat_sym = "▥·"  # 低
                else:
                    heat_sym = "▦i"  # 提示
                row_values.append(f"{heat_sym}{count:1d}  ")

        row_line = f"  {patient_id[:10]:10s} " + "".join(f"{v:^8s}" for v in row_values)
        lines.append(row_line)

    if len(patient_ids) < len(patient_types):
        remaining = len(patient_types) - len(patient_ids)
        lines.append(f"  ... 还有 {remaining} 个患者未显示")

    lines.append("")
    lines.append("  ─────────────────────────────────────────────────────────────")

    return "\n".join(lines)


def print_visualization(
    report: ContradictionReport,
    config: Optional[VisualizeConfig] = None,
    use_emoji: bool = True,
    use_unicode: bool = True,
) -> str:
    """
    综合打印所有可视化图表

    Args:
        report: 矛盾报告
        config: 可视化配置
        use_emoji: 是否使用 emoji
        use_unicode: 是否使用 Unicode 字符

    Returns:
        所有可视化图表的字符串
    """
    parts = []

    # 1. 矛盾关系图
    parts.append(print_contradiction_graph(
        report.contradictions,
        config=config,
        use_emoji=use_emoji,
    ))

    # 2. 统计柱状图
    parts.append(print_contradiction_bar_chart(
        report,
        config=config,
        use_unicode=use_unicode,
    ))

    # 3. 风险热力图
    parts.append(print_risk_heatmap(
        report.contradictions,
        config=config,
    ))

    return "\n".join(parts)
