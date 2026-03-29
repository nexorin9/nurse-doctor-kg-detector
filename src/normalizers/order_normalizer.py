"""
医嘱数据标准化模块

实现医嘱数据标准化：药品通用名映射、剂量单位统一、给药途径标准化、频次标准化，
支持从 HIS CSV/Excel 导入并转换为统一格式。
"""

import re
import csv
from datetime import datetime
from typing import Optional, List, Dict, Any, Tuple
from pathlib import Path

from src.models.order import MedicalOrder, OrderType, RouteType, FrequencyType


# ============================================================================
# 药品通用名 → 别名映射表
# ============================================================================

DRUG_GENERIC_NAME_MAP: Dict[str, str] = {
    # 抗生素类
    "阿莫西林": "阿莫西林",
    "阿莫仙": "阿莫西林",
    "安莫西林": "阿莫西林",
    "头孢氨苄": "头孢氨苄",
    "先锋Ⅳ": "头孢氨苄",
    "头孢克洛": "头孢克洛",
    "希克劳": "头孢克洛",
    "头孢呋辛": "头孢呋辛",
    "西力欣": "头孢呋辛",
    "头孢曲松": "头孢曲松",
    "罗氏芬": "头孢曲松",
    "头孢他啶": "头孢他啶",
    "复达欣": "头孢他啶",
    "阿奇霉素": "阿奇霉素",
    "希舒美": "阿奇霉素",
    "左氧氟沙星": "左氧氟沙星",
    "可乐必妥": "左氧氟沙星",
    "莫西沙星": "莫西沙星",
    "拜复乐": "莫西沙星",
    # 心血管类
    "硝酸甘油": "硝酸甘油",
    "硝普钠": "硝普钠",
    "氨氯地平": "氨氯地平",
    "络活喜": "氨氯地平",
    "硝苯地平": "硝苯地平",
    "拜新同": "硝苯地平",
    "贝那普利": "贝那普利",
    "洛汀新": "贝那普利",
    "培哚普利": "培哚普利",
    "雅施达": "培哚普利",
    # 糖尿病类
    "二甲双胍": "二甲双胍",
    "格华止": "二甲双胍",
    "阿卡波糖": "阿卡波糖",
    "拜糖平": "阿卡波糖",
    "瑞格列奈": "瑞格列奈",
    "诺和龙": "瑞格列奈",
    "胰岛素": "胰岛素",
    "诺和灵": "胰岛素",
    # 镇痛类
    "布洛芬": "布洛芬",
    "芬必得": "布洛芬",
    "对乙酰氨基酚": "对乙酰氨基酚",
    "泰诺林": "对乙酰氨基酚",
    "曲马多": "曲马多",
    "奇曼丁": "曲马多",
    # 消化系统类
    "奥美拉唑": "奥美拉唑",
    "洛赛克": "奥美拉唑",
    "泮托拉唑": "泮托拉唑",
    "泮立苏": "泮托拉唑",
    "兰索拉唑": "兰索拉唑",
    "达克普隆": "兰索拉唑",
    # 输液/电解质类
    "氯化钠": "氯化钠",
    "生理盐水": "氯化钠",
    "NS": "氯化钠",
    "葡萄糖": "葡萄糖",
    "GS": "葡萄糖",
    "乳酸钠林格": "乳酸钠林格",
    "林格": "乳酸钠林格",
    "羟乙基淀粉": "羟乙基淀粉",
    "万汶": "羟乙基淀粉",
    # 利尿剂类
    "呋塞米": "呋塞米",
    "速尿": "呋塞米",
    "氢氯噻嗪": "氢氯噻嗪",
    "双氢克尿噻": "氢氯噻嗪",
    "螺内酯": "螺内酯",
    "安体舒通": "螺内酯",
    # 激素类
    "甲泼尼龙": "甲泼尼龙",
    "美卓乐": "甲泼尼龙",
    "地塞米松": "地塞米松",
    "泼尼松": "泼尼松",
    "强的松": "泼尼松",
    # 抗凝类
    "低分子肝素": "低分子肝素",
    "速碧林": "低分子肝素",
    "那屈肝素": "低分子肝素",
    "华法林": "华法林",
    "可密定": "华法林",
    # 祛痰类
    "氨溴索": "氨溴索",
    "沐舒坦": "氨溴索",
    "溴己新": "溴己新",
    "必嗽平": "溴己新",
    # 镇静类
    "地西泮": "地西泮",
    "安定": "地西泮",
    "咪达唑仑": "咪达唑仑",
    "力月西": "咪达唑仑",
    "吗啡": "吗啡",
}


# ============================================================================
# 剂量单位标准化映射
# ============================================================================

DOSAGE_UNIT_MAP: Dict[str, str] = {
    # 体积单位
    "ml": "mL",
    "ML": "mL",
    "mL": "mL",
    "cc": "mL",
    "CC": "mL",
    "立方厘米": "mL",
    "升": "L",
    "L": "L",
    # 重量单位
    "g": "g",
    "G": "g",
    "mg": "mg",
    "MG": "mg",
    "ug": "μg",
    "UG": "μg",
    "μg": "μg",
    "mcg": "μg",
    "MCG": "μg",
    "kg": "kg",
    "KG": "kg",
    # 特殊单位
    "iu": "IU",
    "IU": "IU",
    "u": "U",
    "U": "U",
    "万u": "万U",
    "万U": "万U",
    "百万u": "百万U",
    # 片剂/胶囊
    "片": "片",
    "粒": "粒",
    "颗": "粒",
    "支": "支",
    "瓶": "瓶",
    # 浓度
    "%": "%",
}


# ============================================================================
# 给药途径标准化映射
# ============================================================================

ROUTE_MAP: Dict[str, RouteType] = {
    # 口服
    "口服": RouteType.ORAL,
    "po": RouteType.ORAL,
    "PO": RouteType.ORAL,
    "po.": RouteType.ORAL,
    "内服": RouteType.ORAL,
    "顿服": RouteType.ORAL,
    # 静脉注射
    "静脉注射": RouteType.IV,
    "iv": RouteType.IV,
    "IV": RouteType.IV,
    "iv.": RouteType.IV,
    "静注": RouteType.IV,
    "静推": RouteType.IV,
    "静滴": RouteType.IV,
    "静脉点滴": RouteType.IV,
    "输液": RouteType.IV,
    # 肌肉注射
    "肌肉注射": RouteType.IM,
    "im": RouteType.IM,
    "IM": RouteType.IM,
    "肌注": RouteType.IM,
    "肌肉": RouteType.IM,
    # 皮下注射
    "皮下注射": RouteType.SC,
    "sc": RouteType.SC,
    "SC": RouteType.SC,
    "皮注": RouteType.SC,
    # 皮内注射
    "皮内注射": RouteType.ID,
    "id": RouteType.ID,
    "ID": RouteType.ID,
    # 吸入
    "吸入": RouteType.INHALATION,
    "雾化": RouteType.INHALATION,
    "雾化吸入": RouteType.INHALATION,
    "喷雾": RouteType.INHALATION,
    # 局部用药
    "局部": RouteType.TOPICAL,
    "外用": RouteType.TOPICAL,
    " topical": RouteType.TOPICAL,
    "外涂": RouteType.TOPICAL,
    "涂抹": RouteType.TOPICAL,
    # 直肠给药
    "直肠": RouteType.RECTAL,
    "灌肠": RouteType.RECTAL,
    "纳肛": RouteType.RECTAL,
    # 舌下含服
    "舌下": RouteType.SUBLINGUAL,
    "含服": RouteType.SUBLINGUAL,
    "舌下含服": RouteType.SUBLINGUAL,
    # 经皮给药
    "经皮": RouteType.TRANSDERMAL,
    "贴皮": RouteType.TRANSDERMAL,
    "透皮": RouteType.TRANSDERMAL,
    "贴敷": RouteType.TRANSDERMAL,
}


# ============================================================================
# 频次标准化映射
# ============================================================================

FREQUENCY_MAP: Dict[str, FrequencyType] = {
    # 标准频次
    "qd": FrequencyType.QD,
    "QD": FrequencyType.QD,
    "每日一次": FrequencyType.QD,
    "每日1次": FrequencyType.QD,
    "一天一次": FrequencyType.QD,
    "bid": FrequencyType.BID,
    "BID": FrequencyType.BID,
    "每日两次": FrequencyType.BID,
    "每日2次": FrequencyType.BID,
    "一天两次": FrequencyType.BID,
    "tid": FrequencyType.TID,
    "TID": FrequencyType.TID,
    "每日三次": FrequencyType.TID,
    "每日3次": FrequencyType.TID,
    "一天三次": FrequencyType.TID,
    "qid": FrequencyType.QID,
    "QID": FrequencyType.QID,
    "每日四次": FrequencyType.QID,
    "每日4次": FrequencyType.QID,
    "一天四次": FrequencyType.QID,
    "qn": FrequencyType.QN,
    "QN": FrequencyType.QN,
    "每晚一次": FrequencyType.QN,
    "睡前": FrequencyType.QN,
    "qh": FrequencyType.QH,
    "QH": FrequencyType.QH,
    "每小时": FrequencyType.QH,
    "q2h": FrequencyType.Q2H,
    "Q2H": FrequencyType.Q2H,
    "每2小时": FrequencyType.Q2H,
    "q4h": FrequencyType.Q4H,
    "Q4H": FrequencyType.Q4H,
    "每4小时": FrequencyType.Q4H,
    "q6h": FrequencyType.Q6H,
    "Q6H": FrequencyType.Q6H,
    "每6小时": FrequencyType.Q6H,
    "q8h": FrequencyType.Q8H,
    "Q8H": FrequencyType.Q8H,
    "每8小时": FrequencyType.Q8H,
    "q12h": FrequencyType.Q12H,
    "Q12H": FrequencyType.Q12H,
    "每12小时": FrequencyType.Q12H,
    # 特殊频次
    "prn": FrequencyType.PRN,
    "PRN": FrequencyType.PRN,
    "需要时": FrequencyType.PRN,
    "必要时": FrequencyType.PRN,
    "sos": FrequencyType.PRN,
    "stat": FrequencyType.STAT,
    "STAT": FrequencyType.STAT,
    "立即": FrequencyType.STAT,
    "st": FrequencyType.STAT,
    "once": FrequencyType.ONCE,
    "ONCE": FrequencyType.ONCE,
    "一次性": FrequencyType.ONCE,
    "顿服": FrequencyType.ONCE,
}


# ============================================================================
# 医嘱类型标准化映射
# ============================================================================

ORDER_TYPE_MAP: Dict[str, OrderType] = {
    "药品": OrderType.MEDICATION,
    "药": OrderType.MEDICATION,
    "口服药": OrderType.MEDICATION,
    "针剂": OrderType.MEDICATION,
    "输液": OrderType.MEDICATION,
    "注射": OrderType.MEDICATION,
    "medication": OrderType.MEDICATION,
    "检验": OrderType.LAB,
    "化验": OrderType.LAB,
    "lab": OrderType.LAB,
    "检查": OrderType.IMAGING,
    "影像": OrderType.IMAGING,
    "x光": OrderType.IMAGING,
    "b超": OrderType.IMAGING,
    "ct": OrderType.IMAGING,
    "mri": OrderType.IMAGING,
    "imaging": OrderType.IMAGING,
    "护理": OrderType.NURSING,
    "护理医嘱": OrderType.NURSING,
    "nursing": OrderType.NURSING,
    "饮食": OrderType.DIET,
    "diet": OrderType.DIET,
    "治疗": OrderType.TREATMENT,
    "treatment": OrderType.TREATMENT,
    "手术": OrderType.SURGERY,
    "surgery": OrderType.SURGERY,
}


class OrderNormalizer:
    """
    医嘱数据标准化器

    提供医嘱数据的标准化功能，包括：
    - 药品通用名标准化
    - 剂量单位标准化
    - 给药途径标准化
    - 频次标准化
    - CSV/Excel 文件导入
    """

    def __init__(self):
        """初始化标准化器"""
        self.generic_name_map = DRUG_GENERIC_NAME_MAP.copy()
        self.dosage_unit_map = DOSAGE_UNIT_MAP.copy()
        self.route_map = ROUTE_MAP.copy()
        self.frequency_map = FREQUENCY_MAP.copy()
        self.order_type_map = ORDER_TYPE_MAP.copy()

    def normalize_generic_name(self, name: str) -> str:
        """
        标准化药品通用名

        Args:
            name: 药品名称（可能是商品名、别名或通用名）

        Returns:
            标准化后的通用名
        """
        if not name:
            return ""

        name = name.strip()

        # 直接查找映射表
        if name in self.generic_name_map:
            return self.generic_name_map[name]

        # 模糊匹配：检查是否包含某个通用名
        for alias, generic in self.generic_name_map.items():
            if alias in name or name in alias:
                return generic

        # 无法识别，返回原值
        return name

    def normalize_dosage_unit(self, unit: str) -> str:
        """
        标准化剂量单位

        Args:
            unit: 原始单位字符串

        Returns:
            标准化后的单位
        """
        if not unit:
            return ""

        unit = unit.strip()

        # 直接查找
        if unit in self.dosage_unit_map:
            return self.dosage_unit_map[unit]

        # 大小写不敏感查找
        for key, value in self.dosage_unit_map.items():
            if key.lower() == unit.lower():
                return value

        return unit

    def normalize_route(self, route: str) -> Tuple[RouteType, str]:
        """
        标准化给药途径

        Args:
            route: 原始途径描述

        Returns:
            (标准化的RouteType, 原始描述)
        """
        if not route:
            return RouteType.OTHER, ""

        route = route.strip()

        # 直接查找
        if route in self.route_map:
            return self.route_map[route], route

        # 模糊匹配
        for key, value in self.route_map.items():
            if key in route or route in key:
                return value, route

        return RouteType.OTHER, route

    def normalize_frequency(self, frequency: str) -> Tuple[FrequencyType, str]:
        """
        标准化频次

        Args:
            frequency: 原始频次描述

        Returns:
            (标准化的FrequencyType, 原始描述)
        """
        if not frequency:
            return FrequencyType.OTHER, ""

        frequency = frequency.strip().lower()

        # 直接查找
        if frequency in self.frequency_map:
            return self.frequency_map[frequency], frequency

        # 模糊匹配
        for key, value in self.frequency_map.items():
            if key.lower() in frequency or frequency in key.lower():
                return value, frequency

        return FrequencyType.OTHER, frequency

    def normalize_order_type(self, order_type: str) -> OrderType:
        """
        标准化医嘱类型

        Args:
            order_type: 原始类型描述

        Returns:
            标准化的OrderType
        """
        if not order_type:
            return OrderType.OTHER

        order_type = order_type.strip()

        # 直接查找
        if order_type in self.order_type_map:
            return self.order_type_map[order_type]

        # 模糊匹配
        for key, value in self.order_type_map.items():
            if key in order_type or order_type in key:
                return value

        return OrderType.OTHER

    def parse_dosage(self, dosage_str: str) -> Tuple[float, str]:
        """
        解析剂量字符串，提取数值和单位

        Args:
            dosage_str: 剂量描述，如 "500mg"、"10 mL"

        Returns:
            (数值, 原始单位字符串)
        """
        if not dosage_str:
            return 0.0, ""

        dosage_str = str(dosage_str).strip()

        # 匹配数字（包括小数）
        match = re.search(r'[\d.]+', dosage_str)
        if match:
            try:
                value = float(match.group())
            except ValueError:
                value = 0.0
        else:
            value = 0.0

        return value, dosage_str

    def parse_order_text(self, order_text: str) -> Dict[str, Any]:
        """
        从医嘱文本中提取结构化信息

        Args:
            order_text: 医嘱文本内容

        Returns:
            包含提取信息的字典
        """
        result = {
            "generic_name": "",
            "dosage": 0.0,
            "dosage_unit": "",
            "route": "",
            "frequency": "",
            "volume": 0.0,
            "volume_unit": "",
        }

        if not order_text:
            return result

        text = order_text.strip()

        # 提取剂量信息 (如 "500mg", "10mL")
        dosage_match = re.search(r'(\d+(?:\.\d+)?)\s*(mg|g|mL|ml|μg|ug|IU|U|万U|片|粒|支)', text, re.IGNORECASE)
        if dosage_match:
            result["dosage"] = float(dosage_match.group(1))
            result["dosage_unit"] = self.normalize_dosage_unit(dosage_match.group(2))

        # 提取输液量 (如 "500ml 氯化钠")
        volume_match = re.search(r'(\d+(?:\.\d+)?)\s*(mL|ml|L)', text, re.IGNORECASE)
        if volume_match:
            result["volume"] = float(volume_match.group(1))
            result["volume_unit"] = self.normalize_dosage_unit(volume_match.group(2))

        # 尝试提取药品名（去除剂量后）
        name = text
        # 去除剂量部分
        name = re.sub(r'\d+(?:\.\d+)?\s*(?:mg|g|mL|ml|μg|ug|IU|U|万U|片|粒|支)', '', name, flags=re.IGNORECASE)
        # 去除常见修饰词
        name = re.sub(r'(?:注射|口服|静注|静滴|输液|滴注)', '', name)
        name = name.strip()

        if name:
            result["generic_name"] = self.normalize_generic_name(name)

        return result

    def normalize_order(self, order: MedicalOrder) -> MedicalOrder:
        """
        标准化单个医嘱对象

        Args:
            order: 原始医嘱对象

        Returns:
            标准化后的医嘱对象
        """
        # 标准化药品通用名
        if order.generic_name:
            order.generic_name = self.normalize_generic_name(order.generic_name)

        if not order.generic_name and order.order_text:
            # 从医嘱文本中提取
            parsed = self.parse_order_text(order.order_text)
            if parsed["generic_name"]:
                order.generic_name = parsed["generic_name"]

        # 标准化剂量单位
        if order.dosage_unit:
            order.dosage_unit = self.normalize_dosage_unit(order.dosage_unit)

        # 标准化给药途径
        if order.route:
            route_type, _ = self.normalize_route(order.route)
            # route 是字符串字段，保留原始描述
            pass

        # 标准化频次
        if order.frequency:
            freq_type, _ = self.normalize_frequency(order.frequency)
            # frequency 是字符串字段，保留原始描述
            pass

        return order

    def normalize_orders(self, orders: List[MedicalOrder]) -> List[MedicalOrder]:
        """
        批量标准化医嘱

        Args:
            orders: 医嘱列表

        Returns:
            标准化后的医嘱列表
        """
        return [self.normalize_order(order) for order in orders]


class CSVOrderParser:
    """CSV 格式医嘱文件解析器"""

    def __init__(self, normalizer: Optional[OrderNormalizer] = None):
        self.normalizer = normalizer or OrderNormalizer()

    def parse(self, file_path: str, encoding: str = "utf-8") -> List[MedicalOrder]:
        """
        解析 CSV 文件

        Args:
            file_path: CSV 文件路径
            encoding: 文件编码，默认 utf-8

        Returns:
            医嘱对象列表
        """
        orders = []

        with open(file_path, 'r', encoding=encoding) as f:
            reader = csv.DictReader(f)

            for row in reader:
                order = self._parse_row(row)
                if order:
                    orders.append(order)

        return orders

    def _parse_row(self, row: Dict[str, str]) -> Optional[MedicalOrder]:
        """
        解析单行数据

        Args:
            row: CSV 行数据（字典形式）

        Returns:
            医嘱对象，如果不合法则返回 None
        """
        # 映射常见列名
        field_map = self._get_field_map()

        data = {}
        for row_key, row_value in row.items():
            if not row_key:
                continue
            row_key_lower = row_key.lower().strip()
            for standard_key, patterns in field_map.items():
                for pattern in patterns:
                    if pattern in row_key_lower:
                        data[standard_key] = row_value.strip()
                        break

        # 验证必填字段
        if not data.get("patient_id") or not data.get("order_id"):
            return None

        # 解析医嘱类型
        order_type = OrderType.OTHER
        if "order_type" in data:
            order_type = self.normalizer.normalize_order_type(data["order_type"])

        # 解析时间
        start_time = datetime.now()
        if "start_time" in data:
            try:
                start_time = datetime.fromisoformat(data["start_time"])
            except ValueError:
                try:
                    start_time = datetime.strptime(data["start_time"], "%Y-%m-%d %H:%M:%S")
                except ValueError:
                    pass

        end_time = None
        if "end_time" in data:
            try:
                end_time = datetime.fromisoformat(data["end_time"])
            except ValueError:
                try:
                    end_time = datetime.strptime(data["end_time"], "%Y-%m-%d %H:%M:%S")
                except ValueError:
                    pass

        # 解析剂量
        dosage = 0.0
        if "dosage" in data:
            try:
                dosage = float(data["dosage"])
            except ValueError:
                pass

        # 创建医嘱对象
        order = MedicalOrder(
            patient_id=data["patient_id"],
            order_id=data["order_id"],
            order_type=order_type,
            order_text=data.get("order_text", ""),
            generic_name=data.get("generic_name", ""),
            brand_name=data.get("brand_name", ""),
            dosage=dosage,
            dosage_unit=data.get("dosage_unit", ""),
            route=data.get("route", ""),
            frequency=data.get("frequency", ""),
            start_time=start_time,
            end_time=end_time,
            doctor=data.get("doctor", ""),
            department=data.get("department", ""),
            executor=data.get("executor", ""),
            instructions=data.get("instructions", ""),
            notes=data.get("notes", ""),
        )

        return self.normalizer.normalize_order(order)

    def _get_field_map(self) -> Dict[str, List[str]]:
        """
        获取字段映射规则

        Returns:
            标准字段名到常见列名模式的映射
        """
        return {
            "patient_id": ["patient_id", "patientid", "患者id", "患者编号", "病案号"],
            "order_id": ["order_id", "orderid", "医嘱id", "医嘱编号", "orderno"],
            "order_type": ["order_type", "ordertype", "医嘱类型", "类型"],
            "order_text": ["order_text", "ordertext", "医嘱内容", "医嘱", "内容"],
            "generic_name": ["generic_name", "genericname", "通用名", "药品名称", "药名"],
            "brand_name": ["brand_name", "brandname", "商品名", "商品名称"],
            "dosage": ["dosage", "剂量", "药量"],
            "dosage_unit": ["dosage_unit", "dosageunit", "剂量单位", "单位"],
            "route": ["route", "途径", "给药途径", "用法"],
            "frequency": ["frequency", "频次", "频率", "用药频次"],
            "start_time": ["start_time", "starttime", "开始时间", "开嘱时间"],
            "end_time": ["end_time", "endtime", "结束时间", "停嘱时间"],
            "doctor": ["doctor", "医生", "开嘱医生", "医师"],
            "department": ["department", "科室", "病区", "department"],
            "executor": ["executor", "执行人", "护士", "执行护士"],
            "instructions": ["instructions", "注意事项", "说明", "医嘱说明"],
            "notes": ["notes", "备注", "备注信息"],
        }


class ExcelOrderParser:
    """Excel 格式医嘱文件解析器"""

    def __init__(self, normalizer: Optional[OrderNormalizer] = None):
        self.normalizer = normalizer or OrderNormalizer()

    def parse(self, file_path: str, sheet_name: Optional[str] = None) -> List[MedicalOrder]:
        """
        解析 Excel 文件

        Args:
            file_path: Excel 文件路径
            sheet_name: 工作表名称，默认为第一个工作表

        Returns:
            医嘱对象列表
        """
        try:
            import openpyxl
        except ImportError:
            raise ImportError("openpyxl is required for Excel parsing. Install it with: pip install openpyxl")

        orders = []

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

            order = self._parse_row(row_data)
            if order:
                orders.append(order)

        wb.close()
        return orders

    def _parse_row(self, row: Dict[str, Any]) -> Optional[MedicalOrder]:
        """
        解析单行数据

        Args:
            row: 行数据（字典形式，key为列名）

        Returns:
            医嘱对象，如果不合法则返回 None
        """
        # 映射常见列名
        field_map = self._get_field_map()

        data = {}
        for row_key, row_value in row.items():
            if not row_key or row_value is None:
                continue
            row_key_str = str(row_key).lower().strip()
            for standard_key, patterns in field_map.items():
                for pattern in patterns:
                    if pattern in row_key_str:
                        data[standard_key] = str(row_value).strip()
                        break

        # 验证必填字段
        if not data.get("patient_id") or not data.get("order_id"):
            return None

        # 解析医嘱类型
        order_type = OrderType.OTHER
        if "order_type" in data:
            order_type = self.normalizer.normalize_order_type(data["order_type"])

        # 解析时间
        start_time = datetime.now()
        if "start_time" in data:
            try:
                start_time = datetime.fromisoformat(str(data["start_time"]))
            except ValueError:
                try:
                    start_time = datetime.strptime(str(data["start_time"]), "%Y-%m-%d %H:%M:%S")
                except ValueError:
                    pass

        end_time = None
        if "end_time" in data:
            try:
                end_time = datetime.fromisoformat(str(data["end_time"]))
            except ValueError:
                try:
                    end_time = datetime.strptime(str(data["end_time"]), "%Y-%m-%d %H:%M:%S")
                except ValueError:
                    pass

        # 解析剂量
        dosage = 0.0
        if "dosage" in data:
            try:
                dosage = float(data["dosage"])
            except ValueError:
                pass

        # 创建医嘱对象
        order = MedicalOrder(
            patient_id=data["patient_id"],
            order_id=data["order_id"],
            order_type=order_type,
            order_text=data.get("order_text", ""),
            generic_name=data.get("generic_name", ""),
            brand_name=data.get("brand_name", ""),
            dosage=dosage,
            dosage_unit=data.get("dosage_unit", ""),
            route=data.get("route", ""),
            frequency=data.get("frequency", ""),
            start_time=start_time,
            end_time=end_time,
            doctor=data.get("doctor", ""),
            department=data.get("department", ""),
            executor=data.get("executor", ""),
            instructions=data.get("instructions", ""),
            notes=data.get("notes", ""),
        )

        return self.normalizer.normalize_order(order)

    def _get_field_map(self) -> Dict[str, List[str]]:
        """
        获取字段映射规则

        Returns:
            标准字段名到常见列名模式的映射
        """
        return {
            "patient_id": ["patient_id", "patientid", "患者id", "患者编号", "病案号"],
            "order_id": ["order_id", "orderid", "医嘱id", "医嘱编号", "orderno"],
            "order_type": ["order_type", "ordertype", "医嘱类型", "类型"],
            "order_text": ["order_text", "ordertext", "医嘱内容", "医嘱", "内容"],
            "generic_name": ["generic_name", "genericname", "通用名", "药品名称", "药名"],
            "brand_name": ["brand_name", "brandname", "商品名", "商品名称"],
            "dosage": ["dosage", "剂量", "药量"],
            "dosage_unit": ["dosage_unit", "dosageunit", "剂量单位", "单位"],
            "route": ["route", "途径", "给药途径", "用法"],
            "frequency": ["frequency", "频次", "频率", "用药频次"],
            "start_time": ["start_time", "starttime", "开始时间", "开嘱时间"],
            "end_time": ["end_time", "endtime", "结束时间", "停嘱时间"],
            "doctor": ["doctor", "医生", "开嘱医生", "医师"],
            "department": ["department", "科室", "病区", "department"],
            "executor": ["executor", "执行人", "护士", "执行护士"],
            "instructions": ["instructions", "注意事项", "说明", "医嘱说明"],
            "notes": ["notes", "备注", "备注信息"],
        }


def load_orders_from_file(file_path: str, normalizer: Optional[OrderNormalizer] = None) -> List[MedicalOrder]:
    """
    从文件加载医嘱数据（自动识别格式）

    Args:
        file_path: 文件路径
        normalizer: 标准化器实例

    Returns:
        医嘱对象列表
    """
    path = Path(file_path)
    suffix = path.suffix.lower()

    if suffix == ".csv":
        parser = CSVOrderParser(normalizer)
        return parser.parse(file_path)
    elif suffix in [".xlsx", ".xls"]:
        parser = ExcelOrderParser(normalizer)
        return parser.parse(file_path)
    else:
        raise ValueError(f"Unsupported file format: {suffix}. Supported formats: .csv, .xlsx, .xls")
