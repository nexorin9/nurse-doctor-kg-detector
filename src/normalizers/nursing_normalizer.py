"""
护理记录数据标准化模块

实现护理记录数据标准化：从护理信息系统（NIS）导出的数据标准化为 NursingDiagnosis 对象列表，
支持 CSV/Excel 格式，处理字段映射和缺失值。
"""

import re
import csv
from datetime import datetime
from typing import Optional, List, Dict, Any, Tuple
from pathlib import Path

from src.models.nursing import NursingDiagnosis, NursingCategory, DietType, ActivityType


# ============================================================================
# 护理诊断关键词 → 分类映射表
# ============================================================================

DIET_KEYWORDS: Dict[str, DietType] = {
    "低盐": DietType.LOW_SALT,
    "低钠": DietType.LOW_SALT,
    "低脂": DietType.LOW_FAT,
    "低蛋白": DietType.LOW_PROTEIN,
    "低糖": DietType.LOW_SUGAR,
    "高蛋白": DietType.HIGH_PROTEIN,
    "软食": DietType.SOFT,
    "流食": DietType.LIQUID,
    "禁食": DietType.FASTING,
    "空腹": DietType.FASTING,
    "普食": DietType.NORMAL,
    "正常饮食": DietType.NORMAL,
    "糖尿病饮食": DietType.LOW_SUGAR,
    "特殊饮食": DietType.SPECIAL,
}

ACTIVITY_KEYWORDS: Dict[str, ActivityType] = {
    "绝对卧床": ActivityType.ABSOLUTE_BED_REST,
    "严格卧床": ActivityType.ABSOLUTE_BED_REST,
    "卧床休息": ActivityType.BED_REST,
    "卧床": ActivityType.BED_REST,
    "协助下床": ActivityType.ASSISTED_MOBILITY,
    "协助活动": ActivityType.ASSISTED_MOBILITY,
    "限制活动": ActivityType.RESTRICTED,
    "下床活动": ActivityType.INDEPENDENT_MOBILITY,
    "自由活动": ActivityType.INDEPENDENT_MOBILITY,
}


# ============================================================================
# 护理诊断文本 → 标准化分类映射
# ============================================================================

NURSING_DIAGNOSIS_PATTERNS: List[Tuple[str, NursingCategory, str]] = [
    # 饮食类
    (r"低盐", NursingCategory.DIET, "低盐饮食"),
    (r"低钠", NursingCategory.DIET, "低钠饮食"),
    (r"低脂", NursingCategory.DIET, "低脂饮食"),
    (r"低蛋白", NursingCategory.DIET, "低蛋白饮食"),
    (r"低糖", NursingCategory.DIET, "低糖饮食"),
    (r"高蛋白", NursingCategory.DIET, "高蛋白饮食"),
    (r"软食", NursingCategory.DIET, "软食"),
    (r"流食", NursingCategory.DIET, "流食"),
    (r"禁食", NursingCategory.DIET, "禁食"),
    (r"普食", NursingCategory.DIET, "普食"),
    (r"糖尿病饮食", NursingCategory.DIET, "糖尿病饮食"),
    # 活动类
    (r"绝对卧床", NursingCategory.ACTIVITY, "绝对卧床"),
    (r"严格卧床", NursingCategory.ACTIVITY, "严格卧床"),
    (r"卧床休息", NursingCategory.ACTIVITY, "卧床休息"),
    (r"协助下床", NursingCategory.ACTIVITY, "协助下床活动"),
    (r"协助活动", NursingCategory.ACTIVITY, "协助活动"),
    (r"限制活动", NursingCategory.ACTIVITY, "限制活动"),
    # 用药类
    (r"血糖监测", NursingCategory.MEDICATION, "血糖监测"),
    (r"监测血糖", NursingCategory.MEDICATION, "血糖监测"),
    (r"口服降糖", NursingCategory.MEDICATION, "口服降糖药"),
    (r"注射胰岛素", NursingCategory.MEDICATION, "胰岛素注射"),
    (r"利尿剂", NursingCategory.MEDICATION, "利尿剂使用"),
    (r"抗凝", NursingCategory.MEDICATION, "抗凝治疗"),
    (r"抗生素", NursingCategory.MEDICATION, "抗生素使用"),
    # 监测类
    (r"出入量", NursingCategory.MONITORING, "出入量记录"),
    (r"记录出入量", NursingCategory.MONITORING, "出入量记录"),
    (r"心电监护", NursingCategory.MONITORING, "心电监护"),
    (r"24h尿量", NursingCategory.MONITORING, "24小时尿量记录"),
    (r"血压监测", NursingCategory.MONITORING, "血压监测"),
    (r"监测血压", NursingCategory.MONITORING, "血压监测"),
]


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


class NursingNormalizer:
    """
    护理记录数据标准化器

    提供护理记录数据的标准化功能，包括：
    - 护理诊断文本解析和分类
    - 饮食类型提取
    - 活动类型提取
    - 时间解析和标准化
    - CSV/Excel 文件导入
    """

    def __init__(self):
        """初始化标准化器"""
        self.diet_keywords = DIET_KEYWORDS.copy()
        self.activity_keywords = ACTIVITY_KEYWORDS.copy()
        self.diagnosis_patterns = NURSING_DIAGNOSIS_PATTERNS.copy()

    def extract_category(self, diagnosis_text: str) -> Tuple[NursingCategory, str]:
        """
        从护理诊断文本中提取分类

        Args:
            diagnosis_text: 护理诊断文本描述

        Returns:
            (分类, 子分类描述)
        """
        if not diagnosis_text:
            return NursingCategory.UNKNOWN, ""

        text = diagnosis_text.strip()

        # 按优先级匹配（饮食类优先，因为最常见且易识别）
        for keyword, diet_type in self.diet_keywords.items():
            if keyword in text:
                return NursingCategory.DIET, diet_type.value

        for keyword, activity_type in self.activity_keywords.items():
            if keyword in text:
                return NursingCategory.ACTIVITY, activity_type.value

        # 使用正则模式匹配
        for pattern, category, sub_category in self.diagnosis_patterns:
            if re.search(pattern, text):
                return category, sub_category

        return NursingCategory.UNKNOWN, ""

    def extract_diet_type(self, diagnosis_text: str) -> Optional[DietType]:
        """
        从护理诊断文本中提取饮食类型

        Args:
            diagnosis_text: 护理诊断文本描述

        Returns:
            饮食类型，如果不匹配则返回 None
        """
        if not diagnosis_text:
            return None

        text = diagnosis_text.strip()

        for keyword, diet_type in self.diet_keywords.items():
            if keyword in text:
                return diet_type

        return None

    def extract_activity_type(self, diagnosis_text: str) -> Optional[ActivityType]:
        """
        从护理诊断文本中提取活动类型

        Args:
            diagnosis_text: 护理诊断文本描述

        Returns:
            活动类型，如果不匹配则返回 None
        """
        if not diagnosis_text:
            return None

        text = diagnosis_text.strip()

        for keyword, activity_type in self.activity_keywords.items():
            if keyword in text:
                return activity_type

        return None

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

    def normalize_nursing_diagnosis(self, diagnosis: NursingDiagnosis) -> NursingDiagnosis:
        """
        标准化单个护理诊断对象

        Args:
            diagnosis: 原始护理诊断对象

        Returns:
            标准化后的护理诊断对象
        """
        # 自动提取分类
        if diagnosis.category == NursingCategory.UNKNOWN or not diagnosis.category:
            category, sub_category = self.extract_category(diagnosis.diagnosis_text)
            diagnosis.category = category
            if sub_category:
                diagnosis.sub_category = sub_category

        # 提取饮食类型到 sub_category
        if diagnosis.category == NursingCategory.DIET and not diagnosis.sub_category:
            diet_type = self.extract_diet_type(diagnosis.diagnosis_text)
            if diet_type:
                diagnosis.sub_category = diet_type.value

        # 提取活动类型到 sub_category
        if diagnosis.category == NursingCategory.ACTIVITY and not diagnosis.sub_category:
            activity_type = self.extract_activity_type(diagnosis.diagnosis_text)
            if activity_type:
                diagnosis.sub_category = activity_type.value

        # 标准化时间格式
        if diagnosis.record_time and isinstance(diagnosis.record_time, datetime):
            # 检查是否需要标准化
            pass  # datetime 对象已经是标准格式

        return diagnosis

    def normalize_nursing_diagnoses(self, diagnoses: List[NursingDiagnosis]) -> List[NursingDiagnosis]:
        """
        批量标准化护理诊断

        Args:
            diagnoses: 护理诊断列表

        Returns:
            标准化后的护理诊断列表
        """
        return [self.normalize_nursing_diagnosis(d) for d in diagnoses]


class CSVNursingParser:
    """CSV 格式护理记录文件解析器"""

    def __init__(self, normalizer: Optional[NursingNormalizer] = None):
        self.normalizer = normalizer or NursingNormalizer()

    def parse(self, file_path: str, encoding: str = "utf-8") -> List[NursingDiagnosis]:
        """
        解析 CSV 文件

        Args:
            file_path: CSV 文件路径
            encoding: 文件编码，默认 utf-8

        Returns:
            护理诊断对象列表
        """
        diagnoses = []

        with open(file_path, 'r', encoding=encoding) as f:
            reader = csv.DictReader(f)

            for row in reader:
                diagnosis = self._parse_row(row)
                if diagnosis:
                    diagnoses.append(diagnosis)

        return diagnoses

    def _parse_row(self, row: Dict[str, str]) -> Optional[NursingDiagnosis]:
        """
        解析单行数据

        Args:
            row: CSV 行数据（字典形式）

        Returns:
            护理诊断对象，如果不合法则返回 None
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
        if not data.get("patient_id") or not data.get("record_id"):
            return None

        # 解析时间
        record_time = datetime.now()
        if "record_time" in data:
            parsed_time = self.normalizer.parse_time(data["record_time"])
            if parsed_time:
                record_time = parsed_time

        start_time = None
        if "start_time" in data:
            start_time = self.normalizer.parse_time(data["start_time"])

        end_time = None
        if "end_time" in data:
            end_time = self.normalizer.parse_time(data["end_time"])

        # 解析分类
        category = NursingCategory.UNKNOWN
        if "category" in data and data["category"]:
            try:
                category = NursingCategory(data["category"])
            except ValueError:
                category = NursingCategory.UNKNOWN

        # 解析子分类
        sub_category = data.get("sub_category", "")

        # 创建护理诊断对象
        diagnosis = NursingDiagnosis(
            patient_id=data["patient_id"],
            record_id=data["record_id"],
            diagnosis_code=data.get("diagnosis_code", ""),
            diagnosis_text=data.get("diagnosis_text", ""),
            category=category,
            sub_category=sub_category,
            department=data.get("department", ""),
            nurse=data.get("nurse", ""),
            record_time=record_time,
            start_time=start_time,
            end_time=end_time,
            related_factors=self._parse_list_field(data.get("related_factors", "")),
            expected_outcomes=data.get("expected_outcomes", ""),
            interventions=self._parse_list_field(data.get("interventions", "")),
            notes=data.get("notes", ""),
        )

        return self.normalizer.normalize_nursing_diagnosis(diagnosis)

    def _parse_list_field(self, value: str) -> List[str]:
        """
        解析列表字段（逗号分隔）

        Args:
            value: 逗号分隔的字符串

        Returns:
            字符串列表
        """
        if not value:
            return []
        return [item.strip() for item in value.split(",") if item.strip()]

    def _get_field_map(self) -> Dict[str, List[str]]:
        """
        获取字段映射规则

        Returns:
            标准字段名到常见列名模式的映射
        """
        return {
            "patient_id": ["patient_id", "patientid", "患者id", "患者编号", "病案号", "住院号"],
            "record_id": ["record_id", "recordid", "记录id", "记录编号", "nursing_id", "护理记录id"],
            "diagnosis_code": ["diagnosis_code", "diagnostic_code", "护理诊断编码", "诊断编码", "nanda", "代码"],
            "diagnosis_text": ["diagnosis_text", "diagnosis", "护理诊断", "诊断内容", "诊断描述", "护理内容", "护理措施"],
            "category": ["category", "分类", "护理分类", "类型"],
            "sub_category": ["sub_category", "子分类", "饮食类型", "活动类型", "subcategory"],
            "department": ["department", "科室", "病区", "病区名称", "ward"],
            "nurse": ["nurse", "护士", "记录护士", "责任护士", "书写护士"],
            "record_time": ["record_time", "recordtime", "记录时间", "书写时间", "时间", "日期"],
            "start_time": ["start_time", "starttime", "开始时间", "起始时间"],
            "end_time": ["end_time", "endtime", "结束时间", "终止时间"],
            "related_factors": ["related_factors", "relatedfactors", "相关因素", "原因"],
            "expected_outcomes": ["expected_outcomes", "expectedoutcomes", "预期结果", "预期"],
            "interventions": ["interventions", "护理措施", "干预措施", "措施"],
            "notes": ["notes", "备注", "备注信息", "说明"],
        }


class ExcelNursingParser:
    """Excel 格式护理记录文件解析器"""

    def __init__(self, normalizer: Optional[NursingNormalizer] = None):
        self.normalizer = normalizer or NursingNormalizer()

    def parse(self, file_path: str, sheet_name: Optional[str] = None) -> List[NursingDiagnosis]:
        """
        解析 Excel 文件

        Args:
            file_path: Excel 文件路径
            sheet_name: 工作表名称，默认为第一个工作表

        Returns:
            护理诊断对象列表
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

    def _parse_row(self, row: Dict[str, Any]) -> Optional[NursingDiagnosis]:
        """
        解析单行数据

        Args:
            row: 行数据（字典形式，key为列名）

        Returns:
            护理诊断对象，如果不合法则返回 None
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
        if not data.get("patient_id") or not data.get("record_id"):
            return None

        # 解析时间
        record_time = datetime.now()
        if "record_time" in data:
            parsed_time = self.normalizer.parse_time(data["record_time"])
            if parsed_time:
                record_time = parsed_time

        start_time = None
        if "start_time" in data:
            start_time = self.normalizer.parse_time(data["start_time"])

        end_time = None
        if "end_time" in data:
            end_time = self.normalizer.parse_time(data["end_time"])

        # 解析分类
        category = NursingCategory.UNKNOWN
        if "category" in data and data["category"]:
            try:
                category = NursingCategory(data["category"])
            except ValueError:
                category = NursingCategory.UNKNOWN

        # 解析子分类
        sub_category = data.get("sub_category", "")

        # 创建护理诊断对象
        diagnosis = NursingDiagnosis(
            patient_id=data["patient_id"],
            record_id=data["record_id"],
            diagnosis_code=data.get("diagnosis_code", ""),
            diagnosis_text=data.get("diagnosis_text", ""),
            category=category,
            sub_category=sub_category,
            department=data.get("department", ""),
            nurse=data.get("nurse", ""),
            record_time=record_time,
            start_time=start_time,
            end_time=end_time,
            related_factors=self._parse_list_field(data.get("related_factors", "")),
            expected_outcomes=data.get("expected_outcomes", ""),
            interventions=self._parse_list_field(data.get("interventions", "")),
            notes=data.get("notes", ""),
        )

        return self.normalizer.normalize_nursing_diagnosis(diagnosis)

    def _parse_list_field(self, value: str) -> List[str]:
        """
        解析列表字段（逗号分隔）

        Args:
            value: 逗号分隔的字符串

        Returns:
            字符串列表
        """
        if not value:
            return []
        return [item.strip() for item in value.split(",") if item.strip()]

    def _get_field_map(self) -> Dict[str, List[str]]:
        """
        获取字段映射规则

        Returns:
            标准字段名到常见列名模式的映射
        """
        return {
            "patient_id": ["patient_id", "patientid", "患者id", "患者编号", "病案号", "住院号"],
            "record_id": ["record_id", "recordid", "记录id", "记录编号", "nursing_id", "护理记录id"],
            "diagnosis_code": ["diagnosis_code", "diagnostic_code", "护理诊断编码", "诊断编码", "nanda", "代码"],
            "diagnosis_text": ["diagnosis_text", "diagnosis", "护理诊断", "诊断内容", "诊断描述", "护理内容", "护理措施"],
            "category": ["category", "分类", "护理分类", "类型"],
            "sub_category": ["sub_category", "子分类", "饮食类型", "活动类型", "subcategory"],
            "department": ["department", "科室", "病区", "病区名称", "ward"],
            "nurse": ["nurse", "护士", "记录护士", "责任护士", "书写护士"],
            "record_time": ["record_time", "recordtime", "记录时间", "书写时间", "时间", "日期"],
            "start_time": ["start_time", "starttime", "开始时间", "起始时间"],
            "end_time": ["end_time", "endtime", "结束时间", "终止时间"],
            "related_factors": ["related_factors", "relatedfactors", "相关因素", "原因"],
            "expected_outcomes": ["expected_outcomes", "expectedoutcomes", "预期结果", "预期"],
            "interventions": ["interventions", "护理措施", "干预措施", "措施"],
            "notes": ["notes", "备注", "备注信息", "说明"],
        }


def load_nursing_records_from_file(file_path: str, normalizer: Optional[NursingNormalizer] = None) -> List[NursingDiagnosis]:
    """
    从文件加载护理记录数据（自动识别格式）

    Args:
        file_path: 文件路径
        normalizer: 标准化器实例

    Returns:
        护理诊断对象列表
    """
    path = Path(file_path)
    suffix = path.suffix.lower()

    if suffix == ".csv":
        parser = CSVNursingParser(normalizer)
        return parser.parse(file_path)
    elif suffix in [".xlsx", ".xls"]:
        parser = ExcelNursingParser(normalizer)
        return parser.parse(file_path)
    else:
        raise ValueError(f"Unsupported file format: {suffix}. Supported formats: .csv, .xlsx, .xls")
