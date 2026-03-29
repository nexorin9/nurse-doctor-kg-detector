"""
确定性矛盾检测规则引擎
基于映射表和业务规则，直接判定明显矛盾

支持：
1. 饮食类矛盾检测（护理'低盐饮食'→ 医嘱应无高盐输液等）
2. 活动类矛盾检测（护理'绝对卧床'→ 医嘱应有制动措施等）
3. 用药类矛盾检测（护理'监测血糖'→ 医嘱应有血糖相关药物/监测等）
4. 监测类矛盾检测
5. 规则配置化（YAML 定义规则）
6. 规则优先级和冲突处理
"""

import re
import yaml
import uuid
from pathlib import Path
from typing import List, Dict, Optional, Set
from dataclasses import dataclass, field
from enum import Enum

from src.models.nursing import NursingDiagnosis
from src.models.medical import MedicalDiagnosis
from src.models.order import MedicalOrder
from src.models.contradiction import (
    ContradictionEvent,
    ContradictionType,
    RiskLevel,
    DetectionMethod,
)
from src.mappings.nursing_diagnosis_mapper import (
    NursingDiagnosisMapper,
    MappingCategory,
)


class RulePriority(Enum):
    """规则优先级"""
    CRITICAL = 1   # 最高优先级
    HIGH = 2
    MEDIUM = 3
    LOW = 4
    INFO = 5       # 最低优先级


# 优先级映射：映射规则 severity (1-5) → RulePriority
# severity 5 最严重 → CRITICAL，severity 1 最轻 → INFO
_SEVERITY_TO_PRIORITY = {
    5: RulePriority.CRITICAL,
    4: RulePriority.HIGH,
    3: RulePriority.MEDIUM,
    2: RulePriority.LOW,
    1: RulePriority.INFO,
}

# 矛盾类型映射：MappingCategory → ContradictionType
_CATEGORY_TO_CONTRADICTION_TYPE = {
    MappingCategory.DIET: ContradictionType.DIET_MEDICATION,
    MappingCategory.ACTIVITY: ContradictionType.ACTIVITY_MEDICATION,
    MappingCategory.MEDICATION: ContradictionType.MONITORING_MEDICATION,
    MappingCategory.MONITORING: ContradictionType.MONITORING_MEDICATION,
}

# 风险等级映射：severity → RiskLevel
_SEVERITY_TO_RISK_LEVEL = {
    5: RiskLevel.CRITICAL,
    4: RiskLevel.HIGH,
    3: RiskLevel.MEDIUM,
    2: RiskLevel.LOW,
    1: RiskLevel.INFO,
}


@dataclass
class ContradictionRule:
    """
    矛盾检测规则

    Attributes:
        rule_id: 规则唯一标识
        name: 规则名称
        description: 规则描述
        nursing_keywords: 护理诊断关键词列表
        forbidden_patterns: 禁忌医嘱模式（正则表达式列表）
        expected_patterns: 期望医嘱模式列表
        contradiction_type: 矛盾类型
        risk_level: 风险等级
        priority: 规则优先级
        enabled: 规则是否启用
        category: 映射类别
    """
    rule_id: str
    name: str
    description: str
    nursing_keywords: List[str]
    forbidden_patterns: List[str]
    expected_patterns: List[str] = field(default_factory=list)
    contradiction_type: ContradictionType = ContradictionType.UNKNOWN
    risk_level: RiskLevel = RiskLevel.MEDIUM
    priority: RulePriority = RulePriority.MEDIUM
    enabled: bool = True
    category: MappingCategory = MappingCategory.MONITORING

    def match_nursing(self, nursing_text: str) -> bool:
        """检查护理诊断文本是否匹配此规则"""
        text_lower = nursing_text.lower()
        return any(keyword.lower() in text_lower for keyword in self.nursing_keywords)

    def match_forbidden_order(self, order_text: str) -> bool:
        """检查医嘱是否匹配禁忌模式"""
        text_lower = order_text.lower()
        for pattern in self.forbidden_patterns:
            try:
                if re.search(pattern.lower(), text_lower):
                    return True
            except re.error:
                # 如果正则表达式无效，当作普通字符串匹配
                if pattern.lower() in text_lower:
                    return True
        return False

    def match_expected_order(self, order_text: str) -> bool:
        """检查医嘱是否匹配期望模式"""
        if not self.expected_patterns:
            return True
        text_lower = order_text.lower()
        for pattern in self.expected_patterns:
            try:
                if re.search(pattern.lower(), text_lower):
                    return True
            except re.error:
                if pattern.lower() in text_lower:
                    return True
        return False


class ContradictionRuleEngine:
    """
    矛盾检测规则引擎

    核心功能：
    1. 加载和管理矛盾检测规则
    2. 检测护理诊断与医嘱之间的矛盾
    3. 支持规则优先级和冲突处理
    4. 生成矛盾事件列表
    """

    def __init__(self, config_path: Optional[Path] = None):
        """
        初始化规则引擎

        Args:
            config_path: YAML 配置文件路径，默认为 None（使用内置规则）
        """
        self.rules: List[ContradictionRule] = []
        self._rules_by_category: Dict[MappingCategory, List[ContradictionRule]] = {}
        self._rules_by_priority: Dict[RulePriority, List[ContradictionRule]] = {}
        self._mapper = NursingDiagnosisMapper()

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
            try:
                rule = ContradictionRule(
                    rule_id=rule_data["rule_id"],
                    name=rule_data.get("name", rule_data["rule_id"]),
                    description=rule_data.get("description", ""),
                    nursing_keywords=rule_data.get("nursing_keywords", []),
                    forbidden_patterns=rule_data.get("forbidden_patterns", []),
                    expected_patterns=rule_data.get("expected_patterns", []),
                    contradiction_type=ContradictionType(
                        rule_data.get("contradiction_type", "unknown")
                    ),
                    risk_level=RiskLevel(rule_data.get("risk_level", "medium")),
                    priority=RulePriority(rule_data.get("priority", "medium")),
                    enabled=rule_data.get("enabled", True),
                    category=MappingCategory(rule_data.get("category", "monitoring")),
                )
                self.rules.append(rule)
            except (ValueError, KeyError):
                # 跳过无效规则
                continue

    def _init_builtin_rules(self) -> None:
        """初始化内置矛盾检测规则"""

        # ========== 饮食类矛盾检测规则 ==========

        # 规则1：低盐/低钠饮食 → 高盐输液
        self.rules.append(ContradictionRule(
            rule_id="DIET_001",
            name="低盐饮食 vs 高盐输液",
            description="护理记录'低盐/低钠饮食'，但医嘱包含高盐输液（如500ml生理盐水）",
            nursing_keywords=["低盐", "低钠", "限盐", "少盐", "限钠"],
            forbidden_patterns=[
                r"0\.9%.*氯化钠.*500ml",
                r"ns.*500",
                r"生理盐水.*500ml",
                r"浓氯化钠",
                r"10%.*氯化钠",
                r"3%.*氯化钠",
                r"乳酸钠林格",
                r"高盐",
            ],
            contradiction_type=ContradictionType.DIET_MEDICATION,
            risk_level=RiskLevel.HIGH,
            priority=RulePriority.HIGH,
            category=MappingCategory.DIET,
        ))

        # 规则2：糖尿病饮食/低糖饮食 → 糖水输液
        self.rules.append(ContradictionRule(
            rule_id="DIET_004",
            name="糖尿病饮食 vs 糖水输液",
            description="护理记录'糖尿病饮食/低糖饮食'，但医嘱包含糖水输液",
            nursing_keywords=["糖尿病饮食", "低糖", "限糖", "糖尿病", "降糖饮食"],
            forbidden_patterns=[
                r"5%.*葡萄糖",
                r"10%.*葡萄糖",
                r"25%.*葡萄糖",
                r"50%.*葡萄糖",
                r"5%gs",
                r"10%gs",
                r"葡萄糖氯化钠.*500",
                r"gns.*500",
                r"5%.*糖盐水",
            ],
            contradiction_type=ContradictionType.DIET_MEDICATION,
            risk_level=RiskLevel.HIGH,
            priority=RulePriority.HIGH,
            category=MappingCategory.DIET,
        ))

        # 规则3：低脂饮食 → 脂肪乳剂
        self.rules.append(ContradictionRule(
            rule_id="DIET_002",
            name="低脂饮食 vs 脂肪乳",
            description="护理记录'低脂饮食'，但医嘱包含脂肪乳剂",
            nursing_keywords=["低脂", "限脂", "少油", "低油"],
            forbidden_patterns=[
                r"脂肪乳",
                r"丙泊酚",
                r"力文",
                r"力期间",
                r"20%.*脂肪乳",
                r"intralipid",
            ],
            contradiction_type=ContradictionType.DIET_MEDICATION,
            risk_level=RiskLevel.MEDIUM,
            priority=RulePriority.MEDIUM,
            category=MappingCategory.DIET,
        ))

        # 规则4：低蛋白饮食 → 高蛋白营养液
        self.rules.append(ContradictionRule(
            rule_id="DIET_003",
            name="低蛋白饮食 vs 高蛋白营养",
            description="护理记录'低蛋白饮食'，但医嘱包含高蛋白营养液",
            nursing_keywords=["低蛋白", "限蛋白", "少蛋白"],
            forbidden_patterns=[
                r"高蛋白",
                r"蛋白粉",
                r"瑞高",
                r"瑞代",
                r"10%.*复方氨基酸",
                r"15%.*复方氨基酸",
            ],
            contradiction_type=ContradictionType.DIET_MEDICATION,
            risk_level=RiskLevel.MEDIUM,
            priority=RulePriority.MEDIUM,
            category=MappingCategory.DIET,
        ))

        # 规则5：禁食/流食 → 普食相关医嘱
        self.rules.append(ContradictionRule(
            rule_id="DIET_005",
            name="禁食 vs 经口进食",
            description="护理记录'禁食/流食'，但医嘱包含普食相关医嘱",
            nursing_keywords=["禁食", "空腹", "胃肠减压", "鼻饲流食"],
            forbidden_patterns=[
                r"普食",
                r"正常饮食",
                r"软食",
                r"半流食",
                r"鼓励进食",
                r"经口进食",
                r"口服",
            ],
            contradiction_type=ContradictionType.DIET_MEDICATION,
            risk_level=RiskLevel.CRITICAL,
            priority=RulePriority.CRITICAL,
            category=MappingCategory.DIET,
        ))

        # ========== 活动类矛盾检测规则 ==========

        # 规则10：绝对卧床 → 下床活动
        self.rules.append(ContradictionRule(
            rule_id="ACTIVITY_001",
            name="绝对卧床 vs 下床活动",
            description="护理记录'绝对卧床/制动'，但医嘱包含下床活动相关医嘱",
            nursing_keywords=["绝对卧床", "严格卧床", "禁止下床", "制动", "强迫卧床"],
            forbidden_patterns=[
                r"下床",
                r"离床",
                r"活动",
                r"步行",
                r"行走",
                r"扶助.*活动",
                r"协助.*活动",
            ],
            contradiction_type=ContradictionType.ACTIVITY_MEDICATION,
            risk_level=RiskLevel.CRITICAL,
            priority=RulePriority.CRITICAL,
            category=MappingCategory.ACTIVITY,
        ))

        # 规则11：卧床休息 → 下床步行
        self.rules.append(ContradictionRule(
            rule_id="ACTIVITY_002",
            name="卧床休息 vs 下床步行",
            description="护理记录'卧床休息'，但医嘱包含下床步行相关医嘱",
            nursing_keywords=["卧床", "卧床休息", "床上休息", "绝对卧床"],
            forbidden_patterns=[
                r"下床",
                r"离床",
                r"步行.*走廊",
                r"行走",
            ],
            contradiction_type=ContradictionType.ACTIVITY_MEDICATION,
            risk_level=RiskLevel.MEDIUM,
            priority=RulePriority.MEDIUM,
            category=MappingCategory.ACTIVITY,
        ))

        # 规则12：心衰/限制活动 → 剧烈活动
        self.rules.append(ContradictionRule(
            rule_id="ACTIVITY_003",
            name="心衰限制活动 vs 剧烈活动",
            description="护理记录'限制活动'或心衰患者，但医嘱包含可能增加心脏负荷的活动",
            nursing_keywords=["限制活动", "避免剧烈活动", "减少活动", "心衰", "心功能不全", "心功能II级", "心功能III级"],
            forbidden_patterns=[
                r"剧烈活动",
                r"重体力",
                r"跑步",
                r"负重",
                r"爬楼",
            ],
            contradiction_type=ContradictionType.ACTIVITY_MEDICATION,
            risk_level=RiskLevel.MEDIUM,
            priority=RulePriority.MEDIUM,
            category=MappingCategory.ACTIVITY,
        ))

        # ========== 用药类矛盾检测规则 ==========

        # 规则20：使用利尿剂 → 缺少出入量记录
        self.rules.append(ContradictionRule(
            rule_id="MEDICATION_003",
            name="利尿剂 vs 缺少出入量记录",
            description="护理记录使用利尿剂，但缺少出入量记录相关护理医嘱",
            nursing_keywords=["利尿剂", "呋塞米", "氢氯噻嗪", "螺内酯", "托拉塞米", "布美他尼"],
            expected_patterns=[
                r"出入量",
                r"记录.*入量",
                r"记录.*出量",
                r"尿量",
                r"出量",
            ],
            forbidden_patterns=[],
            contradiction_type=ContradictionType.MONITORING_MEDICATION,
            risk_level=RiskLevel.MEDIUM,
            priority=RulePriority.MEDIUM,
            category=MappingCategory.MEDICATION,
        ))

        # 规则21：抗凝药 → 缺少凝血监测
        self.rules.append(ContradictionRule(
            rule_id="MEDICATION_004",
            name="抗凝药 vs 缺少凝血监测",
            description="护理记录使用抗凝药物，但缺少凝血功能监测相关医嘱",
            nursing_keywords=["抗凝", "华法林", "肝素", "低分子肝素", "利伐沙班", "达比加群", "阿哌沙班"],
            expected_patterns=[
                r"凝血",
                r"出血",
                r"血常规",
                r"inr",
                r" INR ",
                r"凝血功能",
            ],
            forbidden_patterns=[],
            contradiction_type=ContradictionType.MONITORING_MEDICATION,
            risk_level=RiskLevel.HIGH,
            priority=RulePriority.HIGH,
            category=MappingCategory.MEDICATION,
        ))

        # 规则22：胰岛素/降糖药 → 缺少血糖监测
        self.rules.append(ContradictionRule(
            rule_id="MEDICATION_001",
            name="降糖药 vs 缺少血糖监测",
            description="护理记录使用降糖药物，但缺少血糖监测相关护理指导",
            nursing_keywords=["胰岛素", "降糖", "二甲双胍", "格列齐特", "格列美脲", "阿卡波糖", "吡格列酮", "利拉鲁肽"],
            expected_patterns=[
                r"血糖",
                r"低血糖",
                r"血糖监测",
                r"监测血糖",
            ],
            forbidden_patterns=[],
            contradiction_type=ContradictionType.MONITORING_MEDICATION,
            risk_level=RiskLevel.MEDIUM,
            priority=RulePriority.MEDIUM,
            category=MappingCategory.MEDICATION,
        ))

        # 规则23：使用抗生素 → 缺少感染指标监测
        self.rules.append(ContradictionRule(
            rule_id="MEDICATION_005",
            name="抗生素 vs 缺少感染监测",
            description="护理记录使用抗生素，但缺少感染指标监测相关医嘱",
            nursing_keywords=["抗生素", "抗菌药", "头孢", "青霉素", "喹诺酮", "碳青霉烯", "阿奇霉素", "左氧氟沙星"],
            expected_patterns=[
                r"体温",
                r"血常规",
                r"crp",
                r"pct",
                r"感染指标",
                r"白细胞",
            ],
            forbidden_patterns=[],
            contradiction_type=ContradictionType.MONITORING_MEDICATION,
            risk_level=RiskLevel.LOW,
            priority=RulePriority.LOW,
            category=MappingCategory.MEDICATION,
        ))

        # ========== 监测类矛盾检测规则 ==========

        # 规则30：要求记录出入量 → 缺少出入量统计安排
        self.rules.append(ContradictionRule(
            rule_id="MONITORING_001",
            name="记录出入量 vs 无出入量安排",
            description="护理记录要求'记录出入量'，但医嘱中无出入量统计相关安排",
            nursing_keywords=["记录出入量", "出入量记录", "出入量统计", "记录出量", "记录入量"],
            expected_patterns=[
                r"出入量",
                r"出量",
                r"入量",
                r"尿量",
                r"引流量",
            ],
            forbidden_patterns=[],
            contradiction_type=ContradictionType.MONITORING_MEDICATION,
            risk_level=RiskLevel.LOW,
            priority=RulePriority.LOW,
            category=MappingCategory.MONITORING,
        ))

        # 规则31：心电监护 → 无心脏相关诊断或药物依据
        self.rules.append(ContradictionRule(
            rule_id="MONITORING_002",
            name="心电监护 vs 无心脏指征",
            description="护理记录'心电监护'，但无明确的心脏相关诊断或药物依据",
            nursing_keywords=["心电监护", "心电监测", "心监护", "持续心电"],
            expected_patterns=[
                r"心电",
                r"心率",
                r"血压",
                r"血氧",
                r"心脏",
                r"心内科",
                r"胺碘酮",
                r"洋地黄",
                r"多巴胺",
                r"硝酸甘油",
            ],
            forbidden_patterns=[],
            contradiction_type=ContradictionType.MONITORING_MEDICATION,
            risk_level=RiskLevel.LOW,
            priority=RulePriority.LOW,
            category=MappingCategory.MONITORING,
        ))

        # 规则32：24小时尿量记录 → 无肾脏或心脏疾病指征
        self.rules.append(ContradictionRule(
            rule_id="MONITORING_003",
            name="记24h尿量 vs 无肾/心疾病指征",
            description="护理记录'记24小时尿量'，但无相关肾脏或心脏疾病诊断支持",
            nursing_keywords=["记24小时尿量", "24小时尿", "尿量记录", "精确尿量"],
            expected_patterns=[
                r"肾",
                r"泌尿",
                r"心衰",
                r"肾衰",
                r"水肿",
                r"肾功能",
            ],
            forbidden_patterns=[],
            contradiction_type=ContradictionType.MONITORING_MEDICATION,
            risk_level=RiskLevel.LOW,
            priority=RulePriority.LOW,
            category=MappingCategory.MONITORING,
        ))

        # 规则33：高频血压监测 → 无危重/术后指征
        self.rules.append(ContradictionRule(
            rule_id="MONITORING_004",
            name="高频血压监测 vs 无危重指征",
            description="护理记录'每小时测血压'，但无危重/术后/休克等明确指征",
            nursing_keywords=["每小时测血压", "血压监测", "持续血压", "有创血压", "q1h血压"],
            expected_patterns=[
                r"危重",
                r"术后",
                r"休克",
                r"出血",
                r"麻醉",
                r"血管活性",
                r"多巴胺",
                r"去甲肾上腺素",
                r"硝普钠",
            ],
            forbidden_patterns=[],
            contradiction_type=ContradictionType.MONITORING_MEDICATION,
            risk_level=RiskLevel.LOW,
            priority=RulePriority.LOW,
            category=MappingCategory.MONITORING,
        ))

    def _rebuild_index(self) -> None:
        """重建规则索引"""
        self._rules_by_category = {}
        self._rules_by_priority = {}

        for rule in self.rules:
            # 按类别索引
            if rule.category not in self._rules_by_category:
                self._rules_by_category[rule.category] = []
            self._rules_by_category[rule.category].append(rule)

            # 按优先级索引
            if rule.priority not in self._rules_by_priority:
                self._rules_by_priority[rule.priority] = []
            self._rules_by_priority[rule.priority].append(rule)

    def get_matching_rules(
        self, nursing_diagnosis: NursingDiagnosis
    ) -> List[ContradictionRule]:
        """获取护理诊断匹配的所有规则"""
        matched = []
        for rule in self.rules:
            if rule.enabled and rule.match_nursing(nursing_diagnosis.diagnosis_text):
                matched.append(rule)
        # 按优先级排序（优先级数值小的先）
        matched.sort(key=lambda r: r.priority.value)
        return matched

    def get_rules_by_category(
        self, category: MappingCategory
    ) -> List[ContradictionRule]:
        """获取指定类别的所有规则"""
        return self._rules_by_category.get(category, [])

    def detect_contradictions(
        self,
        nursing_diagnoses: List[NursingDiagnosis],
        medical_orders: List[MedicalOrder],
        medical_diagnoses: Optional[List[MedicalDiagnosis]] = None,
    ) -> List[ContradictionEvent]:
        """
        检测护理诊断与医嘱之间的矛盾

        Args:
            nursing_diagnoses: 护理诊断列表
            medical_orders: 医嘱列表
            medical_diagnoses: 医疗诊断列表（可选，用于辅助判断）

        Returns:
            矛盾事件列表
        """
        contradictions: List[ContradictionEvent] = []
        contradiction_ids: Set[str] = set()  # 用于去重

        # 按患者分组
        nursing_by_patient: Dict[str, List[NursingDiagnosis]] = {}
        for nd in nursing_diagnoses:
            pid = nd.patient_id
            if pid not in nursing_by_patient:
                nursing_by_patient[pid] = []
            nursing_by_patient[pid].append(nd)

        orders_by_patient: Dict[str, List[MedicalOrder]] = {}
        for mo in medical_orders:
            pid = mo.patient_id
            if pid not in orders_by_patient:
                orders_by_patient[pid] = []
            orders_by_patient[pid].append(mo)

        for pid in nursing_by_patient:
            if pid not in orders_by_patient:
                continue

            patient_orders = orders_by_patient[pid]

            for nursing in nursing_by_patient[pid]:
                # 获取匹配的规则
                matching_rules = self.get_matching_rules(nursing)

                for rule in matching_rules:
                    # 检测禁忌模式
                    for order in patient_orders:
                        if rule.match_forbidden_order(order.order_text):
                            # 构建唯一 ID 避免重复
                            unique_id = f"{pid}:{nursing.record_id}:{order.order_id}:{rule.rule_id}"
                            if unique_id in contradiction_ids:
                                continue
                            contradiction_ids.add(unique_id)

                            # 获取建议
                            suggestion = self._generate_suggestion(rule, nursing, order)

                            event = ContradictionEvent(
                                patient_id=pid,
                                contradiction_id=str(uuid.uuid4()),
                                contradiction_type=rule.contradiction_type,
                                risk_level=rule.risk_level,
                                detection_method=DetectionMethod.RULE_ENGINE,
                                nursing_diagnosis_text=nursing.diagnosis_text,
                                medical_order_text=order.order_text,
                                description=rule.description,
                                reason=f"护理诊断'{nursing.diagnosis_text}'与医嘱'{order.order_text}'存在矛盾（规则：{rule.name}）",
                                suggestion=suggestion,
                                confidence=1.0,  # 规则引擎置信度为1.0
                            )
                            contradictions.append(event)

                    # 检测期望模式缺失（用于监测类规则）
                    if rule.expected_patterns:
                        has_expected = any(
                            rule.match_expected_order(order.order_text)
                            for order in patient_orders
                        )
                        if not has_expected:
                            unique_id = f"{pid}:{nursing.record_id}:missing:{rule.rule_id}"
                            if unique_id not in contradiction_ids:
                                contradiction_ids.add(unique_id)
                                event = ContradictionEvent(
                                    patient_id=pid,
                                    contradiction_id=str(uuid.uuid4()),
                                    contradiction_type=rule.contradiction_type,
                                    risk_level=rule.risk_level,
                                    detection_method=DetectionMethod.RULE_ENGINE,
                                    nursing_diagnosis_text=nursing.diagnosis_text,
                                    description=rule.description,
                                    reason=f"护理诊断'{nursing.diagnosis_text}'要求但医嘱中无对应监测/护理安排（规则：{rule.name}）",
                                    suggestion=self._generate_suggestion_for_missing(
                                        rule, nursing
                                    ),
                                    confidence=1.0,
                                )
                                contradictions.append(event)

        # 按风险等级排序
        contradictions.sort(key=lambda c: c.get_risk_score(), reverse=True)
        return contradictions

    def _generate_suggestion(
        self, rule: ContradictionRule, nursing: NursingDiagnosis, order: MedicalOrder
    ) -> str:
        """生成处理建议"""
        suggestions = []

        # 基于规则名称的建议
        if "低盐" in rule.name and "高盐" in rule.name:
            suggestions.append("确认是否需要高盐输液，如确需应提前告知护理人员调整饮食医嘱")
        elif "糖尿病" in rule.name and "糖水" in rule.name:
            suggestions.append("如需输液应使用0.9%生理盐水或糖盐水，配液时加入适量胰岛素")
        elif "绝对卧床" in rule.name and "下床" in rule.name:
            suggestions.append("绝对卧床患者不应有下床活动医嘱，确认是否为错误医嘱")
        elif "禁食" in rule.name and "经口" in rule.name:
            suggestions.append("确认患者是否可以进食，如需进食应先停止禁食医嘱")
        elif "利尿剂" in rule.name:
            suggestions.append("使用利尿剂应记录出入量，监测电解质平衡")
        elif "抗凝" in rule.name:
            suggestions.append("抗凝药物使用应配合凝血功能监测，警惕出血风险")
        elif "降糖" in rule.name:
            suggestions.append("降糖药物使用应配合血糖监测，防范低血糖风险")
        else:
            suggestions.append("请核实护理诊断与医嘱的一致性，如确有必要请联系主管医师")

        # 添加规则描述中的建议
        if rule.description:
            suggestions.insert(0, rule.description)

        return "; ".join(suggestions[:2])  # 最多返回两条建议

    def _generate_suggestion_for_missing(
        self, rule: ContradictionRule, nursing: NursingDiagnosis
    ) -> str:
        """生成期望模式缺失时的建议"""
        if rule.name and "出入量" in rule.name:
            return "确认是否需要开具出入量记录医嘱，或使用护理记录单"
        elif rule.name and "血糖" in rule.name:
            return "确认是否有内分泌科会诊意见或降糖药物医嘱"
        elif rule.name and "凝血" in rule.name:
            return "抗凝药物使用应配合凝血功能监测"
        elif rule.name and "感染" in rule.name:
            return "抗生素使用应配合感染指标监测"
        elif rule.name and "心电监护" in rule.name:
            return "确认心电监护必要性，如无明确指征可考虑降低监护级别"
        elif rule.name and "24h尿量" in rule.name:
            return "确认24小时尿量记录必要性，明确病因"
        elif rule.name and "血压监测" in rule.name:
            return "高频血压监测应限于危重、术后或血流动力学不稳定患者"
        return "请核实护理措施与医嘱的完整性"

    def detect_patient_contradictions(
        self,
        patient_id: str,
        nursing_diagnoses: List[NursingDiagnosis],
        medical_orders: List[MedicalOrder],
        medical_diagnoses: Optional[List[MedicalDiagnosis]] = None,
    ) -> List[ContradictionEvent]:
        """检测指定患者的矛盾"""
        patient_nursing = [nd for nd in nursing_diagnoses if nd.patient_id == patient_id]
        patient_orders = [mo for mo in medical_orders if mo.patient_id == patient_id]
        patient_diagnoses = (
            [md for md in medical_diagnoses if md.patient_id == patient_id]
            if medical_diagnoses
            else None
        )
        return self.detect_contradictions(patient_nursing, patient_orders, patient_diagnoses)

    def get_statistics(self) -> Dict:
        """获取规则统计信息"""
        stats = {
            "total_rules": len(self.rules),
            "enabled_rules": len([r for r in self.rules if r.enabled]),
            "by_category": {},
            "by_priority": {},
        }

        for category in MappingCategory:
            rules = self.get_rules_by_category(category)
            if rules:
                stats["by_category"][category.value] = len(rules)

        for priority in RulePriority:
            rules = self._rules_by_priority.get(priority, [])
            if rules:
                stats["by_priority"][priority.name] = len(rules)

        return stats

    def export_to_yaml(self, output_path: Path) -> None:
        """导出规则到 YAML 文件"""
        rules_data = []
        for rule in self.rules:
            rules_data.append({
                "rule_id": rule.rule_id,
                "name": rule.name,
                "description": rule.description,
                "category": rule.category.value,
                "nursing_keywords": rule.nursing_keywords,
                "forbidden_patterns": rule.forbidden_patterns,
                "expected_patterns": rule.expected_patterns,
                "contradiction_type": rule.contradiction_type.value,
                "risk_level": rule.risk_level.value,
                "priority": rule.priority.name.lower(),
                "enabled": rule.enabled,
            })

        config = {"rules": rules_data}
        with open(output_path, "w", encoding="utf-8") as f:
            yaml.dump(config, f, allow_unicode=True, sort_keys=False)

    def get_rule_by_id(self, rule_id: str) -> Optional[ContradictionRule]:
        """根据 ID 获取规则"""
        for rule in self.rules:
            if rule.rule_id == rule_id:
                return rule
        return None

    def disable_rule(self, rule_id: str) -> bool:
        """禁用指定规则"""
        rule = self.get_rule_by_id(rule_id)
        if rule:
            rule.enabled = False
            self._rebuild_index()
            return True
        return False

    def enable_rule(self, rule_id: str) -> bool:
        """启用指定规则"""
        rule = self.get_rule_by_id(rule_id)
        if rule:
            rule.enabled = True
            self._rebuild_index()
            return True
        return False


# 全局单例
_rule_engine_instance: Optional[ContradictionRuleEngine] = None


def get_rule_engine(config_path: Optional[Path] = None) -> ContradictionRuleEngine:
    """
    获取全局规则引擎实例

    Args:
        config_path: 可选的配置文件路径

    Returns:
        ContradictionRuleEngine 实例
    """
    global _rule_engine_instance
    if _rule_engine_instance is None:
        _rule_engine_instance = ContradictionRuleEngine(config_path)
    return _rule_engine_instance
