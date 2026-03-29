"""
矛盾事件数据模型
定义护理诊断与医疗诊断/医嘱之间矛盾的结构和属性
"""

from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional, List
from enum import Enum


class RiskLevel(Enum):
    """风险等级"""
    CRITICAL = "critical"         # 危急
    HIGH = "high"                 # 高风险
    MEDIUM = "medium"             # 中风险
    LOW = "low"                   # 低风险
    INFO = "info"                 # 信息提示


class ContradictionType(Enum):
    """矛盾类型"""
    DIET_ACTIVITY = "diet_activity"       # 饮食与活动矛盾
    DIET_MEDICATION = "diet_medication"   # 饮食与用药矛盾
    ACTIVITY_MEDICATION = "activity_medication"  # 活动与用药矛盾
    MEDICATION_MEDICATION = "medication_medication"  # 用药与用药矛盾
    MONITORING_MEDICATION = "monitoring_medication"  # 监测与用药矛盾
    DIET_DISEASE = "diet_disease"         # 饮食与疾病矛盾
    ACTIVITY_DISEASE = "activity_disease"  # 活动与疾病矛盾
    UNKNOWN = "unknown"                   # 未知/不确定


class DetectionMethod(Enum):
    """检测方法"""
    RULE_ENGINE = "rule_engine"     # 规则引擎
    LLM_SEMANTIC = "llm_semantic"  # LLM 语义分析
    UNKNOWN = "unknown"            # 未知


@dataclass
class ContradictionEvent:
    """
    矛盾事件数据模型

    Attributes:
        patient_id: 患者ID
        contradiction_id: 矛盾ID
        contradiction_type: 矛盾类型
        risk_level: 风险等级
        detection_method: 检测方法
        nursing_diagnosis: 相关护理诊断
        medical_diagnosis: 相关医疗诊断（可选）
        medical_order: 相关医嘱（可选）
        description: 矛盾描述
        reason: 矛盾原因分析
        suggestion: 处理建议
        detection_time: 检测时间
        confidence: 置信度（0-1），规则引擎为1.0，LLM为0-1
        llm_reasoning: LLM 判断理由（如果用 LLM）
        verified: 是否已人工核实
        verified_by: 核实人
        verified_time: 核实时间
        notes: 备注
    """
    patient_id: str
    contradiction_id: str
    contradiction_type: ContradictionType
    risk_level: RiskLevel
    detection_method: DetectionMethod
    nursing_diagnosis_text: str
    medical_diagnosis_text: str = ""
    medical_order_text: str = ""
    description: str = ""
    reason: str = ""
    suggestion: str = ""
    detection_time: datetime = field(default_factory=datetime.now)
    confidence: float = 1.0
    llm_reasoning: str = ""
    verified: bool = False
    verified_by: str = ""
    verified_time: Optional[datetime] = None
    notes: str = ""

    def to_dict(self) -> dict:
        """转换为字典格式"""
        return {
            "patient_id": self.patient_id,
            "contradiction_id": self.contradiction_id,
            "contradiction_type": self.contradiction_type.value,
            "risk_level": self.risk_level.value,
            "detection_method": self.detection_method.value,
            "nursing_diagnosis_text": self.nursing_diagnosis_text,
            "medical_diagnosis_text": self.medical_diagnosis_text,
            "medical_order_text": self.medical_order_text,
            "description": self.description,
            "reason": self.reason,
            "suggestion": self.suggestion,
            "detection_time": self.detection_time.isoformat() if self.detection_time else None,
            "confidence": self.confidence,
            "llm_reasoning": self.llm_reasoning,
            "verified": self.verified,
            "verified_by": self.verified_by,
            "verified_time": self.verified_time.isoformat() if self.verified_time else None,
            "notes": self.notes,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "ContradictionEvent":
        """从字典创建对象"""
        data = data.copy()
        if "contradiction_type" in data and isinstance(data["contradiction_type"], str):
            data["contradiction_type"] = ContradictionType(data["contradiction_type"])
        if "risk_level" in data and isinstance(data["risk_level"], str):
            data["risk_level"] = RiskLevel(data["risk_level"])
        if "detection_method" in data and isinstance(data["detection_method"], str):
            data["detection_method"] = DetectionMethod(data["detection_method"])
        if "detection_time" in data and isinstance(data["detection_time"], str):
            data["detection_time"] = datetime.fromisoformat(data["detection_time"])
        if "verified_time" in data and isinstance(data.get("verified_time"), str):
            data["verified_time"] = datetime.fromisoformat(data["verified_time"])
        return cls(**data)

    def get_risk_score(self) -> int:
        """获取风险分数（用于排序）"""
        risk_scores = {
            RiskLevel.CRITICAL: 4,
            RiskLevel.HIGH: 3,
            RiskLevel.MEDIUM: 2,
            RiskLevel.LOW: 1,
            RiskLevel.INFO: 0,
        }
        return risk_scores.get(self.risk_level, 0)

    def is_critical(self) -> bool:
        """是否为危急风险"""
        return self.risk_level == RiskLevel.CRITICAL

    def needs_verification(self) -> bool:
        """是否需要人工核实（LLM 检测的结果需要核实）"""
        return self.detection_method == DetectionMethod.LLM_SEMANTIC and not self.verified


@dataclass
class ContradictionReport:
    """
    矛盾报告数据模型
    汇总一段时间内的所有矛盾事件
    """
    report_id: str
    generated_time: datetime = field(default_factory=datetime.now)
    start_time: Optional[datetime] = None
    end_time: Optional[datetime] = None
    total_patients: int = 0
    total_contradictions: int = 0
    contradictions: List[ContradictionEvent] = field(default_factory=list)
    summary_by_type: dict = field(default_factory=dict)  # 按类型统计
    summary_by_risk: dict = field(default_factory=dict)  # 按风险统计
    summary_by_department: dict = field(default_factory=dict)  # 按科室统计
    summary_by_patient: dict = field(default_factory=dict)  # 按患者统计 {patient_id: {"count": int, "critical": int, "high": int, "medium": int, "low": int, "info": int, "types": dict}}
    trend: Optional[dict] = None  # 趋势分析 {"current_count": int, "previous_count": int, "change_rate": float, "change_direction": str}

    def to_dict(self) -> dict:
        """转换为字典格式"""
        return {
            "report_id": self.report_id,
            "generated_time": self.generated_time.isoformat() if self.generated_time else None,
            "start_time": self.start_time.isoformat() if self.start_time else None,
            "end_time": self.end_time.isoformat() if self.end_time else None,
            "total_patients": self.total_patients,
            "total_contradictions": self.total_contradictions,
            "contradictions": [c.to_dict() for c in self.contradictions],
            "summary_by_type": self.summary_by_type,
            "summary_by_risk": self.summary_by_risk,
            "summary_by_department": self.summary_by_department,
            "summary_by_patient": self.summary_by_patient,
            "trend": self.trend,
        }