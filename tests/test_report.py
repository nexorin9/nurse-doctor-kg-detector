"""
测试矛盾报告生成器
"""

import pytest
import json
from datetime import datetime

from src.models.contradiction import (
    ContradictionEvent,
    ContradictionReport,
    ContradictionType,
    RiskLevel,
    DetectionMethod,
)
from src.reports.contradiction_report import (
    ContradictionReportGenerator,
    ReportConfig,
    generate_report,
    generate_markdown_report,
)


class TestReportConfig:
    """测试 ReportConfig 类"""

    def test_default_config(self):
        """测试默认配置"""
        config = ReportConfig()
        assert config.include_llm_unchecked is True
        assert config.include_verified is True
        assert config.include_info is True
        assert config.min_risk_level == RiskLevel.INFO

    def test_custom_config(self):
        """测试自定义配置"""
        config = ReportConfig(
            include_llm_unchecked=False,
            min_risk_level=RiskLevel.HIGH,
        )
        assert config.include_llm_unchecked is False
        assert config.min_risk_level == RiskLevel.HIGH


class TestContradictionReportGenerator:
    """测试 ContradictionReportGenerator 类"""

    def setup_method(self):
        """每个测试方法前初始化"""
        self.generator = ContradictionReportGenerator()

    def test_generate_empty_report(self):
        """测试生成空报告"""
        report = self.generator.generate([])
        assert report.total_contradictions == 0
        assert report.total_patients == 0
        assert len(report.contradictions) == 0

    def test_generate_report_with_contradictions(self):
        """测试生成包含矛盾的报告"""
        contradictions = [
            ContradictionEvent(
                patient_id="P001",
                contradiction_id="C001",
                contradiction_type=ContradictionType.DIET_MEDICATION,
                risk_level=RiskLevel.HIGH,
                detection_method=DetectionMethod.RULE_ENGINE,
                nursing_diagnosis_text="低盐饮食",
                medical_order_text="0.9% 氯化钠注射液 500ml",
            ),
            ContradictionEvent(
                patient_id="P001",
                contradiction_id="C002",
                contradiction_type=ContradictionType.ACTIVITY_MEDICATION,
                risk_level=RiskLevel.CRITICAL,
                detection_method=DetectionMethod.RULE_ENGINE,
                nursing_diagnosis_text="绝对卧床",
                medical_order_text="协助下床活动",
            ),
        ]

        report = self.generator.generate(contradictions, report_id="TEST_001")
        assert report.total_contradictions == 2
        assert report.total_patients == 1
        assert len(report.contradictions) == 2
        # 验证按风险等级排序
        assert report.contradictions[0].risk_level == RiskLevel.CRITICAL
        assert report.contradictions[1].risk_level == RiskLevel.HIGH

    def test_generate_report_multiple_patients(self):
        """测试生成多患者报告"""
        contradictions = [
            ContradictionEvent(
                patient_id="P001",
                contradiction_id="C001",
                contradiction_type=ContradictionType.DIET_MEDICATION,
                risk_level=RiskLevel.HIGH,
                detection_method=DetectionMethod.RULE_ENGINE,
                nursing_diagnosis_text="低盐饮食",
            ),
            ContradictionEvent(
                patient_id="P002",
                contradiction_id="C002",
                contradiction_type=ContradictionType.DIET_MEDICATION,
                risk_level=RiskLevel.MEDIUM,
                detection_method=DetectionMethod.RULE_ENGINE,
                nursing_diagnosis_text="糖尿病饮食",
            ),
        ]

        report = self.generator.generate(contradictions)
        assert report.total_patients == 2
        assert report.total_contradictions == 2

    def test_filter_by_risk_level(self):
        """测试按风险等级过滤"""
        config = ReportConfig(min_risk_level=RiskLevel.MEDIUM)
        generator = ContradictionReportGenerator(config)

        contradictions = [
            ContradictionEvent(
                patient_id="P001",
                contradiction_id="C001",
                contradiction_type=ContradictionType.DIET_MEDICATION,
                risk_level=RiskLevel.HIGH,
                detection_method=DetectionMethod.RULE_ENGINE,
                nursing_diagnosis_text="低盐饮食",
            ),
            ContradictionEvent(
                patient_id="P001",
                contradiction_id="C002",
                contradiction_type=ContradictionType.DIET_MEDICATION,
                risk_level=RiskLevel.LOW,
                detection_method=DetectionMethod.RULE_ENGINE,
                nursing_diagnosis_text="高盐饮食",
            ),
        ]

        report = generator.generate(contradictions)
        assert report.total_contradictions == 1
        assert report.contradictions[0].risk_level == RiskLevel.HIGH

    def test_filter_llm_unchecked(self):
        """测试过滤 LLM 未核实"""
        config = ReportConfig(include_llm_unchecked=False)
        generator = ContradictionReportGenerator(config)

        contradictions = [
            ContradictionEvent(
                patient_id="P001",
                contradiction_id="C001",
                contradiction_type=ContradictionType.DIET_MEDICATION,
                risk_level=RiskLevel.HIGH,
                detection_method=DetectionMethod.RULE_ENGINE,  # 规则引擎检测
                nursing_diagnosis_text="低盐饮食",
            ),
            ContradictionEvent(
                patient_id="P001",
                contradiction_id="C002",
                contradiction_type=ContradictionType.DIET_MEDICATION,
                risk_level=RiskLevel.MEDIUM,
                detection_method=DetectionMethod.LLM_SEMANTIC,  # LLM 检测
                nursing_diagnosis_text="卧床",
                verified=False,  # 未核实
            ),
        ]

        report = generator.generate(contradictions)
        assert report.total_contradictions == 1

    def test_summary_by_type(self):
        """测试按类型汇总"""
        contradictions = [
            ContradictionEvent(
                patient_id="P001",
                contradiction_id="C001",
                contradiction_type=ContradictionType.DIET_MEDICATION,
                risk_level=RiskLevel.HIGH,
                detection_method=DetectionMethod.RULE_ENGINE,
                nursing_diagnosis_text="低盐饮食",
            ),
            ContradictionEvent(
                patient_id="P001",
                contradiction_id="C002",
                contradiction_type=ContradictionType.DIET_MEDICATION,
                risk_level=RiskLevel.MEDIUM,
                detection_method=DetectionMethod.RULE_ENGINE,
                nursing_diagnosis_text="糖尿病饮食",
            ),
            ContradictionEvent(
                patient_id="P001",
                contradiction_id="C003",
                contradiction_type=ContradictionType.ACTIVITY_MEDICATION,
                risk_level=RiskLevel.HIGH,
                detection_method=DetectionMethod.RULE_ENGINE,
                nursing_diagnosis_text="绝对卧床",
            ),
        ]

        report = self.generator.generate(contradictions)
        assert "diet_medication" in report.summary_by_type
        assert "activity_medication" in report.summary_by_type
        assert report.summary_by_type["diet_medication"] == 2
        assert report.summary_by_type["activity_medication"] == 1

    def test_summary_by_risk(self):
        """测试按风险等级汇总"""
        contradictions = [
            ContradictionEvent(
                patient_id="P001",
                contradiction_id="C001",
                contradiction_type=ContradictionType.DIET_MEDICATION,
                risk_level=RiskLevel.HIGH,
                detection_method=DetectionMethod.RULE_ENGINE,
                nursing_diagnosis_text="低盐饮食",
            ),
            ContradictionEvent(
                patient_id="P001",
                contradiction_id="C002",
                contradiction_type=ContradictionType.DIET_MEDICATION,
                risk_level=RiskLevel.CRITICAL,
                detection_method=DetectionMethod.RULE_ENGINE,
                nursing_diagnosis_text="禁食",
            ),
        ]

        report = self.generator.generate(contradictions)
        assert "high" in report.summary_by_risk
        assert "critical" in report.summary_by_risk
        assert report.summary_by_risk["high"] == 1
        assert report.summary_by_risk["critical"] == 1


class TestReportJSONExport:
    """测试报告 JSON 导出"""

    def setup_method(self):
        """每个测试方法前初始化"""
        self.generator = ContradictionReportGenerator()

    def test_to_json(self):
        """测试导出为 JSON"""
        contradictions = [
            ContradictionEvent(
                patient_id="P001",
                contradiction_id="C001",
                contradiction_type=ContradictionType.DIET_MEDICATION,
                risk_level=RiskLevel.HIGH,
                detection_method=DetectionMethod.RULE_ENGINE,
                nursing_diagnosis_text="低盐饮食",
            ),
        ]

        report = self.generator.generate(contradictions, report_id="TEST_001")
        json_str = self.generator.to_json(report)
        data = json.loads(json_str)

        assert data["report_id"] == "TEST_001"
        assert data["total_contradictions"] == 1
        assert len(data["contradictions"]) == 1


class TestReportMarkdownExport:
    """测试报告 Markdown 导出"""

    def setup_method(self):
        """每个测试方法前初始化"""
        self.generator = ContradictionReportGenerator()

    def test_to_markdown(self):
        """测试导出为 Markdown"""
        contradictions = [
            ContradictionEvent(
                patient_id="P001",
                contradiction_id="C001",
                contradiction_type=ContradictionType.DIET_MEDICATION,
                risk_level=RiskLevel.HIGH,
                detection_method=DetectionMethod.RULE_ENGINE,
                nursing_diagnosis_text="低盐饮食",
                medical_order_text="0.9% 氯化钠注射液 500ml",
                description="低盐饮食 vs 高盐输液",
                reason="护理诊断与医嘱矛盾",
                suggestion="确认饮食医嘱",
            ),
        ]

        report = self.generator.generate(contradictions, report_id="TEST_001")
        md = self.generator.to_markdown(report)

        assert "# 医护记录一致性矛盾检测报告" in md
        assert "TEST_001" in md
        assert "P001" in md
        assert "低盐饮食" in md

    def test_to_markdown_verbose(self):
        """测试导出为 Markdown（详细模式）"""
        contradictions = [
            ContradictionEvent(
                patient_id="P001",
                contradiction_id="C001",
                contradiction_type=ContradictionType.DIET_MEDICATION,
                risk_level=RiskLevel.HIGH,
                detection_method=DetectionMethod.RULE_ENGINE,
                nursing_diagnosis_text="低盐饮食",
                medical_order_text="0.9% 氯化钠注射液 500ml",
                reason="矛盾原因说明",
                llm_reasoning="LLM 分析理由",
                confidence=0.95,
            ),
        ]

        report = self.generator.generate(contradictions)
        md = self.generator.to_markdown(report, verbose=True)

        assert "矛盾原因" in md
        assert "LLM分析" in md
        assert "置信度" in md


class TestReportConvenienceFunctions:
    """测试便捷函数"""

    def test_generate_report_function(self):
        """测试 generate_report 函数"""
        contradictions = [
            ContradictionEvent(
                patient_id="P001",
                contradiction_id="C001",
                contradiction_type=ContradictionType.DIET_MEDICATION,
                risk_level=RiskLevel.HIGH,
                detection_method=DetectionMethod.RULE_ENGINE,
                nursing_diagnosis_text="低盐饮食",
            ),
        ]

        report = generate_report(contradictions, report_id="TEST_FUNC")
        assert report.report_id == "TEST_FUNC"
        assert report.total_contradictions == 1

    def test_generate_markdown_report_function(self):
        """测试 generate_markdown_report 函数"""
        contradictions = [
            ContradictionEvent(
                patient_id="P001",
                contradiction_id="C001",
                contradiction_type=ContradictionType.DIET_MEDICATION,
                risk_level=RiskLevel.HIGH,
                detection_method=DetectionMethod.RULE_ENGINE,
                nursing_diagnosis_text="低盐饮食",
            ),
        ]

        md = generate_markdown_report(contradictions, report_id="TEST_MD")
        assert "# 医护记录一致性矛盾检测报告" in md
        assert "TEST_MD" in md


class TestContradictionReport:
    """测试 ContradictionReport 模型"""

    def test_to_dict(self):
        """测试转换为字典"""
        report = ContradictionReport(
            report_id="TEST_001",
            total_patients=1,
            total_contradictions=1,
        )

        data = report.to_dict()
        assert data["report_id"] == "TEST_001"
        assert data["total_patients"] == 1
        assert data["total_contradictions"] == 1
