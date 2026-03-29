"""
测试医嘱标准化模块
"""

import pytest
from datetime import datetime

from src.models.order import MedicalOrder, OrderType, RouteType, FrequencyType, OrderStatus
from src.normalizers.order_normalizer import (
    OrderNormalizer,
    CSVOrderParser,
    ExcelOrderParser,
)


class TestOrderNormalizer:
    """测试 OrderNormalizer 类"""

    def setup_method(self):
        """每个测试方法前初始化"""
        self.normalizer = OrderNormalizer()

    def test_normalize_generic_name_direct(self):
        """测试直接映射通用名"""
        assert self.normalizer.normalize_generic_name("阿莫西林") == "阿莫西林"
        assert self.normalizer.normalize_generic_name("阿莫仙") == "阿莫西林"
        assert self.normalizer.normalize_generic_name("头孢氨苄") == "头孢氨苄"

    def test_normalize_generic_name_alias(self):
        """测试别名映射"""
        assert self.normalizer.normalize_generic_name("希克劳") == "头孢克洛"
        assert self.normalizer.normalize_generic_name("罗氏芬") == "头孢曲松"
        assert self.normalizer.normalize_generic_name("格华止") == "二甲双胍"

    def test_normalize_generic_name_unknown(self):
        """测试未知通用名"""
        assert self.normalizer.normalize_generic_name("未知药品") == "未知药品"
        assert self.normalizer.normalize_generic_name("") == ""

    def test_normalize_dosage_unit(self):
        """测试剂量单位标准化"""
        assert self.normalizer.normalize_dosage_unit("ml") == "mL"
        assert self.normalizer.normalize_dosage_unit("ML") == "mL"
        assert self.normalizer.normalize_dosage_unit("mg") == "mg"
        assert self.normalizer.normalize_dosage_unit("μg") == "μg"
        assert self.normalizer.normalize_dosage_unit("ug") == "μg"

    def test_normalize_dosage_unit_case_insensitive(self):
        """测试剂量单位标准化大小写不敏感"""
        assert self.normalizer.normalize_dosage_unit("ML") == "mL"
        assert self.normalizer.normalize_dosage_unit("MG") == "mg"

    def test_normalize_route_iv(self):
        """测试静脉途径标准化"""
        route_type, _ = self.normalizer.normalize_route("静脉注射")
        assert route_type == RouteType.IV

        route_type, _ = self.normalizer.normalize_route("静滴")
        assert route_type == RouteType.IV

        route_type, _ = self.normalizer.normalize_route("输液")
        assert route_type == RouteType.IV

    def test_normalize_route_oral(self):
        """测试口服途径标准化"""
        route_type, _ = self.normalizer.normalize_route("口服")
        assert route_type == RouteType.ORAL

        route_type, _ = self.normalizer.normalize_route("po")
        assert route_type == RouteType.ORAL

    def test_normalize_route_im(self):
        """测试肌肉注射途径标准化"""
        route_type, _ = self.normalizer.normalize_route("肌肉注射")
        assert route_type == RouteType.IM

        route_type, _ = self.normalizer.normalize_route("肌注")
        assert route_type == RouteType.IM

    def test_normalize_route_unknown(self):
        """测试未知途径"""
        route_type, _ = self.normalizer.normalize_route("")
        assert route_type == RouteType.OTHER

        route_type, _ = self.normalizer.normalize_route("未知途径")
        assert route_type == RouteType.OTHER

    def test_normalize_frequency_qd(self):
        """测试每日一次频次标准化"""
        freq_type, _ = self.normalizer.normalize_frequency("qd")
        assert freq_type == FrequencyType.QD

        freq_type, _ = self.normalizer.normalize_frequency("每日一次")
        assert freq_type == FrequencyType.QD

    def test_normalize_frequency_bid(self):
        """测试每日两次频次标准化"""
        freq_type, _ = self.normalizer.normalize_frequency("bid")
        assert freq_type == FrequencyType.BID

        freq_type, _ = self.normalizer.normalize_frequency("每日两次")
        assert freq_type == FrequencyType.BID

    def test_normalize_frequency_prn(self):
        """测试需要时频次标准化"""
        freq_type, _ = self.normalizer.normalize_frequency("prn")
        assert freq_type == FrequencyType.PRN

        freq_type, _ = self.normalizer.normalize_frequency("必要时")
        assert freq_type == FrequencyType.PRN

    def test_normalize_frequency_stat(self):
        """测试立即频次标准化"""
        freq_type, _ = self.normalizer.normalize_frequency("st")
        assert freq_type == FrequencyType.STAT

        freq_type, _ = self.normalizer.normalize_frequency("立即")
        assert freq_type == FrequencyType.STAT

    def test_normalize_frequency_unknown(self):
        """测试未知频次"""
        freq_type, _ = self.normalizer.normalize_frequency("")
        assert freq_type == FrequencyType.OTHER

    def test_normalize_order_type_medication(self):
        """测试药品医嘱类型标准化"""
        assert self.normalizer.normalize_order_type("药品") == OrderType.MEDICATION
        assert self.normalizer.normalize_order_type("针剂") == OrderType.MEDICATION
        assert self.normalizer.normalize_order_type("输液") == OrderType.MEDICATION

    def test_normalize_order_type_lab(self):
        """测试检验医嘱类型标准化"""
        assert self.normalizer.normalize_order_type("检验") == OrderType.LAB
        assert self.normalizer.normalize_order_type("化验") == OrderType.LAB

    def test_parse_dosage(self):
        """测试解析剂量字符串"""
        value, unit = self.normalizer.parse_dosage("500mg")
        assert value == 500.0
        assert "500mg" in unit

        value, unit = self.normalizer.parse_dosage("10mL")
        assert value == 10.0

    def test_parse_dosage_invalid(self):
        """测试解析无效剂量"""
        value, unit = self.normalizer.parse_dosage("")
        assert value == 0.0

    def test_parse_order_text(self):
        """测试解析医嘱文本"""
        result = self.normalizer.parse_order_text("0.9%氯化钠注射液 500ml")
        assert result["volume"] == 500.0
        assert "氯化钠" in result["generic_name"] or result["generic_name"] != ""

    def test_normalize_order(self):
        """测试标准化医嘱"""
        order = MedicalOrder(
            patient_id="P001",
            order_id="O001",
            order_type=OrderType.MEDICATION,
            order_text="0.9%氯化钠注射液 500ml",
            generic_name="希克劳",
            dosage=0.0,
            dosage_unit="mL",
            route="静滴",
            frequency="qd",
        )
        normalized = self.normalizer.normalize_order(order)
        # generic_name 已设置，不会被 parse_order_text 覆盖
        assert normalized.generic_name == "头孢克洛"
        # dosage_unit 会被标准化
        assert normalized.dosage_unit == "mL"


class TestMedicalOrderModel:
    """测试 MedicalOrder 模型"""

    def test_is_medication(self):
        """测试 is_medication 方法"""
        order = MedicalOrder(
            patient_id="P001",
            order_id="O001",
            order_type=OrderType.MEDICATION,
            order_text="药品医嘱",
        )
        assert order.is_medication() is True

        order = MedicalOrder(
            patient_id="P001",
            order_id="O001",
            order_type=OrderType.LAB,
            order_text="检验医嘱",
        )
        assert order.is_medication() is False

    def test_is_iv_medication(self):
        """测试 is_iv_medication 方法"""
        order = MedicalOrder(
            patient_id="P001",
            order_id="O001",
            order_type=OrderType.MEDICATION,
            order_text="0.9%氯化钠注射液",
            route="静脉注射",
        )
        assert order.is_iv_medication() is True

    def test_is_high_salt_infusion(self):
        """测试 is_high_salt_infusion 方法"""
        order = MedicalOrder(
            patient_id="P001",
            order_id="O001",
            order_type=OrderType.MEDICATION,
            order_text="0.9%氯化钠注射液 500ml",
            route="静脉注射",
        )
        assert order.is_high_salt_infusion() is True

    def test_get_sodium_content(self):
        """测试 get_sodium_content 方法"""
        order = MedicalOrder(
            patient_id="P001",
            order_id="O001",
            order_type=OrderType.MEDICATION,
            order_text="0.9%氯化钠注射液 500ml",
            route="静脉注射",
        )
        assert order.get_sodium_content() == 0.9

        order = MedicalOrder(
            patient_id="P001",
            order_id="O001",
            order_type=OrderType.MEDICATION,
            order_text="10%氯化钠注射液",
            route="静脉注射",
        )
        assert order.get_sodium_content() == 10.0

    def test_get_infusion_volume(self):
        """测试 get_infusion_volume 方法"""
        order = MedicalOrder(
            patient_id="P001",
            order_id="O001",
            order_type=OrderType.MEDICATION,
            order_text="0.9%氯化钠注射液 500ml",
            route="静脉注射",
        )
        assert order.get_infusion_volume() == 500.0

    def test_to_dict(self):
        """测试转换为字典"""
        order = MedicalOrder(
            patient_id="P001",
            order_id="O001",
            order_type=OrderType.MEDICATION,
            order_text="0.9%氯化钠注射液 500ml",
        )
        data = order.to_dict()
        assert data["patient_id"] == "P001"
        assert data["order_id"] == "O001"
        assert data["order_type"] == "medication"

    def test_from_dict(self):
        """测试从字典创建"""
        data = {
            "patient_id": "P001",
            "order_id": "O001",
            "order_type": "medication",
            "order_text": "药品医嘱",
            "start_time": "2024-01-15T10:30:00",
        }
        order = MedicalOrder.from_dict(data)
        assert order.patient_id == "P001"
        assert order.order_type == OrderType.MEDICATION


class TestOrderNormalizerModuleFunctions:
    """测试 OrderNormalizer 实例方法（通过 normalizer 对象调用）"""

    def test_normalize_generic_name_via_normalizer(self):
        """测试通过 normalizer 实例标准化通用名"""
        normalizer = OrderNormalizer()
        assert normalizer.normalize_generic_name("希克劳") == "头孢克洛"
        assert normalizer.normalize_generic_name("格华止") == "二甲双胍"

    def test_normalize_dosage_unit_via_normalizer(self):
        """测试通过 normalizer 实例标准化剂量单位"""
        normalizer = OrderNormalizer()
        assert normalizer.normalize_dosage_unit("ml") == "mL"
        assert normalizer.normalize_dosage_unit("MG") == "mg"
