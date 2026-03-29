"""
医嘱数据模型
定义医疗医嘱的结构、药品信息和属性
"""

from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional
from enum import Enum


class OrderType(Enum):
    """医嘱类型"""
    MEDICATION = "medication"       # 药品医嘱
    LAB = "lab"                    # 检验医嘱
    IMAGING = "imaging"            # 检查/影像医嘱
    NURSING = "nursing"            # 护理医嘱
    DIET = "diet"                  # 饮食医嘱
    TREATMENT = "treatment"        # 治疗医嘱
    SURGERY = "surgery"            # 手术医嘱
    OTHER = "other"                # 其他


class RouteType(Enum):
    """给药途径"""
    ORAL = "oral"                  # 口服
    IV = "iv"                      # 静脉注射
    IM = "im"                      # 肌肉注射
    SC = "sc"                     # 皮下注射
    ID = "id"                      # 皮内注射
    INHALATION = "inhalation"      # 吸入
    TOPICAL = "topical"            # 局部用药
    RECTAL = "rectal"              # 直肠给药
    SUBLINGUAL = "sublingual"      # 舌下含服
    TRANSDERMAL = "transdermal"    # 经皮给药
    OTHER = "other"                # 其他


class FrequencyType(Enum):
    """频次类型"""
    ONCE = "once"                  # 立即/一次性
    QD = "qd"                      # 每日一次
    BID = "bid"                    # 每日两次
    TID = "tid"                    # 每日三次
    QID = "qid"                    # 每日四次
    QN = "qn"                      # 每晚一次
    QH = "qh"                      # 每小时
    Q2H = "q2h"                    # 每2小时
    Q4H = "q4h"                    # 每4小时
    Q6H = "q6h"                    # 每6小时
    Q8H = "q8h"                    # 每8小时
    Q12H = "q12h"                  # 每12小时
    PRN = "prn"                    # 需要时
    STAT = "stat"                  # 立即
    OTHER = "other"                # 其他


class OrderStatus(Enum):
    """医嘱状态"""
    PENDING = "pending"            # 待执行
    EXECUTED = "executed"          # 已执行
    CANCELLED = "cancelled"        # 已取消
    SUSPENDED = "suspended"        # 暂停
    COMPLETED = "completed"         # 已完成
    OTHER = "other"                # 其他


@dataclass
class MedicalOrder:
    """
    医嘱数据模型

    Attributes:
        patient_id: 患者ID
        order_id: 医嘱ID
        order_type: 医嘱类型
        order_text: 医嘱内容文本
        generic_name: 药品通用名（如为药品医嘱）
        brand_name: 商品名（如为药品医嘱）
        dosage: 剂量
        dosage_unit: 剂量单位
        route: 给药途径
        frequency: 用药频次
        start_time: 开始时间
        end_time: 结束时间
        doctor: 开医嘱医生
        department: 科室
        executor: 执行护士
        status: 医嘱状态
        instructions: 注意事项
        notes: 备注
    """
    patient_id: str
    order_id: str
    order_type: OrderType
    order_text: str
    generic_name: str = ""
    brand_name: str = ""
    dosage: float = 0.0
    dosage_unit: str = ""
    route: str = ""
    frequency: str = ""
    start_time: datetime = field(default_factory=datetime.now)
    end_time: Optional[datetime] = None
    doctor: str = ""
    department: str = ""
    executor: str = ""
    status: OrderStatus = OrderStatus.PENDING
    instructions: str = ""
    notes: str = ""

    def to_dict(self) -> dict:
        """转换为字典格式"""
        return {
            "patient_id": self.patient_id,
            "order_id": self.order_id,
            "order_type": self.order_type.value,
            "order_text": self.order_text,
            "generic_name": self.generic_name,
            "brand_name": self.brand_name,
            "dosage": self.dosage,
            "dosage_unit": self.dosage_unit,
            "route": self.route,
            "frequency": self.frequency,
            "start_time": self.start_time.isoformat() if self.start_time else None,
            "end_time": self.end_time.isoformat() if self.end_time else None,
            "doctor": self.doctor,
            "department": self.department,
            "executor": self.executor,
            "status": self.status.value,
            "instructions": self.instructions,
            "notes": self.notes,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "MedicalOrder":
        """从字典创建对象"""
        data = data.copy()
        if "order_type" in data and isinstance(data["order_type"], str):
            data["order_type"] = OrderType(data["order_type"])
        if "status" in data and isinstance(data["status"], str):
            data["status"] = OrderStatus(data["status"])
        if "start_time" in data and isinstance(data["start_time"], str):
            data["start_time"] = datetime.fromisoformat(data["start_time"])
        if "end_time" in data and isinstance(data.get("end_time"), str):
            data["end_time"] = datetime.fromisoformat(data["end_time"])
        return cls(**data)

    def is_medication(self) -> bool:
        """判断是否为药品医嘱"""
        return self.order_type == OrderType.MEDICATION

    def is_iv_medication(self) -> bool:
        """判断是否为静脉输液医嘱"""
        return self.is_medication() and "iv" in self.route.lower() or "静脉" in self.route

    def is_high_salt_infusion(self) -> bool:
        """判断是否为高盐输液（0.9%氯化钠注射液、乳酸钠林格等）"""
        if not self.is_iv_medication():
            return False
        text = self.order_text.lower()
        name = (self.generic_name + self.brand_name).lower()
        # 高盐输液关键词
        high_salt_keywords = ["氯化钠", "生理盐水", "林格", "乳酸钠林格", "浓氯化钠"]
        return any(kw in text or kw in name for kw in high_salt_keywords)

    def get_sodium_content(self) -> float:
        """估算钠含量（g/100ml），用于高盐饮食矛盾检测"""
        if not self.is_iv_medication():
            return 0.0
        text = self.order_text
        # 0.9% 氯化钠 = 0.9g/100ml
        if "0.9%" in text or "0.9%" in text:
            return 0.9
        # 10% 氯化钠 = 10g/100ml
        if "10%" in text:
            return 10.0
        # 3% 氯化钠 = 3g/100ml
        if "3%" in text:
            return 3.0
        # 乳酸钠林格 ≈ 0.6g/100ml
        if "林格" in text:
            return 0.6
        return 0.0

    def get_infusion_volume(self) -> float:
        """获取输液量（ml）"""
        import re
        text = self.order_text
        # 匹配如 "500ml", "250 mL" 等
        match = re.search(r'(\d+(?:\.\d+)?)\s*(?:ml|mL)', text, re.IGNORECASE)
        if match:
            return float(match.group(1))
        return 0.0