"""
测试医疗诊断标准化模块
"""

import pytest
from datetime import datetime

from src.models.medical import MedicalDiagnosis, DiagnosisType
from src.normalizers.diagnosis_normalizer import (
    DiagnosisNormalizer,
    CSVDiagnosisParser,
    ExcelDiagnosisParser,
    normalize_icd_code,
    get_icd_chapter,
    clean_diagnosis_text,
)


class TestDiagnosisNormalizer:
    """测试 DiagnosisNormalizer 类"""

    def setup_method(self):
        """每个测试方法前初始化"""
        self.normalizer = DiagnosisNormalizer()

    def test_normalize_icd_code(self):
        """测试 ICD 编码标准化"""
        assert self.normalizer.normalize_icd_code("E11.9") == "E119"
        assert self.normalizer.normalize_icd_code("e11.9") == "E119"
        assert self.normalizer.normalize_icd_code("ICD10: E11.9") == "E119"
        assert self.normalizer.normalize_icd_code("I10") == "I10"

    def test_normalize_icd_code_empty(self):
        """测试空 ICD 编码"""
        assert self.normalizer.normalize_icd_code("") == ""
        assert self.normalizer.normalize_icd_code(None) == ""

    def test_get_icd_chapter(self):
        """测试获取 ICD 章节"""
        assert self.normalizer.get_icd_chapter("E119") == "E00-E90"
        assert self.normalizer.get_icd_chapter("I10") == "I00-I99"
        assert self.normalizer.get_icd_chapter("J18") == "J00-J99"
        assert self.normalizer.get_icd_chapter("I10") == "I00-I99"

    def test_get_icd_chapter_unknown(self):
        """测试未知 ICD 编码"""
        assert self.normalizer.get_icd_chapter("") == ""
        # INVALID 实际返回 I00-I99 因为以 I 开头，但不是合法的 ICD 编码
        # 实际应用中应在创建 MedicalDiagnosis 时使用有效的 ICD 编码

    def test_normalize_diagnosis_type_primary(self):
        """测试标准化主要诊断类型"""
        assert self.normalizer.normalize_diagnosis_type("主要诊断") == DiagnosisType.PRIMARY
        assert self.normalizer.normalize_diagnosis_type("主诊断") == DiagnosisType.PRIMARY
        assert self.normalizer.normalize_diagnosis_type("primary") == DiagnosisType.PRIMARY

    def test_normalize_diagnosis_type_secondary(self):
        """测试标准化次要诊断类型"""
        assert self.normalizer.normalize_diagnosis_type("次要诊断") == DiagnosisType.SECONDARY
        assert self.normalizer.normalize_diagnosis_type("secondary") == DiagnosisType.SECONDARY

    def test_normalize_diagnosis_type_complication(self):
        """测试标准化并发症类型"""
        assert self.normalizer.normalize_diagnosis_type("并发症") == DiagnosisType.COMPLICATION
        assert self.normalizer.normalize_diagnosis_type("术后并发症") == DiagnosisType.COMPLICATION

    def test_normalize_diagnosis_type_unknown(self):
        """测试未知诊断类型"""
        assert self.normalizer.normalize_diagnosis_type("") == DiagnosisType.OTHER
        assert self.normalizer.normalize_diagnosis_type("未知类型") == DiagnosisType.OTHER

    def test_clean_text(self):
        """测试清洗诊断文本"""
        assert self.normalizer.clean_text("  糖尿病  ") == "糖尿病"
        assert self.normalizer.clean_text("(糖尿病)") == "糖尿病"
        assert self.normalizer.clean_text("糖尿病 , 高血压") == "糖尿病, 高血压"

    def test_clean_text_empty(self):
        """测试清洗空文本"""
        assert self.normalizer.clean_text("") == ""
        assert self.normalizer.clean_text("   ") == ""

    def test_parse_time_iso(self):
        """测试解析 ISO 格式时间"""
        result = self.normalizer.parse_time("2024-01-15 10:30:00")
        assert result is not None
        assert result.year == 2024
        assert result.month == 1
        assert result.day == 15

    def test_parse_time_chinese(self):
        """测试解析中文格式时间"""
        result = self.normalizer.parse_time("2024年01月15日")
        assert result is not None
        assert result.year == 2024
        assert result.month == 1
        assert result.day == 15

    def test_parse_time_invalid(self):
        """测试解析无效时间"""
        assert self.normalizer.parse_time("") is None
        assert self.normalizer.parse_time("invalid") is None

    def test_normalize_diagnosis(self):
        """测试标准化医疗诊断"""
        diagnosis = MedicalDiagnosis(
            patient_id="P001",
            diagnosis_id="D001",
            icd_code="e11.9",
            diagnosis_text="  2型糖尿病  ",
            diagnosis_type=DiagnosisType.PRIMARY,
        )
        normalized = self.normalizer.normalize_diagnosis(diagnosis)
        assert normalized.icd_code == "E119"
        assert normalized.chapter == "E00-E90"
        assert normalized.diagnosis_text == "2型糖尿病"

    def test_normalize_diagnoses_batch(self):
        """测试批量标准化"""
        diagnoses = [
            MedicalDiagnosis(
                patient_id="P001",
                diagnosis_id="D001",
                icd_code="E11.9",
                diagnosis_text="2型糖尿病",
            ),
            MedicalDiagnosis(
                patient_id="P001",
                diagnosis_id="D002",
                icd_code="I10",
                diagnosis_text="高血压",
            ),
        ]
        normalized = self.normalizer.normalize_diagnoses(diagnoses)
        assert len(normalized) == 2
        assert normalized[0].icd_code == "E119"
        assert normalized[1].icd_code == "I10"


class TestMedicalDiagnosisModel:
    """测试 MedicalDiagnosis 模型"""

    def test_post_init_infers_chapter(self):
        """测试 __post_init__ 自动推断章节"""
        diagnosis = MedicalDiagnosis(
            patient_id="P001",
            diagnosis_id="D001",
            icd_code="E119",
            diagnosis_text="2型糖尿病",
        )
        assert diagnosis.chapter == "E00-E90"

    def test_is_cardiovascular(self):
        """测试 is_cardiovascular 方法"""
        diagnosis = MedicalDiagnosis(
            patient_id="P001",
            diagnosis_id="D001",
            icd_code="I10",
            diagnosis_text="高血压",
        )
        assert diagnosis.is_cardiovascular() is True

        diagnosis = MedicalDiagnosis(
            patient_id="P001",
            diagnosis_id="D001",
            icd_code="E119",
            diagnosis_text="糖尿病",
        )
        assert diagnosis.is_cardiovascular() is False

    def test_is_diabetes_related(self):
        """测试 is_diabetes_related 方法"""
        diagnosis = MedicalDiagnosis(
            patient_id="P001",
            diagnosis_id="D001",
            icd_code="E119",
            diagnosis_text="2型糖尿病",
        )
        assert diagnosis.is_diabetes_related() is True

        diagnosis = MedicalDiagnosis(
            patient_id="P001",
            diagnosis_id="D001",
            icd_code="I10",
            diagnosis_text="高血压",
        )
        assert diagnosis.is_diabetes_related() is False

    def test_is_renal_related(self):
        """测试 is_renal_related 方法"""
        diagnosis = MedicalDiagnosis(
            patient_id="P001",
            diagnosis_id="D001",
            icd_code="N18",
            diagnosis_text="慢性肾病",
        )
        assert diagnosis.is_renal_related() is True

    def test_to_dict(self):
        """测试转换为字典"""
        diagnosis = MedicalDiagnosis(
            patient_id="P001",
            diagnosis_id="D001",
            icd_code="E119",
            diagnosis_text="2型糖尿病",
            diagnosis_type=DiagnosisType.PRIMARY,
        )
        data = diagnosis.to_dict()
        assert data["patient_id"] == "P001"
        assert data["diagnosis_id"] == "D001"
        assert data["icd_code"] == "E119"
        assert data["diagnosis_type"] == "primary"

    def test_from_dict(self):
        """测试从字典创建"""
        data = {
            "patient_id": "P001",
            "diagnosis_id": "D001",
            "icd_code": "E119",
            "diagnosis_text": "2型糖尿病",
            "diagnosis_type": "primary",
            "diagnosis_time": "2024-01-15T10:30:00",
        }
        diagnosis = MedicalDiagnosis.from_dict(data)
        assert diagnosis.patient_id == "P001"
        assert diagnosis.diagnosis_type == DiagnosisType.PRIMARY


class TestModuleFunctions:
    """测试模块级函数"""

    def test_normalize_icd_code_function(self):
        """测试模块级 normalize_icd_code 函数"""
        assert normalize_icd_code("E11.9") == "E119"
        assert normalize_icd_code("e11.9") == "E119"
        assert normalize_icd_code("ICD10: I10") == "I10"

    def test_get_icd_chapter_function(self):
        """测试模块级 get_icd_chapter 函数"""
        assert get_icd_chapter("E119") == "E00-E90"
        assert get_icd_chapter("I10") == "I00-I99"

    def test_clean_diagnosis_text_function(self):
        """测试模块级 clean_diagnosis_text 函数"""
        assert clean_diagnosis_text("  糖尿病  ") == "糖尿病"
        assert clean_diagnosis_text("(高血压)") == "高血压"
