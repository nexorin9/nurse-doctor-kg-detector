"""
矛盾报告生成器
将矛盾检测结果汇总，生成结构化矛盾报告（JSON/Markdown）
"""

import json
import uuid
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import List, Optional, Dict, Any

from src.models.contradiction import (
    ContradictionEvent,
    ContradictionReport,
    ContradictionType,
    RiskLevel,
)
from src.rules.contradiction_rules import ContradictionRuleEngine


@dataclass
class ReportConfig:
    """报告生成配置"""
    include_llm_unchecked: bool = True  # 是否包含 LLM 检测但未核实的结果
    include_verified: bool = True       # 是否包含已核实结果
    include_info: bool = True           # 是否包含信息提示级矛盾
    min_risk_level: RiskLevel = RiskLevel.INFO  # 最低风险等级
    max_items_per_section: int = 100    # 每个 section 最大条目数
    output_encoding: str = "utf-8"       # 输出编码


class ContradictionReportGenerator:
    """
    矛盾报告生成器

    功能：
    1. 汇总统计矛盾事件（按类型/科室/风险等级）
    2. 生成处理建议
    3. 导出 JSON/Markdown 格式报告
    """

    def __init__(self, config: Optional[ReportConfig] = None):
        """
        初始化报告生成器

        Args:
            config: 报告配置，默认为标准配置
        """
        self.config = config or ReportConfig()
        self._rule_engine = ContradictionRuleEngine()

    def generate(
        self,
        contradictions: List[ContradictionEvent],
        report_id: Optional[str] = None,
        start_time: Optional[datetime] = None,
        end_time: Optional[datetime] = None,
    ) -> ContradictionReport:
        """
        生成矛盾报告

        Args:
            contradictions: 矛盾事件列表
            report_id: 报告 ID，默认自动生成
            start_time: 统计开始时间
            end_time: 统计结束时间

        Returns:
            ContradictionReport 对象
        """
        if report_id is None:
            report_id = f"RPT-{datetime.now().strftime('%Y%m%d%H%M%S')}-{uuid.uuid4().hex[:6]}"

        # 过滤矛盾事件
        filtered = self._filter_contradictions(contradictions)

        # 按患者统计
        patients = set(c.patient_id for c in filtered)

        # 汇总统计
        summary_by_type = self._summarize_by_type(filtered)
        summary_by_risk = self._summarize_by_risk(filtered)
        summary_by_department = self._summarize_by_department(filtered)
        summary_by_patient = self._summarize_by_patient(filtered)

        # 按风险等级排序
        sorted_contradictions = sorted(
            filtered, key=lambda c: c.get_risk_score(), reverse=True
        )

        report = ContradictionReport(
            report_id=report_id,
            generated_time=datetime.now(),
            start_time=start_time,
            end_time=end_time,
            total_patients=len(patients),
            total_contradictions=len(sorted_contradictions),
            contradictions=sorted_contradictions,
            summary_by_type=summary_by_type,
            summary_by_risk=summary_by_risk,
            summary_by_department=summary_by_department,
            summary_by_patient=summary_by_patient,
            trend=None,  # 趋势分析需要历史数据，将在后续方法中设置
        )

        return report

    def _filter_contradictions(
        self, contradictions: List[ContradictionEvent]
    ) -> List[ContradictionEvent]:
        """根据配置过滤矛盾事件"""
        # RiskLevel enum order mapping for filtering
        risk_order = [RiskLevel.CRITICAL, RiskLevel.HIGH, RiskLevel.MEDIUM, RiskLevel.LOW, RiskLevel.INFO]
        min_level_index = risk_order.index(self.config.min_risk_level)

        filtered = []

        for c in contradictions:
            # 风险等级过滤：只保留 >= 最低风险等级的事件
            c_level_index = risk_order.index(c.risk_level)
            if c_level_index > min_level_index:
                continue

            # LLM 未核实过滤
            if not self.config.include_llm_unchecked and c.needs_verification():
                continue

            # 已核实过滤
            if not self.config.include_verified and c.verified:
                continue

            # 信息提示级过滤
            if not self.config.include_info and c.risk_level == RiskLevel.INFO:
                continue

            filtered.append(c)

        return filtered

    def _summarize_by_type(
        self, contradictions: List[ContradictionEvent]
    ) -> Dict[str, int]:
        """按矛盾类型汇总"""
        summary: Dict[str, int] = {}
        for c in contradictions:
            type_name = c.contradiction_type.value
            summary[type_name] = summary.get(type_name, 0) + 1
        return dict(sorted(summary.items(), key=lambda x: x[1], reverse=True))

    def _summarize_by_risk(
        self, contradictions: List[ContradictionEvent]
    ) -> Dict[str, int]:
        """按风险等级汇总"""
        summary: Dict[str, int] = {}
        # 按风险等级从高到低排序
        risk_order = [RiskLevel.CRITICAL, RiskLevel.HIGH, RiskLevel.MEDIUM, RiskLevel.LOW, RiskLevel.INFO]
        for c in contradictions:
            risk_name = c.risk_level.value
            summary[risk_name] = summary.get(risk_name, 0) + 1

        # 按固定顺序输出
        ordered = {}
        for level in risk_order:
            if level.value in summary:
                ordered[level.value] = summary[level.value]
        # 添加可能的其他风险
        for k, v in summary.items():
            if k not in ordered:
                ordered[k] = v
        return ordered

    def _summarize_by_department(
        self, contradictions: List[ContradictionEvent]
    ) -> Dict[str, int]:
        """按科室汇总（从矛盾事件备注中提取）"""
        summary: Dict[str, int] = {}
        for c in contradictions:
            # 从备注中尝试提取科室信息
            dept = self._extract_department(c)
            if dept:
                summary[dept] = summary.get(dept, 0) + 1
        return dict(sorted(summary.items(), key=lambda x: x[1], reverse=True))

    def _extract_department(self, c: ContradictionEvent) -> str:
        """从矛盾事件中提取科室信息"""
        # 优先从 notes 字段提取
        if c.notes:
            # 尝试从 notes 中找"科室:"或"department:"格式
            import re
            dept_match = re.search(r"(?:科室|department|部门)[:：]\s*(\S+)", c.notes)
            if dept_match:
                return dept_match.group(1)
        return "未知科室"

    def _summarize_by_patient(
        self, contradictions: List[ContradictionEvent]
    ) -> Dict[str, Dict[str, Any]]:
        """按患者汇总矛盾统计"""
        summary: Dict[str, Dict[str, Any]] = {}
        for c in contradictions:
            if c.patient_id not in summary:
                summary[c.patient_id] = {
                    "count": 0,
                    "critical": 0,
                    "high": 0,
                    "medium": 0,
                    "low": 0,
                    "info": 0,
                    "types": {},
                    "risk_score": 0,
                }
            summary[c.patient_id]["count"] += 1
            # 按风险等级计数
            risk_key = c.risk_level.value
            summary[c.patient_id][risk_key] = summary[c.patient_id].get(risk_key, 0) + 1
            # 累计风险分数
            summary[c.patient_id]["risk_score"] += c.get_risk_score()
            # 按类型统计
            type_name = c.contradiction_type.value
            summary[c.patient_id]["types"][type_name] = summary[c.patient_id]["types"].get(type_name, 0) + 1

        # 按风险分数排序
        return dict(sorted(
            summary.items(),
            key=lambda x: x[1]["risk_score"],
            reverse=True
        ))

    def analyze_trend(
        self,
        current_contradictions: List[ContradictionEvent],
        previous_contradictions: List[ContradictionEvent],
    ) -> Dict[str, Any]:
        """
        分析矛盾趋势（本期 vs 上期）

        Args:
            current_contradictions: 本期矛盾事件列表
            previous_contradictions: 上期矛盾事件列表

        Returns:
            趋势分析结果字典
        """
        current_count = len(current_contradictions)
        previous_count = len(previous_contradictions)

        if previous_count == 0:
            change_rate = 0.0 if current_count == 0 else 100.0
            change_direction = "up" if current_count > 0 else "stable"
        else:
            change_rate = ((current_count - previous_count) / previous_count) * 100
            if change_rate > 5:
                change_direction = "up"
            elif change_rate < -5:
                change_direction = "down"
            else:
                change_direction = "stable"

        # 计算各类矛盾的变化
        current_by_type = self._summarize_by_type(current_contradictions)
        previous_by_type = self._summarize_by_type(previous_contradictions)

        type_changes = {}
        all_types = set(current_by_type.keys()) | set(previous_by_type.keys())
        for t in all_types:
            curr = current_by_type.get(t, 0)
            prev = previous_by_type.get(t, 0)
            change = curr - prev
            if change != 0:
                type_changes[t] = {
                    "current": curr,
                    "previous": prev,
                    "change": change,
                }

        # 按患者变化
        current_patients = set(c.patient_id for c in current_contradictions)
        previous_patients = set(c.patient_id for c in previous_contradictions)
        new_patients = current_patients - previous_patients
        resolved_patients = previous_patients - current_patients

        return {
            "current_count": current_count,
            "previous_count": previous_count,
            "change_rate": round(change_rate, 1),
            "change_direction": change_direction,
            "current_patients": len(current_patients),
            "previous_patients": len(previous_patients),
            "new_patients_with_contradictions": len(new_patients),
            "resolved_patients": len(resolved_patients),
            "type_changes": type_changes,
        }

    def _generate_suggestion(self, c: ContradictionEvent) -> str:
        """为矛盾事件生成处理建议"""
        if c.suggestion:
            return c.suggestion

        # 基于矛盾类型和风险等级的默认建议
        if c.risk_level == RiskLevel.CRITICAL:
            prefix = "【危急】立即核实处理："
        elif c.risk_level == RiskLevel.HIGH:
            prefix = "【高风险】优先核实："
        elif c.risk_level == RiskLevel.MEDIUM:
            prefix = "【中风险】建议核实："
        else:
            prefix = "【提示】注意："

        # 基于矛盾类型的建议
        type_suggestions = {
            ContradictionType.DIET_MEDICATION: "确认饮食医嘱与输液内容是否匹配，必要时调整",
            ContradictionType.ACTIVITY_MEDICATION: "确认活动医嘱与护理诊断是否一致，必要时重新评估",
            ContradictionType.MONITORING_MEDICATION: "确认监测医嘱与护理计划是否对应，必要时补充",
            ContradictionType.DIET_ACTIVITY: "确认饮食与活动医嘱的协调性",
            ContradictionType.MEDICATION_MEDICATION: "确认用药方案的合理性",
            ContradictionType.UNKNOWN: "请人工核实该矛盾情况",
        }

        suggestion = type_suggestions.get(c.contradiction_type, "请核实相关医嘱一致性")
        return f"{prefix}{suggestion}"

    def to_json(
        self, report: ContradictionReport, indent: int = 2
    ) -> str:
        """
        导出报告为 JSON 格式字符串

        Args:
            report: 矛盾报告对象
            indent: JSON 缩进空格数

        Returns:
            JSON 格式字符串
        """
        data = report.to_dict()
        return json.dumps(data, ensure_ascii=False, indent=indent)

    def to_markdown(
        self, report: ContradictionReport, verbose: bool = False
    ) -> str:
        """
        导出报告为 Markdown 格式

        Args:
            report: 矛盾报告对象
            verbose: 是否显示详细信息（包括每条矛盾的详细描述）

        Returns:
            Markdown 格式字符串
        """
        lines = []

        # 标题
        lines.append("# 医护记录一致性矛盾检测报告")
        lines.append("")
        lines.append(f"**报告编号**: {report.report_id}")
        lines.append(f"**生成时间**: {report.generated_time.strftime('%Y-%m-%d %H:%M:%S')}")
        if report.start_time:
            lines.append(f"**统计周期**: {report.start_time.strftime('%Y-%m-%d')} ~ {report.end_time.strftime('%Y-%m-%d') if report.end_time else '至今'}")
        lines.append("")

        # 概览
        lines.append("## 一、概览")
        lines.append("")
        lines.append("| 指标 | 数值 |")
        lines.append("|------|------|")
        lines.append(f"| 受检患者数 | {report.total_patients} |")
        lines.append(f"| 矛盾事件总数 | {report.total_contradictions} |")
        critical_count = report.summary_by_risk.get("critical", 0)
        high_count = report.summary_by_risk.get("high", 0)
        lines.append(f"| 危急/高风险事件 | {critical_count + high_count} |")
        lines.append("")

        # 风险分布
        lines.append("### 风险等级分布")
        lines.append("")
        if report.summary_by_risk:
            risk_emoji = {
                "critical": "🔴",
                "high": "🟠",
                "medium": "🟡",
                "low": "🟢",
                "info": "🔵",
            }
            lines.append("| 风险等级 | 数量 |")
            lines.append("|----------|------|")
            for level, count in report.summary_by_risk.items():
                emoji = risk_emoji.get(level, "⚪")
                lines.append(f"| {emoji} {level.upper()} | {count} |")
        else:
            lines.append("*无矛盾事件*")
        lines.append("")

        # 矛盾类型分布
        lines.append("### 矛盾类型分布")
        lines.append("")
        if report.summary_by_type:
            lines.append("| 矛盾类型 | 数量 |")
            lines.append("|----------|------|")
            type_names = {
                "diet_medication": "饮食-用药矛盾",
                "activity_medication": "活动-用药矛盾",
                "monitoring_medication": "监测-用药矛盾",
                "diet_activity": "饮食-活动矛盾",
                "medication_medication": "用药-用药矛盾",
                "diet_disease": "饮食-疾病矛盾",
                "activity_disease": "活动-疾病矛盾",
                "unknown": "未知类型",
            }
            for ctype, count in report.summary_by_type.items():
                name = type_names.get(ctype, ctype)
                lines.append(f"| {name} | {count} |")
        else:
            lines.append("*无矛盾事件*")
        lines.append("")

        # 科室分布
        if report.summary_by_department:
            lines.append("### 科室分布")
            lines.append("")
            lines.append("| 科室 | 矛盾数 |")
            lines.append("|------|--------|")
            for dept, count in report.summary_by_department.items():
                lines.append(f"| {dept} | {count} |")
            lines.append("")

        # 患者维度统计
        if report.summary_by_patient:
            lines.append("### 患者维度统计")
            lines.append("")
            lines.append("| 患者ID | 矛盾数 | 危急 | 高 | 中 | 低 | 提示 | 主要类型 |")
            lines.append("|--------|--------|------|----|----|----|----|--------|")
            type_names = {
                "diet_medication": "饮食-用药",
                "activity_medication": "活动-用药",
                "monitoring_medication": "监测-用药",
                "diet_activity": "饮食-活动",
                "medication_medication": "用药-用药",
                "unknown": "未知",
            }
            for patient_id, stats in report.summary_by_patient.items():
                # 找出主要矛盾类型
                main_type = max(stats["types"].items(), key=lambda x: x[1])[0] if stats["types"] else "unknown"
                main_type_name = type_names.get(main_type, main_type)
                lines.append(
                    f"| `{patient_id}` | {stats['count']} | {stats.get('critical', 0)} | "
                    f"{stats.get('high', 0)} | {stats.get('medium', 0)} | {stats.get('low', 0)} | "
                    f"{stats.get('info', 0)} | {main_type_name} |"
                )
            lines.append("")

        # 趋势分析
        if report.trend:
            lines.append("### 矛盾趋势分析")
            lines.append("")
            trend = report.trend
            direction_emoji = {
                "up": "📈",
                "down": "📉",
                "stable": "➡️",
            }
            emoji = direction_emoji.get(trend["change_direction"], "➡️")

            lines.append(f"**与上期对比**: {emoji} {trend['change_rate']:+.1f}% ")
            lines.append(f"（上期 {trend['previous_count']} 件 → 本期 {trend['current_count']} 件）")
            lines.append("")

            if trend.get("new_patients_with_contradictions", 0) > 0:
                lines.append(f"- 🆕 新增 {trend['new_patients_with_contradictions']} 位患者出现矛盾")
            if trend.get("resolved_patients", 0) > 0:
                lines.append(f"- ✅ {trend['resolved_patients']} 位患者矛盾已消除")

            # 类型变化
            type_changes = trend.get("type_changes", {})
            if type_changes:
                lines.append("")
                lines.append("**各类型矛盾变化**:")
                type_names_cn = {
                    "diet_medication": "饮食-用药",
                    "activity_medication": "活动-用药",
                    "monitoring_medication": "监测-用药",
                    "diet_activity": "饮食-活动",
                    "medication_medication": "用药-用药",
                    "diet_disease": "饮食-疾病",
                    "activity_disease": "活动-疾病",
                    "unknown": "未知",
                }
                for ctype, changes in type_changes.items():
                    cname = type_names_cn.get(ctype, ctype)
                    change = changes["change"]
                    sign = "+" if change > 0 else ""
                    lines.append(f"- {cname}: {changes['previous']} → {changes['current']} ({sign}{change})")
            lines.append("")

        # 矛盾明细
        lines.append("## 二、矛盾明细")
        lines.append("")

        if not report.contradictions:
            lines.append("*未检测到矛盾事件。*")
        else:
            # 按风险等级分组显示
            current_level = None
            for c in report.contradictions[: self.config.max_items_per_section]:
                if c.risk_level != current_level:
                    current_level = c.risk_level
                    risk_label = {
                        RiskLevel.CRITICAL: "🔴 危急风险",
                        RiskLevel.HIGH: "🟠 高风险",
                        RiskLevel.MEDIUM: "🟡 中风险",
                        RiskLevel.LOW: "🟢 低风险",
                        RiskLevel.INFO: "🔵 信息提示",
                    }.get(current_level, "⚪ 未知")
                    lines.append(f"### {risk_label}")
                    lines.append("")

                # 矛盾条目
                lines.append(f"**患者ID**: `{c.patient_id}`")
                lines.append(f"**矛盾描述**: {c.description}")
                lines.append(f"**护理诊断**: {c.nursing_diagnosis_text}")
                lines.append(f"**相关医嘱**: {c.medical_order_text}")

                if verbose:
                    lines.append(f"**矛盾原因**: {c.reason}")
                    if c.llm_reasoning:
                        lines.append(f"**LLM分析**: {c.llm_reasoning}")
                    lines.append(f"**置信度**: {c.confidence:.0%}")
                    if c.verified:
                        lines.append(f"**核实状态**: 已核实（{c.verified_by} @ {c.verified_time}）")

                suggestion = self._generate_suggestion(c)
                lines.append(f"**处理建议**: {suggestion}")
                lines.append("")

        # 页脚
        lines.append("---")
        lines.append("*本报告由医护记录一致性知识图谱检测器自动生成*")

        return "\n".join(lines)

    def save_json(
        self, report: ContradictionReport, output_path: Path
    ) -> None:
        """保存报告为 JSON 文件"""
        with open(output_path, "w", encoding=self.config.output_encoding) as f:
            f.write(self.to_json(report))

    def save_markdown(
        self, report: ContradictionReport, output_path: Path, verbose: bool = False
    ) -> None:
        """保存报告为 Markdown 文件"""
        with open(output_path, "w", encoding=self.config.output_encoding) as f:
            f.write(self.to_markdown(report, verbose=verbose))


def generate_report(
    contradictions: List[ContradictionEvent],
    report_id: Optional[str] = None,
    start_time: Optional[datetime] = None,
    end_time: Optional[datetime] = None,
    config: Optional[ReportConfig] = None,
) -> ContradictionReport:
    """
    生成矛盾报告的便捷函数

    Args:
        contradictions: 矛盾事件列表
        report_id: 报告 ID
        start_time: 统计开始时间
        end_time: 统计结束时间
        config: 报告配置

    Returns:
        ContradictionReport 对象
    """
    generator = ContradictionReportGenerator(config)
    return generator.generate(contradictions, report_id, start_time, end_time)


def generate_markdown_report(
    contradictions: List[ContradictionEvent],
    output_path: Optional[Path] = None,
    verbose: bool = False,
    report_id: Optional[str] = None,
) -> str:
    """
    生成 Markdown 格式矛盾报告的便捷函数

    Args:
        contradictions: 矛盾事件列表
        output_path: 输出文件路径（可选）
        verbose: 是否显示详细信息
        report_id: 报告 ID

    Returns:
        Markdown 格式字符串；如果指定 output_path 则保存到文件
    """
    generator = ContradictionReportGenerator()
    report = generator.generate(contradictions, report_id)

    md = generator.to_markdown(report, verbose=verbose)

    if output_path:
        generator.save_markdown(report, output_path, verbose=verbose)

    return md
