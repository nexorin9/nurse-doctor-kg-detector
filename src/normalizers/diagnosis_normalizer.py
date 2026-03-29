"""
医疗诊断数据标准化模块

实现医疗诊断数据标准化：从 HIS/EMR 导出的诊断数据标准化为 MedicalDiagnosis 对象列表，
支持 ICD-10 编码映射和诊断文本标准化。
"""

import re
import csv
from datetime import datetime
from typing import Optional, List, Dict, Any
from pathlib import Path

from src.models.medical import MedicalDiagnosis, DiagnosisType


# ============================================================================
# ICD-10 编码标准化映射
# ============================================================================

# ICD-10 编码章节前缀 → 章节名称
ICD_CHAPTER_MAP: Dict[str, str] = {
    "A": "A00-B99",  # 传染病和寄生虫病
    "B": "A00-B99",
    "C": "C00-D48",  # 肿瘤
    "D": "D50-D89",  # 血液和免疫机制疾病（D50-D89 不含肿瘤）
    "E": "E00-E90",  # 内分泌、营养和代谢疾病
    "F": "F00-F99",  # 精神和行为障碍
    "G": "G00-G99",  # 神经系统疾病
    "H": "H00-H95",  # 眼和附器疾病 + 耳和乳突疾病
    "I": "I00-I99",  # 循环系统疾病
    "J": "J00-J99",  # 呼吸系统疾病
    "K": "K00-K93",  # 消化系统疾病
    "L": "L00-L99",  # 皮肤和皮下组织疾病
    "M": "M00-M99",  # 肌肉骨骼系统和结缔组织疾病
    "N": "N00-N99",  # 泌尿生殖系统疾病
    "O": "O00-O99",  # 妊娠、分娩和产褥期
    "P": "P00-P96",  # 起源于围生期的某些情况
    "Q": "Q00-Q99",  # 先天性畸形、变性和染色体异常
    "R": "R00-R99",  # 症状、体征和异常的临床和实验室发现
    "S": "S00-T98",  # 损伤、中毒和外因的某些其他后果
    "T": "S00-T98",
    "V": "V00-Y98",  # 疾病和死亡的外因
    "W": "V00-Y98",
    "X": "V00-Y98",
    "Y": "V00-Y98",
    "Z": "Z00-Z99",  # 影响健康状态和卫生服务接触的因素
}


# ============================================================================
# ICD-10 编码标准化（去除点号）
# ============================================================================

def normalize_icd_code(icd_code: str) -> str:
    """
    标准化 ICD-10 编码

    统一格式：去除点号，大写字母
    例如：E11.9 → E119, e11.9 → E119

    Args:
        icd_code: 原始 ICD 编码

    Returns:
        标准化后的 ICD 编码
    """
    if not icd_code:
        return ""

    # 去除空格，统一大写
    code = str(icd_code).strip().upper()

    # 去除点号
    code = code.replace(".", "")

    # 去除常见前缀
    code = re.sub(r"^(ICD10?|ICD-?10?)\s*:?\s*", "", code, flags=re.IGNORECASE)

    return code


def get_icd_chapter(icd_code: str) -> str:
    """
    根据 ICD 编码获取章节

    Args:
        icd_code: 标准化的 ICD 编码

    Returns:
        章节代码（如 "E00-E90"），未知则返回空字符串
    """
    if not icd_code:
        return ""

    code = icd_code.upper().replace(".", "")

    for prefix, chapter in ICD_CHAPTER_MAP.items():
        if code.startswith(prefix):
            return chapter

    return ""


# ============================================================================
# 诊断类型标准化映射
# ============================================================================

DIAGNOSIS_TYPE_MAP: Dict[str, DiagnosisType] = {
    # 主要诊断
    "主要诊断": DiagnosisType.PRIMARY,
    "主诊断": DiagnosisType.PRIMARY,
    "primary": DiagnosisType.PRIMARY,
    "main": DiagnosisType.PRIMARY,
    "主诉": DiagnosisType.PRIMARY,
    "入院诊断": DiagnosisType.PRIMARY,
    "出院诊断": DiagnosisType.PRIMARY,
    # 次要诊断
    "次要诊断": DiagnosisType.SECONDARY,
    "次诊断": DiagnosisType.SECONDARY,
    "secondary": DiagnosisType.SECONDARY,
    "其他诊断": DiagnosisType.SECONDARY,
    "伴随诊断": DiagnosisType.SECONDARY,
    # 并发症
    "并发症": DiagnosisType.COMPLICATION,
    "complication": DiagnosisType.COMPLICATION,
    "术后并发症": DiagnosisType.COMPLICATION,
    "院内感染": DiagnosisType.COMPLICATION,
    # 其他
    "其他": DiagnosisType.OTHER,
    "other": DiagnosisType.OTHER,
}


# ============================================================================
# 诊断文本清洗规则
# ============================================================================

# 常见诊断文本中的冗余字符和描述
DIAGNOSIS_CLEAN_PATTERNS = [
    (r"\s+", " "),           # 多个空格合并
    (r"^\s+|\s+$", ""),      # 首尾空格
    (r"^\(|\)$", ""),        # 去除首尾括号
    (r"\s*\(\s*", " ("),     # 规范化括号
    (r"\s*\)\s*", ") "),     # 规范化括号
    (r"\s*,\s*", ", "),      # 规范化逗号
    (r"\s*;\s*", "; "),      # 规范化分号
]


def clean_diagnosis_text(text: str) -> str:
    """
    清洗诊断文本

    Args:
        text: 原始诊断文本

    Returns:
        清洗后的诊断文本
    """
    if not text:
        return ""

    text = str(text).strip()

    # 应用清洗规则
    for pattern, replacement in DIAGNOSIS_CLEAN_PATTERNS:
        text = re.sub(pattern, replacement, text)

    return text.strip()


# ============================================================================
# 诊断文本 → 关键词分类（用于判断诊断相关性）
# ============================================================================

DIABETES_KEYWORDS = ["糖尿病", "diabetes", "DM", "高血糖"]
HYPERTENSION_KEYWORDS = ["高血压", "hypertension", "HPN", "血压升高"]
CARDIOVASCULAR_KEYWORDS = ["冠心病", "心梗", "心肌梗死", "心绞痛", "心衰", "心力衰竭", "心律失常"]
RENAL_KEYWORDS = ["肾病", "肾衰", "肾功能障碍", "慢性肾病", "CKD", "nephro"]
LIVER_KEYWORDS = ["肝炎", "肝硬化", "肝病", "肝功能", "hepatic", "liver"]
RESPIRATORY_KEYWORDS = ["肺炎", "支气管炎", "慢阻肺", "COPD", "哮喘", "肺气肿"]


def contains_keywords(text: str, keywords: List[str]) -> bool:
    """检查文本是否包含关键词"""
    if not text:
        return False
    text_lower = text.lower()
    return any(kw.lower() in text_lower for kw in keywords)


# ============================================================================
# 时间格式解析模式
# ============================================================================

TIME_PATTERNS = [
    "%Y-%m-%d %H:%M:%S",
    "%Y-%m-%d %H:%M",
    "%Y-%m-%d",
    "%Y/%m/%d %H:%M:%S",
    "%Y/%m/%d %H:%M",
    "%Y/%m/%d",
    "%d/%m/%Y %H:%M:%S",
    "%d/%m/%Y %H:%M",
    "%d/%m/%Y",
    "%Y年%m月%d日 %H:%M",
    "%Y年%m月%d日",
    "%m/%d/%Y %H:%M:%S",
    "%m/%d/%Y %H:%M",
    "%m/%d/%Y",
]


class DiagnosisNormalizer:
    """
    医疗诊断数据标准化器

    提供医疗诊断数据的标准化功能，包括：
    - ICD-10 编码标准化
    - 诊断文本清洗
    - 诊断类型标准化（主要/次要/并发症）
    - CSV/Excel 文件导入
    """

    def __init__(self):
        """初始化标准化器"""
        self.icd_chapter_map = ICD_CHAPTER_MAP.copy()
        self.diagnosis_type_map = DIAGNOSIS_TYPE_MAP.copy()

    def normalize_icd_code(self, icd_code: str) -> str:
        """
        标准化 ICD-10 编码

        Args:
            icd_code: 原始 ICD 编码

        Returns:
            标准化后的 ICD 编码（无点号、大写）
        """
        return normalize_icd_code(icd_code)

    def get_icd_chapter(self, icd_code: str) -> str:
        """
        根据 ICD 编码获取章节

        Args:
            icd_code: 标准化后的 ICD 编码

        Returns:
            章节代码
        """
        return get_icd_chapter(icd_code)

    def normalize_diagnosis_type(self, diagnosis_type: str) -> DiagnosisType:
        """
        标准化诊断类型

        Args:
            diagnosis_type: 原始诊断类型描述

        Returns:
            标准化的 DiagnosisType
        """
        if not diagnosis_type:
            return DiagnosisType.OTHER

        diagnosis_type = str(diagnosis_type).strip()

        # 直接查找
        if diagnosis_type in self.diagnosis_type_map:
            return self.diagnosis_type_map[diagnosis_type]

        # 模糊匹配
        for key, value in self.diagnosis_type_map.items():
            if key in diagnosis_type or diagnosis_type in key:
                return value

        return DiagnosisType.OTHER

    def clean_text(self, text: str) -> str:
        """
        清洗诊断文本

        Args:
            text: 原始诊断文本

        Returns:
            清洗后的诊断文本
        """
        return clean_diagnosis_text(text)

    def parse_time(self, time_str: str) -> Optional[datetime]:
        """
        解析时间字符串

        Args:
            time_str: 时间字符串

        Returns:
            解析后的 datetime 对象，解析失败返回 None
        """
        if not time_str:
            return None

        time_str = str(time_str).strip()

        for pattern in TIME_PATTERNS:
            try:
                return datetime.strptime(time_str, pattern)
            except ValueError:
                continue

        # 尝试 ISO 格式
        try:
            return datetime.fromisoformat(time_str)
        except ValueError:
            pass

        return None

    def normalize_diagnosis(self, diagnosis: MedicalDiagnosis) -> MedicalDiagnosis:
        """
        标准化单个医疗诊断对象

        Args:
            diagnosis: 原始医疗诊断对象

        Returns:
            标准化后的医疗诊断对象
        """
        # 标准化 ICD 编码
        if diagnosis.icd_code:
            diagnosis.icd_code = self.normalize_icd_code(diagnosis.icd_code)

        # 自动推断章节
        if diagnosis.icd_code and not diagnosis.chapter:
            diagnosis.chapter = self.get_icd_chapter(diagnosis.icd_code)

        # 清洗诊断文本
        if diagnosis.diagnosis_text:
            diagnosis.diagnosis_text = self.clean_text(diagnosis.diagnosis_text)

        # 标准化诊断类型
        if diagnosis.diagnosis_type == DiagnosisType.OTHER or not diagnosis.diagnosis_type:
            # 根据文本推断诊断类型
            pass  # 诊断类型通常已在创建时指定

        return diagnosis

    def normalize_diagnoses(self, diagnoses: List[MedicalDiagnosis]) -> List[MedicalDiagnosis]:
        """
        批量标准化医疗诊断

        Args:
            diagnoses: 医疗诊断列表

        Returns:
            标准化后的医疗诊断列表
        """
        return [self.normalize_diagnosis(d) for d in diagnoses]


class CSVDiagnosisParser:
    """CSV 格式医疗诊断文件解析器"""

    def __init__(self, normalizer: Optional[DiagnosisNormalizer] = None):
        self.normalizer = normalizer or DiagnosisNormalizer()

    def parse(self, file_path: str, encoding: str = "utf-8") -> List[MedicalDiagnosis]:
        """
        解析 CSV 文件

        Args:
            file_path: CSV 文件路径
            encoding: 文件编码，默认 utf-8

        Returns:
            医疗诊断对象列表
        """
        diagnoses = []

        with open(file_path, 'r', encoding=encoding) as f:
            reader = csv.DictReader(f)

            for row in reader:
                diagnosis = self._parse_row(row)
                if diagnosis:
                    diagnoses.append(diagnosis)

        return diagnoses

    def _parse_row(self, row: Dict[str, str]) -> Optional[MedicalDiagnosis]:
        """
        解析单行数据

        Args:
            row: CSV 行数据（字典形式）

        Returns:
            医疗诊断对象，如果不合法则返回 None
        """
        field_map = self._get_field_map()

        data = {}
        for row_key, row_value in row.items():
            if not row_key:
                continue
            row_key_lower = row_key.lower().strip()
            for standard_key, patterns in field_map.items():
                for pattern in patterns:
                    if pattern in row_key_lower:
                        data[standard_key] = row_value.strip() if row_value else ""
                        break

        # 验证必填字段
        if not data.get("patient_id") or not data.get("diagnosis_id"):
            return None

        # 解析诊断类型
        diagnosis_type = DiagnosisType.OTHER
        if "diagnosis_type" in data and data["diagnosis_type"]:
            diagnosis_type = self.normalizer.normalize_diagnosis_type(data["diagnosis_type"])

        # 解析时间
        diagnosis_time = datetime.now()
        if "diagnosis_time" in data:
            parsed_time = self.normalizer.parse_time(data["diagnosis_time"])
            if parsed_time:
                diagnosis_time = parsed_time

        # 解析 ICD 编码（标准化）
        icd_code = data.get("icd_code", "")
        if icd_code:
            icd_code = self.normalizer.normalize_icd_code(icd_code)

        # 推断章节
        chapter = ""
        if icd_code:
            chapter = self.normalizer.get_icd_chapter(icd_code)

        # 清洗诊断文本
        diagnosis_text = data.get("diagnosis_text", "")
        if diagnosis_text:
            diagnosis_text = self.normalizer.clean_text(diagnosis_text)

        # 解析主要诊断标志
        admission_diagnosis = False
        if "admission_diagnosis" in data:
            val = data["admission_diagnosis"].lower()
            admission_diagnosis = val in ("1", "true", "yes", "是", "入院")

        # 解析并发症列表
        complications = []
        if "complications" in data and data["complications"]:
            complications = [c.strip() for c in data["complications"].split(",") if c.strip()]

        # 创建医疗诊断对象
        diagnosis = MedicalDiagnosis(
            patient_id=data["patient_id"],
            diagnosis_id=data["diagnosis_id"],
            icd_code=icd_code,
            diagnosis_text=diagnosis_text,
            diagnosis_type=diagnosis_type,
            chapter=chapter,
            department=data.get("department", ""),
            doctor=data.get("doctor", ""),
            diagnosis_time=diagnosis_time,
            admission_diagnosis=admission_diagnosis,
            main_surgery=data.get("main_surgery", ""),
            complications=complications,
            notes=data.get("notes", ""),
        )

        return self.normalizer.normalize_diagnosis(diagnosis)

    def _get_field_map(self) -> Dict[str, List[str]]:
        """
        获取字段映射规则

        Returns:
            标准字段名到常见列名模式的映射
        """
        return {
            "patient_id": ["patient_id", "patientid", "患者id", "患者编号", "病案号", "住院号"],
            "diagnosis_id": ["diagnosis_id", "diagnosisid", "诊断id", "诊断编号", "id"],
            "icd_code": ["icd_code", "icd", "icd10", "ICD", "ICD10", "诊断编码", "编码"],
            "diagnosis_text": ["diagnosis_text", "diagnosistext", "诊断", "诊断名称", "诊断内容", "疾病名称", "诊断描述"],
            "diagnosis_type": ["diagnosis_type", "diagnosistype", "诊断类型", "类型", "主诊断", "次诊断", "primary", "secondary"],
            "department": ["department", "科室", "病区", "病区名称", "ward"],
            "doctor": ["doctor", "医生", "诊断医生", "主治医生", "主诊医生"],
            "diagnosis_time": ["diagnosis_time", "diagnosistime", "诊断时间", "日期", "时间"],
            "admission_diagnosis": ["admission_diagnosis", "入院诊断", "主诊断标志", "主要诊断"],
            "main_surgery": ["main_surgery", "手术", "主手术", "手术名称"],
            "complications": ["complications", "并发症", "合并症", "伴随疾病"],
            "notes": ["notes", "备注", "备注信息", "说明"],
        }


class ExcelDiagnosisParser:
    """Excel 格式医疗诊断文件解析器"""

    def __init__(self, normalizer: Optional[DiagnosisNormalizer] = None):
        self.normalizer = normalizer or DiagnosisNormalizer()

    def parse(self, file_path: str, sheet_name: Optional[str] = None) -> List[MedicalDiagnosis]:
        """
        解析 Excel 文件

        Args:
            file_path: Excel 文件路径
            sheet_name: 工作表名称，默认为第一个工作表

        Returns:
            医疗诊断对象列表
        """
        try:
            import openpyxl
        except ImportError:
            raise ImportError("openpyxl is required for Excel parsing. Install it with: pip install openpyxl")

        diagnoses = []

        wb = openpyxl.load_workbook(file_path, data_only=True)

        if sheet_name:
            ws = wb[sheet_name]
        else:
            ws = wb.active

        # 读取表头
        headers = []
        for cell in ws[1]:
            headers.append(cell.value)

        # 读取数据行
        for row_idx in range(2, ws.max_row + 1):
            row_data = {}
            for col_idx, header in enumerate(headers, start=1):
                if header:
                    row_data[header] = ws.cell(row=row_idx, column=col_idx).value

            diagnosis = self._parse_row(row_data)
            if diagnosis:
                diagnoses.append(diagnosis)

        wb.close()
        return diagnoses

    def _parse_row(self, row: Dict[str, Any]) -> Optional[MedicalDiagnosis]:
        """
        解析单行数据

        Args:
            row: 行数据（字典形式，key为列名）

        Returns:
            医疗诊断对象，如果不合法则返回 None
        """
        field_map = self._get_field_map()

        data = {}
        for row_key, row_value in row.items():
            if not row_key or row_value is None:
                continue
            row_key_str = str(row_key).lower().strip()
            for standard_key, patterns in field_map.items():
                for pattern in patterns:
                    if pattern in row_key_str:
                        data[standard_key] = str(row_value).strip() if row_value else ""
                        break

        # 验证必填字段
        if not data.get("patient_id") or not data.get("diagnosis_id"):
            return None

        # 解析诊断类型
        diagnosis_type = DiagnosisType.OTHER
        if "diagnosis_type" in data and data["diagnosis_type"]:
            diagnosis_type = self.normalizer.normalize_diagnosis_type(data["diagnosis_type"])

        # 解析时间
        diagnosis_time = datetime.now()
        if "diagnosis_time" in data:
            parsed_time = self.normalizer.parse_time(data["diagnosis_time"])
            if parsed_time:
                diagnosis_time = parsed_time

        # 解析 ICD 编码（标准化）
        icd_code = data.get("icd_code", "")
        if icd_code:
            icd_code = self.normalizer.normalize_icd_code(icd_code)

        # 推断章节
        chapter = ""
        if icd_code:
            chapter = self.normalizer.get_icd_chapter(icd_code)

        # 清洗诊断文本
        diagnosis_text = data.get("diagnosis_text", "")
        if diagnosis_text:
            diagnosis_text = self.normalizer.clean_text(diagnosis_text)

        # 解析主要诊断标志
        admission_diagnosis = False
        if "admission_diagnosis" in data:
            val = str(data["admission_diagnosis"]).lower()
            admission_diagnosis = val in ("1", "true", "yes", "是", "入院")

        # 解析并发症列表
        complications = []
        if "complications" in data and data["complications"]:
            complications = [c.strip() for c in str(data["complications"]).split(",") if c.strip()]

        # 创建医疗诊断对象
        diagnosis = MedicalDiagnosis(
            patient_id=data["patient_id"],
            diagnosis_id=data["diagnosis_id"],
            icd_code=icd_code,
            diagnosis_text=diagnosis_text,
            diagnosis_type=diagnosis_type,
            chapter=chapter,
            department=data.get("department", ""),
            doctor=data.get("doctor", ""),
            diagnosis_time=diagnosis_time,
            admission_diagnosis=admission_diagnosis,
            main_surgery=data.get("main_surgery", ""),
            complications=complications,
            notes=data.get("notes", ""),
        )

        return self.normalizer.normalize_diagnosis(diagnosis)

    def _get_field_map(self) -> Dict[str, List[str]]:
        """
        获取字段映射规则

        Returns:
            标准字段名到常见列名模式的映射
        """
        return {
            "patient_id": ["patient_id", "patientid", "患者id", "患者编号", "病案号", "住院号"],
            "diagnosis_id": ["diagnosis_id", "diagnosisid", "诊断id", "诊断编号", "id"],
            "icd_code": ["icd_code", "icd", "icd10", "ICD", "ICD10", "诊断编码", "编码"],
            "diagnosis_text": ["diagnosis_text", "diagnosistext", "诊断", "诊断名称", "诊断内容", "疾病名称", "诊断描述"],
            "diagnosis_type": ["diagnosis_type", "diagnosistype", "诊断类型", "类型", "主诊断", "次诊断", "primary", "secondary"],
            "department": ["department", "科室", "病区", "病区名称", "ward"],
            "doctor": ["doctor", "医生", "诊断医生", "主治医生", "主诊医生"],
            "diagnosis_time": ["diagnosis_time", "diagnosistime", "诊断时间", "日期", "时间"],
            "admission_diagnosis": ["admission_diagnosis", "入院诊断", "主诊断标志", "主要诊断"],
            "main_surgery": ["main_surgery", "手术", "主手术", "手术名称"],
            "complications": ["complications", "并发症", "合并症", "伴随疾病"],
            "notes": ["notes", "备注", "备注信息", "说明"],
        }


def load_diagnoses_from_file(file_path: str, normalizer: Optional[DiagnosisNormalizer] = None) -> List[MedicalDiagnosis]:
    """
    从文件加载医疗诊断数据（自动识别格式）

    Args:
        file_path: 文件路径
        normalizer: 标准化器实例

    Returns:
        医疗诊断对象列表
    """
    path = Path(file_path)
    suffix = path.suffix.lower()

    if suffix == ".csv":
        parser = CSVDiagnosisParser(normalizer)
        return parser.parse(file_path)
    elif suffix in [".xlsx", ".xls"]:
        parser = ExcelDiagnosisParser(normalizer)
        return parser.parse(file_path)
    else:
        raise ValueError(f"Unsupported file format: {suffix}. Supported formats: .csv, .xlsx, .xls")