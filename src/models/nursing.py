"""
护理诊断数据模型
定义护理诊断的结构、分类和属性
"""

from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional, List
from enum import Enum


class NursingCategory(Enum):
    """护理诊断分类"""
    DIET = "diet"           # 饮食类
    ACTIVITY = "activity"   # 活动类
    MEDICATION = "medication" # 用药类
    MONITORING = "monitoring" # 监测类
    COMFORT = "comfort"     # 舒适类
    EDUCATION = "education"  # 健康教育类
    UNKNOWN = "unknown"      # 未知


class DietType(Enum):
    """饮食类型"""
    LOW_SALT = "low_salt"           # 低盐
    LOW_FAT = "low_fat"             # 低脂
    LOW_PROTEIN = "low_protein"     # 低蛋白
    LOW_SUGAR = "low_sugar"         # 低糖
    HIGH_PROTEIN = "high_protein"   # 高蛋白
    SOFT = "soft"                   # 软食
    LIQUID = "liquid"               # 流食
    FASTING = "fasting"             # 禁食
    NORMAL = "normal"               # 普食
    SPECIAL = "special"             # 特殊饮食


class ActivityType(Enum):
    """活动类型"""
    BED_REST = "bed_rest"           # 卧床休息
    ABSOLUTE_BED_REST = "absolute_bed_rest"  # 绝对卧床
    PARTIAL_BED_REST = "partial_bed_rest"    # 部分卧床
    ASSISTED_MOBILITY = "assisted_mobility"  # 协助下床活动
    INDEPENDENT_MOBILITY = "independent_mobility"  # 独立活动
    RESTRICTED = "restricted"       # 限制活动


@dataclass
class NursingDiagnosis:
    """
    护理诊断数据模型

    Attributes:
        patient_id: 患者ID
        record_id: 记录ID
        diagnosis_code: 护理诊断编码（如 NANDA 编码）
        diagnosis_text: 护理诊断文本描述
        category: 诊断分类（饮食/活动/用药/监测等）
        sub_category: 子分类（如饮食类型、活动类型）
        department: 科室
        nurse: 记录护士
        record_time: 记录时间
        start_time: 诊断开始时间
        end_time: 诊断结束时间（如有）
        related_factors: 相关因素
        expected_outcomes: 预期结果
        interventions: 护理措施
        notes: 备注
    """
    patient_id: str
    record_id: str
    diagnosis_code: str
    diagnosis_text: str
    category: NursingCategory
    sub_category: str = ""           # 如饮食类型、活动类型等
    department: str = ""
    nurse: str = ""
    record_time: datetime = field(default_factory=datetime.now)
    start_time: Optional[datetime] = None
    end_time: Optional[datetime] = None
    related_factors: List[str] = field(default_factory=list)
    expected_outcomes: str = ""
    interventions: List[str] = field(default_factory=list)
    notes: str = ""

    def to_dict(self) -> dict:
        """转换为字典格式"""
        return {
            "patient_id": self.patient_id,
            "record_id": self.record_id,
            "diagnosis_code": self.diagnosis_code,
            "diagnosis_text": self.diagnosis_text,
            "category": self.category.value,
            "sub_category": self.sub_category,
            "department": self.department,
            "nurse": self.nurse,
            "record_time": self.record_time.isoformat() if self.record_time else None,
            "start_time": self.start_time.isoformat() if self.start_time else None,
            "end_time": self.end_time.isoformat() if self.end_time else None,
            "related_factors": self.related_factors,
            "expected_outcomes": self.expected_outcomes,
            "interventions": self.interventions,
            "notes": self.notes,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "NursingDiagnosis":
        """从字典创建对象"""
        data = data.copy()
        if "category" in data and isinstance(data["category"], str):
            data["category"] = NursingCategory(data["category"])
        if "record_time" in data and isinstance(data["record_time"], str):
            data["record_time"] = datetime.fromisoformat(data["record_time"])
        if "start_time" in data and isinstance(data.get("start_time"), str):
            data["start_time"] = datetime.fromisoformat(data["start_time"])
        if "end_time" in data and isinstance(data.get("end_time"), str):
            data["end_time"] = datetime.fromisoformat(data["end_time"])
        return cls(**data)

    def get_diet_type(self) -> Optional[DietType]:
        """从诊断文本中提取饮食类型"""
        text = self.diagnosis_text.lower()
        if "低盐" in text or "低钠" in text:
            return DietType.LOW_SALT
        elif "低脂" in text:
            return DietType.LOW_FAT
        elif "低蛋白" in text:
            return DietType.LOW_PROTEIN
        elif "低糖" in text:
            return DietType.LOW_SUGAR
        elif "高蛋白" in text:
            return DietType.HIGH_PROTEIN
        elif "软食" in text:
            return DietType.SOFT
        elif "流食" in text:
            return DietType.LIQUID
        elif "禁食" in text or "空腹" in text:
            return DietType.FASTING
        elif "普食" in text or "正常饮食" in text:
            return DietType.NORMAL
        return None

    def get_activity_type(self) -> Optional[ActivityType]:
        """从诊断文本中提取活动类型"""
        text = self.diagnosis_text.lower()
        if "绝对卧床" in text or "严格卧床" in text:
            return ActivityType.ABSOLUTE_BED_REST
        elif "卧床" in text:
            return ActivityType.BED_REST
        elif "协助" in text and "活动" in text:
            return ActivityType.ASSISTED_MOBILITY
        elif "限制活动" in text:
            return ActivityType.RESTRICTED
        elif "下床" in text or "活动" in text:
            return ActivityType.INDEPENDENT_MOBILITY
        return None