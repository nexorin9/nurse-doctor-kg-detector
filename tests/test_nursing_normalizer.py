"""
测试护理记录标准化模块
"""

import pytest
from datetime import datetime

from src.models.nursing import NursingDiagnosis, NursingCategory, DietType, ActivityType
from src.normalizers.nursing_normalizer import (
    NursingNormalizer,
    CSVNursingParser,
    ExcelNursingParser,
)


class TestNursingNormalizer:
    """测试 NursingNormalizer 类"""

    def setup_method(self):
        """每个测试方法前初始化"""
        self.normalizer = NursingNormalizer()

    def test_extract_diet_type_low_salt(self):
        """测试提取低盐饮食类型"""
        assert self.normalizer.extract_diet_type("患者要求低盐饮食") == DietType.LOW_SALT
        assert self.normalizer.extract_diet_type("低钠饮食") == DietType.LOW_SALT

    def test_extract_diet_type_low_fat(self):
        """测试提取低脂饮食类型"""
        assert self.normalizer.extract_diet_type("低脂饮食") == DietType.LOW_FAT

    def test_extract_diet_type_diabetes(self):
        """测试提取糖尿病饮食类型"""
        assert self.normalizer.extract_diet_type("糖尿病饮食") == DietType.LOW_SUGAR
        assert self.normalizer.extract_diet_type("低糖饮食") == DietType.LOW_SUGAR

    def test_extract_diet_type_fasting(self):
        """测试提取禁食类型"""
        assert self.normalizer.extract_diet_type("禁食") == DietType.FASTING
        assert self.normalizer.extract_diet_type("空腹") == DietType.FASTING

    def test_extract_diet_type_normal(self):
        """测试提取普食类型"""
        assert self.normalizer.extract_diet_type("普食") == DietType.NORMAL
        assert self.normalizer.extract_diet_type("正常饮食") == DietType.NORMAL

    def test_extract_diet_type_unknown(self):
        """测试未知饮食类型"""
        assert self.normalizer.extract_diet_type("") is None
        assert self.normalizer.extract_diet_type("其他护理措施") is None

    def test_extract_activity_type_absolute_bed_rest(self):
        """测试提取绝对卧床类型"""
        assert self.normalizer.extract_activity_type("绝对卧床") == ActivityType.ABSOLUTE_BED_REST
        assert self.normalizer.extract_activity_type("严格卧床") == ActivityType.ABSOLUTE_BED_REST

    def test_extract_activity_type_bed_rest(self):
        """测试提取卧床休息类型"""
        assert self.normalizer.extract_activity_type("卧床休息") == ActivityType.BED_REST
        assert self.normalizer.extract_activity_type("卧床") == ActivityType.BED_REST

    def test_extract_activity_type_assisted_mobility(self):
        """测试提取协助下床类型"""
        assert self.normalizer.extract_activity_type("协助下床") == ActivityType.ASSISTED_MOBILITY
        assert self.normalizer.extract_activity_type("协助活动") == ActivityType.ASSISTED_MOBILITY

    def test_extract_activity_type_unknown(self):
        """测试未知活动类型"""
        assert self.normalizer.extract_activity_type("") is None
        assert self.normalizer.extract_activity_type("正常活动") is None

    def test_extract_category_diet(self):
        """测试提取饮食分类"""
        category, sub = self.normalizer.extract_category("患者低盐饮食")
        assert category == NursingCategory.DIET

    def test_extract_category_activity(self):
        """测试提取活动分类"""
        category, sub = self.normalizer.extract_category("绝对卧床")
        assert category == NursingCategory.ACTIVITY

    def test_extract_category_unknown(self):
        """测试未知分类"""
        category, sub = self.normalizer.extract_category("")
        assert category == NursingCategory.UNKNOWN

    def test_parse_time_iso_format(self):
        """测试解析 ISO 格式时间"""
        result = self.normalizer.parse_time("2024-01-15 10:30:00")
        assert result is not None
        assert result.year == 2024
        assert result.month == 1
        assert result.day == 15

    def test_parse_time_chinese_format(self):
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

    def test_normalize_nursing_diagnosis_unknown_category(self):
        """测试标准化未知分类的护理诊断"""
        diagnosis = NursingDiagnosis(
            patient_id="P001",
            record_id="R001",
            diagnosis_code="NANDA001",
            diagnosis_text="低盐饮食护理",
            category=NursingCategory.UNKNOWN,
        )
        normalized = self.normalizer.normalize_nursing_diagnosis(diagnosis)
        assert normalized.category == NursingCategory.DIET
        assert normalized.sub_category == DietType.LOW_SALT.value

    def test_normalize_nursing_diagnosis_activity(self):
        """测试标准化活动类护理诊断"""
        diagnosis = NursingDiagnosis(
            patient_id="P001",
            record_id="R002",
            diagnosis_code="NANDA002",
            diagnosis_text="绝对卧床",
            category=NursingCategory.UNKNOWN,
        )
        normalized = self.normalizer.normalize_nursing_diagnosis(diagnosis)
        assert normalized.category == NursingCategory.ACTIVITY
        assert normalized.sub_category == ActivityType.ABSOLUTE_BED_REST.value

    def test_normalize_nursing_diagnoses_batch(self):
        """测试批量标准化"""
        diagnoses = [
            NursingDiagnosis(
                patient_id="P001",
                record_id="R001",
                diagnosis_code="NANDA001",
                diagnosis_text="低盐饮食",
                category=NursingCategory.UNKNOWN,
            ),
            NursingDiagnosis(
                patient_id="P001",
                record_id="R002",
                diagnosis_code="NANDA002",
                diagnosis_text="绝对卧床",
                category=NursingCategory.UNKNOWN,
            ),
        ]
        normalized = self.normalizer.normalize_nursing_diagnoses(diagnoses)
        assert len(normalized) == 2
        assert normalized[0].category == NursingCategory.DIET
        assert normalized[1].category == NursingCategory.ACTIVITY


class TestNursingDiagnosisModel:
    """测试 NursingDiagnosis 模型"""

    def test_get_diet_type(self):
        """测试 get_diet_type 方法"""
        diagnosis = NursingDiagnosis(
            patient_id="P001",
            record_id="R001",
            diagnosis_code="NANDA001",
            diagnosis_text="低盐饮食",
            category=NursingCategory.DIET,
        )
        assert diagnosis.get_diet_type() == DietType.LOW_SALT

    def test_get_activity_type(self):
        """测试 get_activity_type 方法"""
        diagnosis = NursingDiagnosis(
            patient_id="P001",
            record_id="R001",
            diagnosis_code="NANDA001",
            diagnosis_text="绝对卧床",
            category=NursingCategory.ACTIVITY,
        )
        assert diagnosis.get_activity_type() == ActivityType.ABSOLUTE_BED_REST

    def test_to_dict(self):
        """测试转换为字典"""
        diagnosis = NursingDiagnosis(
            patient_id="P001",
            record_id="R001",
            diagnosis_code="NANDA001",
            diagnosis_text="低盐饮食",
            category=NursingCategory.DIET,
        )
        data = diagnosis.to_dict()
        assert data["patient_id"] == "P001"
        assert data["record_id"] == "R001"
        assert data["category"] == "diet"

    def test_from_dict(self):
        """测试从字典创建"""
        data = {
            "patient_id": "P001",
            "record_id": "R001",
            "diagnosis_code": "NANDA001",
            "diagnosis_text": "低盐饮食",
            "category": "diet",
            "record_time": "2024-01-15T10:30:00",
        }
        diagnosis = NursingDiagnosis.from_dict(data)
        assert diagnosis.patient_id == "P001"
        assert diagnosis.category == NursingCategory.DIET


class TestModuleFunctions:
    """测试 NursingNormalizer 实例方法（通过 normalizer 对象调用）"""

    def test_extract_diet_type_via_normalizer(self):
        """测试通过 normalizer 实例提取饮食类型"""
        normalizer = NursingNormalizer()
        assert normalizer.extract_diet_type("低盐饮食") == DietType.LOW_SALT
        assert normalizer.extract_diet_type("低脂饮食") == DietType.LOW_FAT

    def test_extract_activity_type_via_normalizer(self):
        """测试通过 normalizer 实例提取活动类型"""
        normalizer = NursingNormalizer()
        assert normalizer.extract_activity_type("绝对卧床") == ActivityType.ABSOLUTE_BED_REST
        assert normalizer.extract_activity_type("卧床休息") == ActivityType.BED_REST

    def test_extract_category_via_normalizer(self):
        """测试通过 normalizer 实例提取分类"""
        normalizer = NursingNormalizer()
        category, sub = normalizer.extract_category("低盐饮食")
        assert category == NursingCategory.DIET
