"""
测试矛盾检测规则引擎
"""

import pytest
from datetime import datetime

from src.models.nursing import NursingDiagnosis, NursingCategory
from src.models.medical import MedicalDiagnosis, DiagnosisType
from src.models.order import MedicalOrder, OrderType
from src.models.contradiction import (
    ContradictionEvent,
    ContradictionType,
    RiskLevel,
    DetectionMethod,
)
from src.rules.contradiction_rules import (
    ContradictionRuleEngine,
    ContradictionRule,
    RulePriority,
)


class TestContradictionRule:
    """测试 ContradictionRule 类"""

    def test_match_nursing_positive(self):
        """测试匹配护理诊断关键词"""
        rule = ContradictionRule(
            rule_id="TEST_001",
            name="测试规则",
            description="测试",
            nursing_keywords=["低盐", "低钠"],
            forbidden_patterns=[],
        )
        assert rule.match_nursing("患者要求低盐饮食") is True
        assert rule.match_nursing("低钠饮食护理") is True

    def test_match_nursing_negative(self):
        """测试不匹配护理诊断关键词"""
        rule = ContradictionRule(
            rule_id="TEST_001",
            name="测试规则",
            description="测试",
            nursing_keywords=["低盐", "低钠"],
            forbidden_patterns=[],
        )
        assert rule.match_nursing("普食饮食") is False
        assert rule.match_nursing("高盐饮食") is False

    def test_match_forbidden_order_positive(self):
        """测试匹配禁忌医嘱模式"""
        rule = ContradictionRule(
            rule_id="TEST_001",
            name="测试规则",
            description="测试",
            nursing_keywords=["低盐"],
            forbidden_patterns=[r"生理盐水.*500ml", r"ns.*500"],
        )
        assert rule.match_forbidden_order("0.9% 生理盐水 500ml") is True
        assert rule.match_forbidden_order("NS 500ml 静脉滴注") is True

    def test_match_forbidden_order_negative(self):
        """测试不匹配禁忌医嘱模式"""
        rule = ContradictionRule(
            rule_id="TEST_001",
            name="测试规则",
            description="测试",
            nursing_keywords=["低盐"],
            forbidden_patterns=[r"生理盐水.*500ml"],
        )
        assert rule.match_forbidden_order("5% 葡萄糖 500ml") is False
        assert rule.match_forbidden_order("0.9% 生理盐水 250ml") is False  # 不是 500ml

    def test_match_expected_order(self):
        """测试匹配期望医嘱模式"""
        rule = ContradictionRule(
            rule_id="TEST_001",
            name="测试规则",
            description="测试",
            nursing_keywords=["利尿剂"],
            expected_patterns=[r"出入量", r"尿量"],
            forbidden_patterns=[],
        )
        assert rule.match_expected_order("记录出入量") is True
        assert rule.match_expected_order("监测尿量") is True

    def test_match_expected_order_no_patterns(self):
        """测试无期望模式时默认匹配"""
        rule = ContradictionRule(
            rule_id="TEST_001",
            name="测试规则",
            description="测试",
            nursing_keywords=["测试"],
            expected_patterns=[],
            forbidden_patterns=[],
        )
        assert rule.match_expected_order("任意医嘱") is True


class TestContradictionRuleEngine:
    """测试 ContradictionRuleEngine 类"""

    def setup_method(self):
        """每个测试方法前初始化"""
        self.engine = ContradictionRuleEngine()

    def test_init_builtin_rules(self):
        """测试内置规则初始化"""
        assert len(self.engine.rules) > 0
        # 验证至少有饮食类和活动类规则
        rule_ids = [r.rule_id for r in self.engine.rules]
        assert any("DIET" in rid for rid in rule_ids)
        assert any("ACTIVITY" in rid for rid in rule_ids)

    def test_get_rule_by_id(self):
        """测试根据 ID 获取规则"""
        rule = self.engine.get_rule_by_id("DIET_001")
        assert rule is not None
        assert rule.rule_id == "DIET_001"

        rule = self.engine.get_rule_by_id("INVALID")
        assert rule is None

    def test_enable_rule(self):
        """测试启用规则"""
        rule = self.engine.get_rule_by_id("DIET_001")
        original_enabled = rule.enabled
        self.engine.disable_rule("DIET_001")
        assert rule.enabled is False
        self.engine.enable_rule("DIET_001")
        assert rule.enabled == original_enabled

    def test_disable_rule(self):
        """测试禁用规则"""
        rule = self.engine.get_rule_by_id("DIET_001")
        self.engine.disable_rule("DIET_001")
        assert rule.enabled is False
        # 恢复
        self.engine.enable_rule("DIET_001")

    def test_get_statistics(self):
        """测试获取规则统计"""
        stats = self.engine.get_statistics()
        assert "total_rules" in stats
        assert "enabled_rules" in stats
        assert stats["total_rules"] > 0
        assert stats["enabled_rules"] > 0

    def test_get_matching_rules(self):
        """测试获取匹配的规则"""
        nursing = NursingDiagnosis(
            patient_id="P001",
            record_id="R001",
            diagnosis_code="NANDA001",
            diagnosis_text="低盐饮食",
            category=NursingCategory.DIET,
        )
        rules = self.engine.get_matching_rules(nursing)
        assert len(rules) > 0
        assert any("DIET" in r.rule_id for r in rules)

    def test_get_rules_by_category(self):
        """测试按类别获取规则"""
        from src.mappings.nursing_diagnosis_mapper import MappingCategory
        diet_rules = self.engine.get_rules_by_category(MappingCategory.DIET)
        assert len(diet_rules) > 0


class TestContradictionDetection:
    """测试矛盾检测功能"""

    def setup_method(self):
        """每个测试方法前初始化"""
        self.engine = ContradictionRuleEngine()

    def test_detect_low_salt_vs_high_salt_infusion(self):
        """测试检测低盐饮食 vs 高盐输液矛盾"""
        nursing = NursingDiagnosis(
            patient_id="P001",
            record_id="R001",
            diagnosis_code="NANDA001",
            diagnosis_text="低盐饮食",
            category=NursingCategory.DIET,
        )

        orders = [
            MedicalOrder(
                patient_id="P001",
                order_id="O001",
                order_type=OrderType.MEDICATION,
                order_text="0.9% 氯化钠注射液 500ml",
                route="静脉注射",
            ),
        ]

        contradictions = self.engine.detect_contradictions([nursing], orders)
        assert len(contradictions) > 0
        # 验证矛盾类型
        diet_contradictions = [c for c in contradictions if c.contradiction_type == ContradictionType.DIET_MEDICATION]
        assert len(diet_contradictions) > 0

    def test_detect_fasting_vs_oral_medication(self):
        """测试检测禁食 vs 口服药物矛盾"""
        nursing = NursingDiagnosis(
            patient_id="P001",
            record_id="R001",
            diagnosis_code="NANDA001",
            diagnosis_text="禁食",
            category=NursingCategory.DIET,
        )

        orders = [
            MedicalOrder(
                patient_id="P001",
                order_id="O001",
                order_type=OrderType.MEDICATION,
                order_text="口服药物",
                route="口服",
            ),
        ]

        contradictions = self.engine.detect_contradictions([nursing], orders)
        # 禁食 + 口服药物应该被检测为矛盾
        assert len(contradictions) > 0

    def test_detect_absolute_bed_rest_vs_mobility(self):
        """测试检测绝对卧床 vs 活动医嘱矛盾"""
        nursing = NursingDiagnosis(
            patient_id="P001",
            record_id="R001",
            diagnosis_code="NANDA001",
            diagnosis_text="绝对卧床",
            category=NursingCategory.ACTIVITY,
        )

        orders = [
            MedicalOrder(
                patient_id="P001",
                order_id="O001",
                order_type=OrderType.NURSING,
                order_text="协助患者下床活动",
                route="",
            ),
        ]

        contradictions = self.engine.detect_contradictions([nursing], orders)
        assert len(contradictions) > 0

    def test_no_contradiction_for_compatible_orders(self):
        """测试兼容医嘱不产生矛盾"""
        nursing = NursingDiagnosis(
            patient_id="P001",
            record_id="R001",
            diagnosis_code="NANDA001",
            diagnosis_text="低盐饮食",
            category=NursingCategory.DIET,
        )

        orders = [
            MedicalOrder(
                patient_id="P001",
                order_id="O001",
                order_type=OrderType.MEDICATION,
                order_text="5% 葡萄糖注射液 500ml",  # 不是高盐
                route="静脉注射",
            ),
        ]

        contradictions = self.engine.detect_contradictions([nursing], orders)
        # 不应有矛盾
        diet_contradictions = [c for c in contradictions if c.contradiction_type == ContradictionType.DIET_MEDICATION]
        assert len(diet_contradictions) == 0

    def test_contradiction_priority_ordering(self):
        """测试矛盾按风险等级排序"""
        nursing_diagnoses = [
            NursingDiagnosis(
                patient_id="P001",
                record_id="R001",
                diagnosis_code="NANDA001",
                diagnosis_text="禁食",  # CRITICAL 风险
                category=NursingCategory.DIET,
            ),
            NursingDiagnosis(
                patient_id="P001",
                record_id="R002",
                diagnosis_code="NANDA002",
                diagnosis_text="低盐饮食",  # HIGH 风险
                category=NursingCategory.DIET,
            ),
        ]

        orders = [
            MedicalOrder(
                patient_id="P001",
                order_id="O001",
                order_type=OrderType.MEDICATION,
                order_text="口服药物",  # 禁食 + 口服
                route="口服",
            ),
            MedicalOrder(
                patient_id="P001",
                order_id="O002",
                order_type=OrderType.MEDICATION,
                order_text="0.9% 氯化钠注射液 500ml",  # 低盐 + 高盐
                route="静脉注射",
            ),
        ]

        contradictions = self.engine.detect_contradictions(nursing_diagnoses, orders)
        assert len(contradictions) > 0
        # 第一个应该是最高风险
        assert contradictions[0].risk_level in [RiskLevel.CRITICAL, RiskLevel.HIGH]

    def test_detect_patient_contradictions(self):
        """测试检测指定患者的矛盾"""
        nursing = NursingDiagnosis(
            patient_id="P001",
            record_id="R001",
            diagnosis_code="NANDA001",
            diagnosis_text="低盐饮食",
            category=NursingCategory.DIET,
        )

        orders = [
            MedicalOrder(
                patient_id="P001",
                order_id="O001",
                order_type=OrderType.MEDICATION,
                order_text="0.9% 氯化钠注射液 500ml",
                route="静脉注射",
            ),
        ]

        contradictions = self.engine.detect_patient_contradictions("P001", [nursing], orders)
        assert len(contradictions) > 0

    def test_rule_engine_confidence(self):
        """测试规则引擎检测置信度为 1.0"""
        nursing = NursingDiagnosis(
            patient_id="P001",
            record_id="R001",
            diagnosis_code="NANDA001",
            diagnosis_text="低盐饮食",
            category=NursingCategory.DIET,
        )

        orders = [
            MedicalOrder(
                patient_id="P001",
                order_id="O001",
                order_type=OrderType.MEDICATION,
                order_text="0.9% 氯化钠注射液 500ml",
                route="静脉注射",
            ),
        ]

        contradictions = self.engine.detect_contradictions([nursing], orders)
        for c in contradictions:
            assert c.confidence == 1.0
            assert c.detection_method == DetectionMethod.RULE_ENGINE


class TestContradictionEvent:
    """测试 ContradictionEvent 模型"""

    def test_to_dict(self):
        """测试转换为字典"""
        event = ContradictionEvent(
            patient_id="P001",
            contradiction_id="C001",
            contradiction_type=ContradictionType.DIET_MEDICATION,
            risk_level=RiskLevel.HIGH,
            detection_method=DetectionMethod.RULE_ENGINE,
            nursing_diagnosis_text="低盐饮食",
            medical_order_text="0.9% 氯化钠注射液",
            description="低盐饮食 vs 高盐输液",
            reason="矛盾原因",
            suggestion="处理建议",
        )

        data = event.to_dict()
        assert data["patient_id"] == "P001"
        assert data["contradiction_type"] == "diet_medication"
        assert data["risk_level"] == "high"
        assert data["confidence"] == 1.0

    def test_from_dict(self):
        """测试从字典创建"""
        data = {
            "patient_id": "P001",
            "contradiction_id": "C001",
            "contradiction_type": "diet_medication",
            "risk_level": "high",
            "detection_method": "rule_engine",
            "nursing_diagnosis_text": "低盐饮食",
            "medical_order_text": "高盐输液",
            "detection_time": "2024-01-15T10:30:00",
        }

        event = ContradictionEvent.from_dict(data)
        assert event.patient_id == "P001"
        assert event.contradiction_type == ContradictionType.DIET_MEDICATION
        assert event.risk_level == RiskLevel.HIGH

    def test_get_risk_score(self):
        """测试获取风险分数"""
        event = ContradictionEvent(
            patient_id="P001",
            contradiction_id="C001",
            contradiction_type=ContradictionType.DIET_MEDICATION,
            risk_level=RiskLevel.CRITICAL,
            detection_method=DetectionMethod.RULE_ENGINE,
            nursing_diagnosis_text="低盐饮食",
        )
        assert event.get_risk_score() == 4  # CRITICAL = 4

        event.risk_level = RiskLevel.LOW
        assert event.get_risk_score() == 1  # LOW = 1

    def test_is_critical(self):
        """测试 is_critical 方法"""
        event = ContradictionEvent(
            patient_id="P001",
            contradiction_id="C001",
            contradiction_type=ContradictionType.DIET_MEDICATION,
            risk_level=RiskLevel.CRITICAL,
            detection_method=DetectionMethod.RULE_ENGINE,
            nursing_diagnosis_text="低盐饮食",
        )
        assert event.is_critical() is True

        event.risk_level = RiskLevel.HIGH
        assert event.is_critical() is False

    def test_needs_verification(self):
        """测试 needs_verification 方法"""
        # 规则引擎检测不需要核实
        event = ContradictionEvent(
            patient_id="P001",
            contradiction_id="C001",
            contradiction_type=ContradictionType.DIET_MEDICATION,
            risk_level=RiskLevel.HIGH,
            detection_method=DetectionMethod.RULE_ENGINE,
            nursing_diagnosis_text="低盐饮食",
        )
        assert event.needs_verification() is False

        # LLM 检测需要核实
        event.detection_method = DetectionMethod.LLM_SEMANTIC
        assert event.needs_verification() is True
        event.verified = True
        assert event.needs_verification() is False
