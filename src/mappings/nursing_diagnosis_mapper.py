"""
护理诊断词汇映射表
实现护理诊断与医疗诊断/医嘱之间的语义映射规则

支持四类映射：
1. 饮食类：护理'低盐饮食' → 医嘱应无高盐输液等
2. 活动类：护理'绝对卧床' → 医嘱应有制动措施等
3. 用药类：护理'监测血糖' → 医嘱应有血糖相关药物/监测等
4. 监测类：护理'记录出入量' → 医嘱应有出入量记录相关医嘱等
"""

import re
import yaml
from pathlib import Path
from typing import List, Dict, Optional, Tuple
from dataclasses import dataclass, field
from enum import Enum

from src.models.nursing import NursingDiagnosis
from src.models.order import MedicalOrder


class MappingCategory(Enum):
    """映射类别"""
    DIET = "diet"           # 饮食类
    ACTIVITY = "activity"   # 活动类
    MEDICATION = "medication"  # 用药类
    MONITORING = "monitoring"  # 监测类


@dataclass
class MappingRule:
    """
    映射规则定义

    Attributes:
        rule_id: 规则唯一标识
        category: 映射类别
        nursing_keywords: 护理诊断关键词列表
        expected_order_patterns: 期望的医嘱模式（正则表达式列表）
        forbidden_order_patterns: 禁忌的医嘱模式（正则表达式列表）
        contradiction_description: 矛盾描述模板
        suggestion: 处理建议模板
        severity: 严重程度（1-5，5为最严重）
        enabled: 规则是否启用
    """
    rule_id: str
    category: MappingCategory
    nursing_keywords: List[str]
    expected_order_patterns: List[str] = field(default_factory=list)
    forbidden_order_patterns: List[str] = field(default_factory=list)
    contradiction_description: str = ""
    suggestion: str = ""
    severity: int = 3
    enabled: bool = True

    def match_nursing(self, nursing_text: str) -> bool:
        """检查护理诊断文本是否匹配此规则"""
        text_lower = nursing_text.lower()
        return any(keyword.lower() in text_lower for keyword in self.nursing_keywords)

    def match_forbidden_order(self, order_text: str) -> bool:
        """检查医嘱是否匹配禁忌模式"""
        text_lower = order_text.lower()
        for pattern in self.forbidden_order_patterns:
            if re.search(pattern.lower(), text_lower):
                return True
        return False

    def match_expected_order(self, order_text: str) -> bool:
        """检查医嘱是否匹配期望模式"""
        if not self.expected_order_patterns:
            return True  # 无期望模式时，默认匹配
        text_lower = order_text.lower()
        for pattern in self.expected_order_patterns:
            if re.search(pattern.lower(), text_lower):
                return True
        return False


class NursingDiagnosisMapper:
    """
    护理诊断词汇映射器

    核心功能：
    1. 加载和管理映射规则
    2. 将护理诊断映射到期望的医嘱模式
    3. 检测护理诊断与医嘱之间的矛盾
    4. 支持 YAML 配置扩展
    """

    def __init__(self, config_path: Optional[Path] = None):
        """
        初始化映射器

        Args:
            config_path: YAML 配置文件路径，默认为 None（使用内置规则）
        """
        self.rules: List[MappingRule] = []
        self._rules_by_category: Dict[MappingCategory, List[MappingRule]] = {}

        if config_path and config_path.exists():
            self._load_from_yaml(config_path)
        else:
            self._init_builtin_rules()

        self._rebuild_index()

    def _load_from_yaml(self, config_path: Path) -> None:
        """从 YAML 文件加载规则"""
        with open(config_path, "r", encoding="utf-8") as f:
            config = yaml.safe_load(f)

        rules_data = config.get("rules", [])
        for rule_data in rules_data:
            if not rule_data.get("enabled", True):
                continue
            rule = MappingRule(
                rule_id=rule_data["rule_id"],
                category=MappingCategory(rule_data["category"]),
                nursing_keywords=rule_data.get("nursing_keywords", []),
                expected_order_patterns=rule_data.get("expected_order_patterns", []),
                forbidden_order_patterns=rule_data.get("forbidden_order_patterns", []),
                contradiction_description=rule_data.get("contradiction_description", ""),
                suggestion=rule_data.get("suggestion", ""),
                severity=rule_data.get("severity", 3),
                enabled=rule_data.get("enabled", True),
            )
            self.rules.append(rule)

    def _init_builtin_rules(self) -> None:
        """初始化内置映射规则"""

        # ========== 饮食类规则 ==========

        # 规则1：低盐/低钠饮食 → 禁止高盐输液
        self.rules.append(MappingRule(
            rule_id="DIET_001",
            category=MappingCategory.DIET,
            nursing_keywords=["低盐", "低钠", "限盐", "少盐"],
            forbidden_order_patterns=[
                r"生理盐水.*500ml", r"ns.*500", r"0\.9%.*氯化钠.*500",
                r"高盐", r"浓钠", r"10%.*氯化钠", r"3%.*氯化钠",
            ],
            contradiction_description="护理记录'低盐/低钠饮食'，但医嘱包含高盐输液（如500ml生理盐水），可能导致钠摄入过多",
            suggestion="确认是否需要高盐输液，如确需应提前告知护理人员调整饮食医嘱",
            severity=4,
        ))

        # 规则2：低脂饮食 → 禁止脂肪乳/丙泊酚
        self.rules.append(MappingRule(
            rule_id="DIET_002",
            category=MappingCategory.DIET,
            nursing_keywords=["低脂", "限脂", "少油"],
            forbidden_order_patterns=[
                r"脂肪乳", r"丙泊酚", r"力期间", r"力文",
                r"20%.*脂肪乳", r"intralipid",
            ],
            contradiction_description="护理记录'低脂饮食'，但医嘱包含脂肪乳剂，可能影响饮食控制效果",
            suggestion="如病情需要脂肪乳，应在诊断中注明原因，并考虑调整饮食医嘱",
            severity=3,
        ))

        # 规则3：低蛋白饮食 → 禁止高蛋白营养液
        self.rules.append(MappingRule(
            rule_id="DIET_003",
            category=MappingCategory.DIET,
            nursing_keywords=["低蛋白", "限蛋白", "少蛋白"],
            forbidden_order_patterns=[
                r"高蛋白", r"蛋白粉", r"瑞高", r"瑞代",
                r"10%.*复方氨基酸", r"15%.*复方氨基酸",
            ],
            contradiction_description="护理记录'低蛋白饮食'，但医嘱包含高蛋白营养液",
            suggestion="确认是否需要高蛋白营养支持，如确需应调整饮食医嘱",
            severity=3,
        ))

        # 规则4：糖尿病饮食/低糖饮食 → 禁止糖水输液
        self.rules.append(MappingRule(
            rule_id="DIET_004",
            category=MappingCategory.DIET,
            nursing_keywords=["糖尿病饮食", "低糖", "限糖", "糖尿病", "降糖"],
            forbidden_order_patterns=[
                r"5%.*葡萄糖", r"10%.*葡萄糖", r"25%.*葡萄糖",
                r"50%.*葡萄糖", r"5%gs", r"10%gs",
                r"葡萄糖氯化钠.*500", r"gns.*500",
            ],
            contradiction_description="护理记录'糖尿病饮食/低糖饮食'，但医嘱包含糖水输液，可能导致血糖波动",
            suggestion="如需输液应使用0.9%生理盐水或糖盐水，配液时加入适量胰岛素",
            severity=4,
        ))

        # 规则5：流食/禁食 → 禁止经口进食医嘱
        self.rules.append(MappingRule(
            rule_id="DIET_005",
            category=MappingCategory.DIET,
            nursing_keywords=["流食", "禁食", "空腹", "鼻饲", "胃肠减压"],
            forbidden_order_patterns=[
                r"普食", r"正常饮食", r"软食", r"半流食",
                r"鼓励进食", r"经口进食",
            ],
            contradiction_description="护理记录'禁食/流食'，但医嘱包含普食相关医嘱",
            suggestion="确认患者是否可以进食，如需进食应先停止禁食医嘱",
            severity=5,
        ))

        # 规则6：低嘌呤饮食 → 禁止高嘌呤药物
        self.rules.append(MappingRule(
            rule_id="DIET_006",
            category=MappingCategory.DIET,
            nursing_keywords=["低嘌呤", "痛风", "高尿酸"],
            forbidden_order_patterns=[
                r"嘌呤", r"核酸", r"沙利度胺",
            ],
            contradiction_description="护理记录'低嘌呤饮食'，但医嘱包含可能增加嘌呤的药物",
            suggestion="确认药物必要性，如确需使用应加强尿酸监测",
            severity=3,
        ))

        # ========== 活动类规则 ==========

        # 规则10：绝对卧床 → 禁止活动相关医嘱
        self.rules.append(MappingRule(
            rule_id="ACTIVITY_001",
            category=MappingCategory.ACTIVITY,
            nursing_keywords=["绝对卧床", "严格卧床", "禁止下床", "制动"],
            forbidden_order_patterns=[
                r"下床", r"离床", r"活动", r"步行", r"行走",
                r"协助.*活动", r"扶助.*活动",
            ],
            contradiction_description="护理记录'绝对卧床/制动'，但医嘱包含下床活动相关医嘱",
            suggestion="绝对卧床患者不应有下床活动医嘱，确认是否为错误医嘱",
            severity=5,
        ))

        # 规则11：卧床休息 → 限制活动
        self.rules.append(MappingRule(
            rule_id="ACTIVITY_002",
            category=MappingCategory.ACTIVITY,
            nursing_keywords=["卧床", "卧床休息", "床上休息"],
            forbidden_order_patterns=[
                r"下床", r"离床", r"步行", r"行走.*走廊",
            ],
            contradiction_description="护理记录'卧床休息'，但医嘱包含下床步行相关医嘱",
            suggestion="确认患者是否可以下床活动，如需活动应调整护理级别",
            severity=3,
        ))

        # 规则12：限制活动 → 部分活动需确认
        self.rules.append(MappingRule(
            rule_id="ACTIVITY_003",
            category=MappingCategory.ACTIVITY,
            nursing_keywords=["限制活动", "避免剧烈活动", "减少活动", "心衰", "心功能不全"],
            forbidden_order_patterns=[
                r"剧烈活动", r"重体力", r"跑步", r"负重",
            ],
            contradiction_description="护理记录'限制活动'，但医嘱包含可能增加心脏负荷的活动",
            suggestion="心功能不全患者应控制活动强度，确认医嘱必要性",
            severity=3,
        ))

        # ========== 用药类规则 ==========

        # 规则20：监测血糖 → 应该有血糖相关药物或监测
        self.rules.append(MappingRule(
            rule_id="MEDICATION_001",
            category=MappingCategory.MEDICATION,
            nursing_keywords=["监测血糖", "血糖监测", "定时血糖", "胰岛素"],
            expected_order_patterns=[
                r"血糖", r"胰岛素", r"降糖", r"glucose", r"insulin",
            ],
            forbidden_order_patterns=[],
            contradiction_description="护理记录'监测血糖'，但无相关降糖药物或血糖监测医嘱",
            suggestion="确认是否有内分泌科会诊意见或降糖药物医嘱",
            severity=2,
        ))

        # 规则21：口服降糖药 → 监测低血糖
        self.rules.append(MappingRule(
            rule_id="MEDICATION_002",
            category=MappingCategory.MEDICATION,
            nursing_keywords=["口服降糖", "降糖药", "二甲双胍", "格列齐特", "阿卡波糖"],
            expected_order_patterns=[
                r"血糖", r"低血糖", r"血糖监测",
            ],
            forbidden_order_patterns=[],
            contradiction_description="护理记录口服降糖药，但缺少血糖监测相关护理指导",
            suggestion="口服降糖药应配合血糖监测，防范低血糖风险",
            severity=2,
        ))

        # 规则22：使用利尿剂 → 应有出入量记录
        self.rules.append(MappingRule(
            rule_id="MEDICATION_003",
            category=MappingCategory.MEDICATION,
            nursing_keywords=["利尿剂", "呋塞米", "氢氯噻嗪", "螺内酯", "托拉塞米"],
            expected_order_patterns=[
                r"出入量", r"记录.*入量", r"记录.*出量", r"尿量",
            ],
            forbidden_order_patterns=[],
            contradiction_description="护理记录使用利尿剂，但缺少出入量记录相关护理医嘱",
            suggestion="使用利尿剂应记录出入量，监测电解质平衡",
            severity=3,
        ))

        # 规则23：抗凝药使用 → 应有出血风险监测
        self.rules.append(MappingRule(
            rule_id="MEDICATION_004",
            category=MappingCategory.MEDICATION,
            nursing_keywords=["抗凝", "华法林", "肝素", "低分子肝素", "利伐沙班", "达比加群"],
            expected_order_patterns=[
                r"凝血", r"出血", r"血常规", r" INR ",
            ],
            forbidden_order_patterns=[],
            contradiction_description="护理记录使用抗凝药物，但缺少凝血功能监测相关医嘱",
            suggestion="抗凝药物使用应配合凝血功能监测，警惕出血风险",
            severity=4,
        ))

        # 规则24：抗生素使用 → 应有感染指标监测
        self.rules.append(MappingRule(
            rule_id="MEDICATION_005",
            category=MappingCategory.MEDICATION,
            nursing_keywords=["抗生素", "抗菌药", "头孢", "青霉素", "喹诺酮", "碳青霉烯"],
            expected_order_patterns=[
                r"体温", r"血常规", r"CRP", r"PCT", r"感染指标",
            ],
            forbidden_order_patterns=[],
            contradiction_description="护理记录使用抗生素，但缺少感染指标监测相关医嘱",
            suggestion="抗生素使用应配合感染指标监测，评估治疗效果",
            severity=2,
        ))

        # ========== 监测类规则 ==========

        # 规则30：记录出入量 → 应该有出入量统计医嘱
        self.rules.append(MappingRule(
            rule_id="MONITORING_001",
            category=MappingCategory.MONITORING,
            nursing_keywords=["记录出入量", "出入量记录", "出入量统计", "记录出量", "记录入量"],
            expected_order_patterns=[
                r"出入量", r"出量", r"入量", r"尿量", r"引流量",
            ],
            forbidden_order_patterns=[],
            contradiction_description="护理记录要求'记录出入量'，但医嘱中无出入量统计相关安排",
            suggestion="确认是否需要开具出入量记录医嘱，或使用护理记录单",
            severity=2,
        ))

        # 规则31：心电监护 → 应该有心脏相关疾病或药物
        self.rules.append(MappingRule(
            rule_id="MONITORING_002",
            category=MappingCategory.MONITORING,
            nursing_keywords=["心电监护", "心电监测", "心监护", "持续心电"],
            expected_order_patterns=[
                r"心电", r"心率", r"血压", r"血氧", r"心脏",
                r"胺碘酮", r"洋地黄", r"多巴胺", r"硝酸甘油",
            ],
            forbidden_order_patterns=[],
            contradiction_description="护理记录'心电监护'，但无明确的心脏相关诊断或药物依据",
            suggestion="确认心电监护必要性，如无明确指征可考虑降低监护级别",
            severity=2,
        ))

        # 规则32：记24小时尿量 → 应该有相关疾病指示
        self.rules.append(MappingRule(
            rule_id="MONITORING_003",
            category=MappingCategory.MONITORING,
            nursing_keywords=["记24小时尿量", "24小时尿", "尿量记录", "精确尿量"],
            expected_order_patterns=[
                r"肾", r"泌尿", r"心衰", r"肾衰", r"水肿",
            ],
            forbidden_order_patterns=[],
            contradiction_description="护理记录'记24小时尿量'，但无相关肾脏或心脏疾病诊断支持",
            suggestion="确认24小时尿量记录必要性，明确病因",
            severity=2,
        ))

        # 规则33：每小时测血压 → 应该有危重或术后指征
        self.rules.append(MappingRule(
            rule_id="MONITORING_004",
            category=MappingCategory.MONITORING,
            nursing_keywords=["每小时测血压", "血压监测", "持续血压", "有创血压"],
            expected_order_patterns=[
                r"危重", r"术后", r"休克", r"出血", r"麻醉",
                r"血管活性", r"多巴胺", r"去甲肾上腺素",
            ],
            forbidden_order_patterns=[],
            contradiction_description="护理记录'每小时测血压'，但无危重/术后/休克等明确指征",
            suggestion="高频血压监测应限于危重、术后或血流动力学不稳定患者",
            severity=2,
        ))

        # 规则34：测血糖 qid/q6h → 糖尿病或胰岛素使用
        self.rules.append(MappingRule(
            rule_id="MONITORING_005",
            category=MappingCategory.MONITORING,
            nursing_keywords=["血糖", "测血糖", "血糖监测"],
            expected_order_patterns=[
                r"糖尿病", r"胰岛素", r"降糖", r"内分泌",
            ],
            forbidden_order_patterns=[],
            contradiction_description="护理记录多次测血糖，但无糖尿病诊断或降糖药物支持",
            suggestion="确认血糖监测必要性，避免过度监测",
            severity=1,
        ))

    def _rebuild_index(self) -> None:
        """重建规则索引"""
        self._rules_by_category = {}
        for rule in self.rules:
            if rule.category not in self._rules_by_category:
                self._rules_by_category[rule.category] = []
            self._rules_by_category[rule.category].append(rule)

    def get_rules_for_nursing(self, nursing_diagnosis: NursingDiagnosis) -> List[MappingRule]:
        """
        获取护理诊断匹配的映射规则

        Args:
            nursing_diagnosis: 护理诊断对象

        Returns:
            匹配的规则列表
        """
        matched_rules = []
        for rule in self.rules:
            if rule.match_nursing(nursing_diagnosis.diagnosis_text):
                matched_rules.append(rule)
        return matched_rules

    def get_rules_by_category(self, category: MappingCategory) -> List[MappingRule]:
        """获取指定类别的所有规则"""
        return self._rules_by_category.get(category, [])

    def check_contradiction(
        self,
        nursing_diagnosis: NursingDiagnosis,
        medical_orders: List[MedicalOrder]
    ) -> List[Tuple[MappingRule, MedicalOrder, str]]:
        """
        检查护理诊断与医嘱列表之间的矛盾

        Args:
            nursing_diagnosis: 护理诊断
            medical_orders: 医嘱列表

        Returns:
            矛盾列表 [(规则, 触发矛盾的医嘱, 矛盾描述), ...]
        """
        contradictions = []
        matched_rules = self.get_rules_for_nursing(nursing_diagnosis)

        for rule in matched_rules:
            for order in medical_orders:
                # 检查禁忌模式
                if rule.match_forbidden_order(order.order_text):
                    desc = rule.contradiction_description.format(
                        nursing=nursing_diagnosis.diagnosis_text,
                        order=order.order_text,
                    )
                    contradictions.append((rule, order, desc))

        return contradictions

    def get_expected_orders(self, nursing_diagnosis: NursingDiagnosis) -> List[str]:
        """
        获取护理诊断期望的医嘱模式描述

        Args:
            nursing_diagnosis: 护理诊断

        Returns:
            期望医嘱模式描述列表
        """
        matched_rules = self.get_rules_for_nursing(nursing_diagnosis)
        expected = []
        for rule in matched_rules:
            if rule.expected_order_patterns:
                expected.extend(rule.expected_order_patterns)
        return expected

    def get_category_mapping(self, category: MappingCategory) -> Dict[str, List[str]]:
        """
        获取指定类别的完整映射关系（用于知识图谱构建）

        Args:
            category: 映射类别

        Returns:
            {护理关键词: [期望医嘱模式], 护理关键词: [禁忌医嘱模式]}
        """
        result = {}
        for rule in self.get_rules_by_category(category):
            for keyword in rule.nursing_keywords:
                result[keyword] = {
                    "expected": rule.expected_order_patterns,
                    "forbidden": rule.forbidden_order_patterns,
                    "severity": rule.severity,
                    "suggestion": rule.suggestion,
                }
        return result

    def export_to_yaml(self, output_path: Path) -> None:
        """
        导出规则到 YAML 文件

        Args:
            output_path: 输出文件路径
        """
        rules_data = []
        for rule in self.rules:
            rules_data.append({
                "rule_id": rule.rule_id,
                "category": rule.category.value,
                "nursing_keywords": rule.nursing_keywords,
                "expected_order_patterns": rule.expected_order_patterns,
                "forbidden_order_patterns": rule.forbidden_order_patterns,
                "contradiction_description": rule.contradiction_description,
                "suggestion": rule.suggestion,
                "severity": rule.severity,
                "enabled": rule.enabled,
            })

        config = {"rules": rules_data}
        with open(output_path, "w", encoding="utf-8") as f:
            yaml.dump(config, f, allow_unicode=True, sort_keys=False)

    def get_all_categories(self) -> List[MappingCategory]:
        """获取所有已注册的映射类别"""
        return list(self._rules_by_category.keys())


# 全局单例映射器
_mapper_instance: Optional[NursingDiagnosisMapper] = None


def get_mapper(config_path: Optional[Path] = None) -> NursingDiagnosisMapper:
    """
    获取全局映射器实例

    Args:
        config_path: 可选的配置文件路径

    Returns:
        NursingDiagnosisMapper 实例
    """
    global _mapper_instance
    if _mapper_instance is None:
        _mapper_instance = NursingDiagnosisMapper(config_path)
    return _mapper_instance