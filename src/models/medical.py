"""
医疗诊断数据模型
定义医疗诊断的结构、ICD-10编码和属性
"""

from dataclasses import dataclass, field
from datetime import datetime
from typing import List
from enum import Enum


class DiagnosisType(Enum):
    """诊断类型"""
    PRIMARY = "primary"           # 主要诊断
    SECONDARY = "secondary"       # 次要诊断
    COMPLICATION = "complication" # 并发症
    OTHER = "other"              # 其他


class ICDChapter(Enum):
    """ICD-10 章节分类"""
    INFECTIOUS = "A00-B99"           # 传染病和寄生虫病
    NEOPLASMS = "C00-D48"            # 肿瘤
    BLOOD = "D50-D89"                # 血液和免疫机制疾病
    ENDOCRINE = "E00-E90"            # 内分泌、营养和代谢疾病
    MENTAL = "F00-F99"               # 精神和行为障碍
    NERVOUS = "G00-G99"              # 神经系统疾病
    EYE = "H00-H59"                  # 眼和附器疾病
    EAR = "H60-H95"                  # 耳和乳突疾病
    CIRCULATORY = "I00-I99"          # 循环系统疾病
    RESPIRATORY = "J00-J99"          # 呼吸系统疾病
    DIGESTIVE = "K00-K93"            # 消化系统疾病
    SKIN = "L00-L99"                 # 皮肤和皮下组织疾病
    MUSCULOSKELETAL = "M00-M99"     # 肌肉骨骼系统和结缔组织疾病
    GENITOURINARY = "N00-N99"        # 泌尿生殖系统疾病
    PREGNANCY = "O00-O99"            # 妊娠、分娩和产褥期
    PERINATAL = "P00-P96"            # 起源于围生期的某些情况
    CONGENITAL = "Q00-Q99"          # 先天性畸形、变性和染色体异常
    SYMPTOMS = "R00-R99"            # 症状、体征和异常的临床和实验室发现
    INJURY = "S00-T98"              # 损伤、中毒和外因的某些其他后果
    EXTERNAL = "V00-Y98"            # 疾病和死亡的外因
    HEALTH = "Z00-Z99"               # 影响健康状态和卫生服务接触的因素


@dataclass
class MedicalDiagnosis:
    """
    医疗诊断数据模型

    Attributes:
        patient_id: 患者ID
        diagnosis_id: 诊断记录ID
        icd_code: ICD-10 编码
        diagnosis_text: 诊断文本
        diagnosis_type: 诊断类型（主要/次要/并发症等）
        chapter: ICD-10 章节
        department: 科室
        doctor: 诊断医生
        diagnosis_time: 诊断时间
        admission_diagnosis: 是否入院诊断
        main_surgery: 主手术（如有）
        complications: 并发症列表
        notes: 备注
    """
    patient_id: str
    diagnosis_id: str
    icd_code: str
    diagnosis_text: str
    diagnosis_type: DiagnosisType = DiagnosisType.PRIMARY
    chapter: str = ""
    department: str = ""
    doctor: str = ""
    diagnosis_time: datetime = field(default_factory=datetime.now)
    admission_diagnosis: bool = False
    main_surgery: str = ""
    complications: List[str] = field(default_factory=list)
    notes: str = ""

    def __post_init__(self):
        """自动推断 ICD-10 章节"""
        if not self.chapter and self.icd_code:
            self.chapter = self._infer_chapter()

    def _infer_chapter(self) -> str:
        """根据 ICD 编码推断章节"""
        if not self.icd_code:
            return ""
        code = self.icd_code.upper().replace(".", "")
        for chapter_prefix, chapter_name in [
            ("A", "A00-B99"), ("B", "A00-B99"),
            ("C", "C00-D48"), ("D", "D50-D89"),
            ("E", "E00-E90"), ("F", "F00-F99"),
            ("G", "G00-G99"), ("H", "H00-H95"),
            ("I", "I00-I99"), ("J", "J00-J99"),
            ("K", "K00-K93"), ("L", "L00-L99"),
            ("M", "M00-M99"), ("N", "N00-N99"),
            ("O", "O00-O99"), ("P", "P00-P96"),
            ("Q", "Q00-Q99"), ("R", "R00-R99"),
            ("S", "S00-T98"), ("T", "S00-T98"),
            ("V", "V00-Y98"), ("W", "V00-Y98"),
            ("X", "V00-Y98"), ("Y", "V00-Y98"),
            ("Z", "Z00-Z99"),
        ]:
            if code.startswith(chapter_prefix):
                return chapter_name
        return ""

    def to_dict(self) -> dict:
        """转换为字典格式"""
        return {
            "patient_id": self.patient_id,
            "diagnosis_id": self.diagnosis_id,
            "icd_code": self.icd_code,
            "diagnosis_text": self.diagnosis_text,
            "diagnosis_type": self.diagnosis_type.value,
            "chapter": self.chapter,
            "department": self.department,
            "doctor": self.doctor,
            "diagnosis_time": self.diagnosis_time.isoformat() if self.diagnosis_time else None,
            "admission_diagnosis": self.admission_diagnosis,
            "main_surgery": self.main_surgery,
            "complications": self.complications,
            "notes": self.notes,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "MedicalDiagnosis":
        """从字典创建对象"""
        data = data.copy()
        if "diagnosis_type" in data and isinstance(data["diagnosis_type"], str):
            data["diagnosis_type"] = DiagnosisType(data["diagnosis_type"])
        if "diagnosis_time" in data and isinstance(data["diagnosis_time"], str):
            data["diagnosis_time"] = datetime.fromisoformat(data["diagnosis_time"])
        return cls(**data)

    def is_cardiovascular(self) -> bool:
        """判断是否为心血管系统疾病"""
        return self.icd_code.upper().startswith("I")

    def is_diabetes_related(self) -> bool:
        """判断是否与糖尿病相关"""
        text = self.diagnosis_text.lower()
        code = self.icd_code.upper()
        return "diabetes" in text or "diabete" in text or code.startswith("E10") or code.startswith("E11")

    def is_renal_related(self) -> bool:
        """判断是否与肾脏疾病相关"""
        text = self.diagnosis_text.lower()
        code = self.icd_code.upper()
        return "kidney" in text or "renal" in text or "nephro" in text or code.startswith("N17") or code.startswith("N18")