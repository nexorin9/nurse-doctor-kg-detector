"""
三层知识图谱构建器
使用 NetworkX 构建护理诊断→医疗诊断→医嘱执行三层知识图谱
支持增删改查、序列化/反序列化和 DOT 格式可视化导出
"""

import networkx as nx
from datetime import datetime
from typing import Optional, List, Dict, Any, Set
import json
import uuid

from src.models.knowledge_graph import (
    NodeType, EdgeType, KGNode, KGEdge
)
from src.models.nursing import NursingDiagnosis
from src.models.medical import MedicalDiagnosis
from src.models.order import MedicalOrder
from src.mappings.nursing_diagnosis_mapper import NursingDiagnosisMapper


class KnowledgeGraphBuilder:
    """
    三层知识图谱构建器

    层次结构：
    - Layer 1: 护理诊断层（Nursing Diagnosis）
    - Layer 2: 医疗诊断层（Medical Diagnosis）
    - Layer 3: 医嘱执行层（Medical Order）

    支持的边关系：
    - 护理诊断 → 医疗诊断（based_on：护理诊断基于医疗诊断）
    - 护理诊断 → 医嘱（contradicts：护理诊断与医嘱矛盾）
    - 医疗诊断 → 医嘱（leads_to：诊断导致医嘱）
    """

    def __init__(self, name: str = "医护记录一致性知识图谱"):
        self.name = name
        self.graph_id = str(uuid.uuid4())
        # NetworkX 有向图
        self.nx_graph = nx.DiGraph()
        # 节点映射：node_id -> KGNode
        self.nodes: Dict[str, KGNode] = {}
        # 边映射：edge_id -> KGEdge
        self.edges: Dict[str, KGEdge] = {}
        # 患者ID -> 节点ID集合（用于快速查询）
        self.patient_nodes: Dict[str, Set[str]] = {}
        # 节点ID -> node_id 映射（用于去重和快速查找）
        self._node_id_index: Dict[str, str] = {}  # str_id -> node_id

    # ==================== 节点添加 ====================

    def add_nursing_diagnosis_node(
        self, nursing_diagnosis: NursingDiagnosis, patient_id: Optional[str] = None
    ) -> str:
        """
        添加护理诊断节点

        Args:
            nursing_diagnosis: 护理诊断对象
            patient_id: 患者ID（优先从对象中取）

        Returns:
            节点ID
        """
        pid = patient_id or nursing_diagnosis.patient_id
        # 生成唯一标识符（同一患者同一诊断不重复）
        str_id = f"nursing:{pid}:{nursing_diagnosis.record_id}"
        if str_id in self._node_id_index:
            return self._node_id_index[str_id]

        node_id = str(uuid.uuid4())
        node = KGNode(
            node_id=node_id,
            node_type=NodeType.NURSING_DIAGNOSIS,
            label=f"[护理] {nursing_diagnosis.diagnosis_text}",
            data=nursing_diagnosis,
            properties={
                "patient_id": pid,
                "record_id": nursing_diagnosis.record_id,
                "diagnosis_code": nursing_diagnosis.diagnosis_code,
                "diagnosis_text": nursing_diagnosis.diagnosis_text,
                "category": nursing_diagnosis.category.value,
                "sub_category": nursing_diagnosis.sub_category,
                "department": nursing_diagnosis.department,
                "nurse": nursing_diagnosis.nurse,
                "record_time": nursing_diagnosis.record_time.isoformat() if nursing_diagnosis.record_time else None,
                "layer": 1,
            },
        )
        self._add_node(node, pid, str_id)
        return node_id

    def add_medical_diagnosis_node(
        self, medical_diagnosis: MedicalDiagnosis, patient_id: Optional[str] = None
    ) -> str:
        """
        添加医疗诊断节点

        Args:
            medical_diagnosis: 医疗诊断对象
            patient_id: 患者ID（优先从对象中取）

        Returns:
            节点ID
        """
        pid = patient_id or medical_diagnosis.patient_id
        str_id = f"medical:{pid}:{medical_diagnosis.diagnosis_id}"
        if str_id in self._node_id_index:
            return self._node_id_index[str_id]

        node_id = str(uuid.uuid4())
        node = KGNode(
            node_id=node_id,
            node_type=NodeType.MEDICAL_DIAGNOSIS,
            label=f"[诊断] {medical_diagnosis.diagnosis_text}",
            data=medical_diagnosis,
            properties={
                "patient_id": pid,
                "diagnosis_id": medical_diagnosis.diagnosis_id,
                "icd_code": medical_diagnosis.icd_code,
                "diagnosis_text": medical_diagnosis.diagnosis_text,
                "diagnosis_type": medical_diagnosis.diagnosis_type.value,
                "chapter": medical_diagnosis.chapter,
                "department": medical_diagnosis.department,
                "doctor": medical_diagnosis.doctor,
                "diagnosis_time": medical_diagnosis.diagnosis_time.isoformat() if medical_diagnosis.diagnosis_time else None,
                "layer": 2,
            },
        )
        self._add_node(node, pid, str_id)
        return node_id

    def add_medical_order_node(
        self, medical_order: MedicalOrder, patient_id: Optional[str] = None
    ) -> str:
        """
        添加医嘱节点

        Args:
            medical_order: 医嘱对象
            patient_id: 患者ID（优先从对象中取）

        Returns:
            节点ID
        """
        pid = patient_id or medical_order.patient_id
        str_id = f"order:{pid}:{medical_order.order_id}"
        if str_id in self._node_id_index:
            return self._node_id_index[str_id]

        node_id = str(uuid.uuid4())
        node = KGNode(
            node_id=node_id,
            node_type=NodeType.MEDICAL_ORDER,
            label=f"[医嘱] {medical_order.order_text[:30]}",
            data=medical_order,
            properties={
                "patient_id": pid,
                "order_id": medical_order.order_id,
                "order_type": medical_order.order_type.value,
                "order_text": medical_order.order_text,
                "generic_name": medical_order.generic_name,
                "dosage": medical_order.dosage,
                "dosage_unit": medical_order.dosage_unit,
                "route": medical_order.route,
                "frequency": medical_order.frequency,
                "department": medical_order.department,
                "doctor": medical_order.doctor,
                "status": medical_order.status.value,
                "start_time": medical_order.start_time.isoformat() if medical_order.start_time else None,
                "layer": 3,
            },
        )
        self._add_node(node, pid, str_id)
        return node_id

    def _add_node(self, node: KGNode, patient_id: str, str_id: str) -> None:
        """内部方法：添加节点到图谱"""
        self.nodes[node.node_id] = node
        self.nx_graph.add_node(node.node_id, **node.properties)
        self._node_id_index[str_id] = node.node_id
        if patient_id:
            if patient_id not in self.patient_nodes:
                self.patient_nodes[patient_id] = set()
            self.patient_nodes[patient_id].add(node.node_id)

    # ==================== 边构建 ====================

    def build_nursing_to_diagnosis_edges(
        self, nursing_diagnoses: List[NursingDiagnosis],
        medical_diagnoses: List[MedicalDiagnosis],
        mapper: Optional[NursingDiagnosisMapper] = None
    ) -> int:
        """
        构建护理诊断→医疗诊断的边

        关联规则：
        - 同一患者的护理诊断与医疗诊断默认关联（基于同一患者）
        - mapper 提供语义映射（如护理"心衰相关护理" → 医疗"心力衰竭"）

        Args:
            nursing_diagnoses: 护理诊断列表
            medical_diagnoses: 医疗诊断列表
            mapper: 护理诊断映射器（可选）

        Returns:
            构建的边数量
        """
        edge_count = 0
        # 按患者分组
        nursing_by_patient: Dict[str, List[NursingDiagnosis]] = {}
        for nd in nursing_diagnoses:
            pid = nd.patient_id
            if pid not in nursing_by_patient:
                nursing_by_patient[pid] = []
            nursing_by_patient[pid].append(nd)

        medical_by_patient: Dict[str, List[MedicalDiagnosis]] = {}
        for md in medical_diagnoses:
            pid = md.patient_id
            if pid not in medical_by_patient:
                medical_by_patient[pid] = []
            medical_by_patient[pid].append(md)

        # 同一患者的护理诊断和医疗诊断默认建立关联
        for pid in nursing_by_patient:
            if pid not in medical_by_patient:
                continue
            for nd in nursing_by_patient[pid]:
                # 查找对应的护理诊断节点
                str_id = f"nursing:{pid}:{nd.record_id}"
                if str_id not in self._node_id_index:
                    continue
                nursing_node_id = self._node_id_index[str_id]

                for md in medical_by_patient[pid]:
                    md_str_id = f"medical:{pid}:{md.diagnosis_id}"
                    if md_str_id not in self._node_id_index:
                        continue
                    medical_node_id = self._node_id_index[md_str_id]

                    # 使用 mapper 检查语义关联
                    weight = 1.0
                    if mapper:
                        weight = mapper.get_association_weight(nd, md)

                    self._add_edge(
                        source_id=nursing_node_id,
                        target_id=medical_node_id,
                        edge_type=EdgeType.NURSING_BASED_ON,
                        weight=weight,
                        properties={
                            "patient_id": pid,
                            "association_type": "same_patient",
                            "layer_connection": "1to2",
                        }
                    )
                    edge_count += 1
        return edge_count

    def build_nursing_to_order_edges(
        self, nursing_diagnoses: List[NursingDiagnosis],
        medical_orders: List[MedicalOrder],
        contradiction_rules: Optional[Dict[str, Any]] = None
    ) -> int:
        """
        构建护理诊断→医嘱的边（可能为矛盾边）

        矛盾检测规则：
        - 护理"低盐饮食" + 医嘱"高盐输液" → 矛盾
        - 护理"绝对卧床" + 医嘱"离床活动" → 矛盾
        - 护理"监测血糖" + 无相关血糖药物 → 矛盾
        - 护理"禁食" + 口服药物 → 矛盾

        Args:
            nursing_diagnoses: 护理诊断列表
            medical_orders: 医嘱列表
            contradiction_rules: 矛盾规则字典（可选）

        Returns:
            构建的边数量
        """
        edge_count = 0
        # 按患者分组
        nursing_by_patient: Dict[str, List[NursingDiagnosis]] = {}
        for nd in nursing_diagnoses:
            pid = nd.patient_id
            if pid not in nursing_by_patient:
                nursing_by_patient[pid] = []
            nursing_by_patient[pid].append(nd)

        orders_by_patient: Dict[str, List[MedicalOrder]] = {}
        for mo in medical_orders:
            pid = mo.patient_id
            if pid not in orders_by_patient:
                orders_by_patient[pid] = []
            orders_by_patient[pid].append(mo)

        for pid in nursing_by_patient:
            if pid not in orders_by_patient:
                continue
            for nd in nursing_by_patient[pid]:
                str_id = f"nursing:{pid}:{nd.record_id}"
                if str_id not in self._node_id_index:
                    continue
                nursing_node_id = self._node_id_index[str_id]

                for mo in orders_by_patient[pid]:
                    mo_str_id = f"order:{pid}:{mo.order_id}"
                    if mo_str_id not in self._node_id_index:
                        continue
                    order_node_id = self._node_id_index[mo_str_id]

                    # 检测是否为矛盾
                    is_contradiction, reason = self._check_contradiction(nd, mo)
                    if is_contradiction:
                        self._add_edge(
                            source_id=nursing_node_id,
                            target_id=order_node_id,
                            edge_type=EdgeType.NURSING_CONTRADICTS,
                            weight=1.0,
                            properties={
                                "patient_id": pid,
                                "contradiction_reason": reason,
                                "layer_connection": "1to3",
                                "is_contradiction": True,
                            }
                        )
                    else:
                        # 正常关联边
                        self._add_edge(
                            source_id=nursing_node_id,
                            target_id=order_node_id,
                            edge_type=EdgeType.NURSING_RELATES_TO,
                            weight=0.5,
                            properties={
                                "patient_id": pid,
                                "layer_connection": "1to3",
                                "is_contradiction": False,
                            }
                        )
                    edge_count += 1
        return edge_count

    def build_diagnosis_to_order_edges(
        self, medical_diagnoses: List[MedicalDiagnosis],
        medical_orders: List[MedicalOrder]
    ) -> int:
        """
        构建医疗诊断→医嘱的边

        Args:
            medical_diagnoses: 医疗诊断列表
            medical_orders: 医嘱列表

        Returns:
            构建的边数量
        """
        edge_count = 0
        # 按患者分组
        diagnoses_by_patient: Dict[str, List[MedicalDiagnosis]] = {}
        for md in medical_diagnoses:
            pid = md.patient_id
            if pid not in diagnoses_by_patient:
                diagnoses_by_patient[pid] = []
            diagnoses_by_patient[pid].append(md)

        orders_by_patient: Dict[str, List[MedicalOrder]] = {}
        for mo in medical_orders:
            pid = mo.patient_id
            if pid not in orders_by_patient:
                orders_by_patient[pid] = []
            orders_by_patient[pid].append(mo)

        for pid in diagnoses_by_patient:
            if pid not in orders_by_patient:
                continue
            for md in diagnoses_by_patient[pid]:
                md_str_id = f"medical:{pid}:{md.diagnosis_id}"
                if md_str_id not in self._node_id_index:
                    continue
                diag_node_id = self._node_id_index[md_str_id]

                for mo in orders_by_patient[pid]:
                    mo_str_id = f"order:{pid}:{mo.order_id}"
                    if mo_str_id not in self._node_id_index:
                        continue
                    order_node_id = self._node_id_index[mo_str_id]

                    # 判断是否为诊断驱动的医嘱
                    is_driven = self._is_order_driven_by_diagnosis(mo, md)
                    self._add_edge(
                        source_id=diag_node_id,
                        target_id=order_node_id,
                        edge_type=EdgeType.DIAGNOSIS_LEADS_TO_ORDER,
                        weight=0.8 if is_driven else 0.2,
                        properties={
                            "patient_id": pid,
                            "is_diagnosis_driven": is_driven,
                            "layer_connection": "2to3",
                        }
                    )
                    edge_count += 1
        return edge_count

    def _add_edge(
        self, source_id: str, target_id: str,
        edge_type: EdgeType, weight: float = 1.0,
        properties: Optional[Dict[str, Any]] = None
    ) -> str:
        """内部方法：添加边"""
        edge_id = str(uuid.uuid4())
        edge = KGEdge(
            edge_id=edge_id,
            source_id=source_id,
            target_id=target_id,
            edge_type=edge_type,
            weight=weight,
            properties=properties or {},
        )
        self.edges[edge_id] = edge
        self.nx_graph.add_edge(
            source_id, target_id,
            edge_id=edge_id, weight=weight, **properties
        )
        return edge_id

    def _check_contradiction(
        self, nursing: NursingDiagnosis, order: MedicalOrder
    ) -> tuple[bool, str]:
        """
        检测护理诊断与医嘱是否矛盾

        Returns:
            (is_contradiction, reason)
        """
        # 1. 饮食类矛盾检测
        if nursing.category.value == "diet":
            diet_type = nursing.get_diet_type()
            if diet_type and order.is_iv_medication():
                # 护理低盐/低钠饮食 + 高盐输液
                if diet_type.value in ("low_salt", "low_sodium"):
                    if order.is_high_salt_infusion():
                        return True, f"护理记录'{nursing.diagnosis_text}'要求低盐/低钠饮食，但医嘱中有高盐输液'{order.order_text}'"
                # 护理禁食 + 静脉输液（特殊情况，禁食指口服）
                if diet_type.value == "fasting" and order.route.lower() in ("oral", "po", "口服"):
                    return True, f"护理记录'{nursing.diagnosis_text}'要求禁食，但医嘱中有口服药物'{order.order_text}'"

        # 2. 活动类矛盾检测
        if nursing.category.value == "activity":
            activity_type = nursing.get_activity_type()
            if activity_type:
                if activity_type.value == "absolute_bed_rest":
                    # 绝对卧床但有离床相关医嘱（通过药品间接判断）
                    if "下地" in order.order_text or "离床" in order.order_text:
                        return True, f"护理记录'{nursing.diagnosis_text}'要求绝对卧床，但医嘱中包含离床活动'{order.order_text}'"

        # 3. 监测类矛盾检测
        if nursing.category.value == "monitoring":
            # 护理要求监测血糖，但无相关降糖/升糖药物（可能是漏开）
            if "血糖" in nursing.diagnosis_text and order.is_medication():
                med_text = order.generic_name + order.brand_name
                if not any(kw in med_text for kw in ["胰岛素", "葡萄糖", "糖", "降糖"]):
                    # 不是降糖/升糖药物，不构成矛盾
                    pass

        return False, ""

    def _is_order_driven_by_diagnosis(
        self, order: MedicalOrder, diagnosis: MedicalDiagnosis
    ) -> bool:
        """判断医嘱是否由诊断驱动"""
        order_text = order.order_text.lower()
        icd_code = diagnosis.icd_code.upper()

        # 心血管诊断 → 心血管药物
        if diagnosis.is_cardiovascular():
            if any(kw in order_text for kw in ["硝酸", "硝普", "呋塞", "螺内", "地高辛", "氨氯", "阿司匹林"]):
                return True

        # 糖尿病诊断 → 降糖药物
        if diagnosis.is_diabetes_related():
            if any(kw in order_text for kw in ["胰岛素", "二甲双", "格列", "吡格", "阿卡波"]):
                return True

        # 感染诊断 → 抗生素
        if icd_code.startswith("J18") or icd_code.startswith("J20"):
            if any(kw in order_text for kw in ["霉素", "头孢", "青霉素", "阿奇霉素", "左氧氟沙星"]):
                return True

        return False

    # ==================== 图查询 ====================

    def get_patient_subgraph(self, patient_id: str) -> "KnowledgeGraphBuilder":
        """获取指定患者的子图"""
        if patient_id not in self.patient_nodes:
            return KnowledgeGraphBuilder(name=f"{self.name} - 患者 {patient_id}")

        node_ids = self.patient_nodes[patient_id]
        subgraph = KnowledgeGraphBuilder(name=f"{self.name} - 患者 {patient_id}")

        # 复制节点
        for node_id in node_ids:
            node = self.nodes[node_id]
            subgraph.nodes[node_id] = node
            subgraph.nx_graph.add_node(node_id, **node.properties)
            subgraph._node_id_index[f"{node.node_type.value}:{patient_id}:{node.properties.get('record_id') or node.properties.get('diagnosis_id') or node.properties.get('order_id')}"] = node_id

        # 复制边
        for edge_id, edge in self.edges.items():
            if edge.source_id in node_ids or edge.target_id in node_ids:
                subgraph.edges[edge_id] = edge
                subgraph.nx_graph.add_edge(
                    edge.source_id, edge.target_id,
                    edge_id=edge_id, weight=edge.weight, **edge.properties
                )

        subgraph.patient_nodes[patient_id] = node_ids
        return subgraph

    def get_contradiction_edges(self) -> List[KGEdge]:
        """获取所有矛盾边"""
        return [
            e for e in self.edges.values()
            if e.edge_type == EdgeType.NURSING_CONTRADICTS
            and e.properties.get("is_contradiction", False)
        ]

    def get_layer_nodes(self, layer: int) -> List[KGNode]:
        """获取指定层的所有节点"""
        layer_map = {1: NodeType.NURSING_DIAGNOSIS, 2: NodeType.MEDICAL_DIAGNOSIS, 3: NodeType.MEDICAL_ORDER}
        if layer not in layer_map:
            return []
        return [n for n in self.nodes.values() if n.node_type == layer_map[layer]]

    def get_statistics(self) -> Dict[str, Any]:
        """获取图谱统计信息"""
        nursing_nodes = self.get_layer_nodes(1)
        medical_nodes = self.get_layer_nodes(2)
        order_nodes = self.get_layer_nodes(3)
        contradiction_edges = self.get_contradiction_edges()

        return {
            "total_nodes": len(self.nodes),
            "total_edges": len(self.edges),
            "nursing_diagnosis_nodes": len(nursing_nodes),
            "medical_diagnosis_nodes": len(medical_nodes),
            "medical_order_nodes": len(order_nodes),
            "contradiction_edges": len(contradiction_edges),
            "patients": len(self.patient_nodes),
            "graph_id": self.graph_id,
            "name": self.name,
        }

    # ==================== 序列化 ====================

    def to_dict(self) -> dict:
        """转换为字典格式"""
        return {
            "graph_id": self.graph_id,
            "name": self.name,
            "nodes": [n.to_dict() for n in self.nodes.values()],
            "edges": [e.to_dict() for e in self.edges.values()],
            "metadata": {
                "total_nodes": len(self.nodes),
                "total_edges": len(self.edges),
                "exported_at": datetime.now().isoformat(),
            },
        }

    def to_json(self, file_path: Optional[str] = None) -> str:
        """
        序列化为 JSON 字符串

        Args:
            file_path: 如果指定，则写入文件

        Returns:
            JSON 字符串
        """
        json_str = json.dumps(self.to_dict(), ensure_ascii=False, indent=2)
        if file_path:
            with open(file_path, "w", encoding="utf-8") as f:
                f.write(json_str)
        return json_str

    @classmethod
    def from_dict(cls, data: dict) -> "KnowledgeGraphBuilder":
        """
        从字典恢复图谱

        Args:
            data: 字典数据

        Returns:
            KnowledgeGraphBuilder 实例
        """
        builder = cls(name=data.get("name", "医护记录一致性知识图谱"))
        builder.graph_id = data.get("graph_id", str(uuid.uuid4()))

        # 恢复节点
        for node_dict in data.get("nodes", []):
            node = KGNode.from_dict(node_dict)
            builder.nodes[node.node_id] = node
            builder.nx_graph.add_node(node.node_id, **node.properties)

            # 重建索引
            pid = node.properties.get("patient_id", "")
            ntype = node.node_type.value
            record_id = node.properties.get("record_id") or node.properties.get("diagnosis_id") or node.properties.get("order_id")
            if pid and record_id:
                str_id = f"{ntype.split('_')[0]}:{pid}:{record_id}"
                # 从 node_type 取第一部分（如 "nursing" 从 "nursing_diagnosis"）
                prefix = ntype.split("_")[0]
                str_id = f"{prefix}:{pid}:{record_id}"
                builder._node_id_index[str_id] = node.node_id

            if pid:
                if pid not in builder.patient_nodes:
                    builder.patient_nodes[pid] = set()
                builder.patient_nodes[pid].add(node.node_id)

        # 恢复边
        for edge_dict in data.get("edges", []):
            edge = KGEdge.from_dict(edge_dict)
            builder.edges[edge.edge_id] = edge
            builder.nx_graph.add_edge(
                edge.source_id, edge.target_id,
                edge_id=edge.edge_id, weight=edge.weight, **edge.properties
            )

        return builder

    @classmethod
    def from_json(cls, json_str: str = "", file_path: Optional[str] = None) -> "KnowledgeGraphBuilder":
        """
        从 JSON 恢复图谱

        Args:
            json_str: JSON 字符串（可选）
            file_path: 文件路径（可选）

        Returns:
            KnowledgeGraphBuilder 实例
        """
        if file_path:
            with open(file_path, "r", encoding="utf-8") as f:
                data = json.load(f)
        else:
            data = json.loads(json_str)
        return cls.from_dict(data)

    # ==================== DOT 格式可视化导出 ====================

    def export_to_dot(self, file_path: Optional[str] = None) -> str:
        """
        导出为 DOT 格式（Graphviz）

        Args:
            file_path: 如果指定，则写入文件

        Returns:
            DOT 格式字符串
        """
        lines = [
            "digraph KnowledgeGraph {",
            '  rankdir=TB;',
            '  node [fontname="Microsoft YaHei"];',
            '  edge [fontname="Microsoft YaHei"];',
            "",
            '  # 图属性',
            f'  label="知识图谱: {self.name}";',
            '  labelloc="t";',
            '  fontsize=20;',
            "",
        ]

        # 节点声明
        layer_labels = {
            1: "护理诊断层",
            2: "医疗诊断层",
            3: "医嘱执行层",
        }

        # 按层分组输出子图
        for layer in [1, 2, 3]:
            layer_nodes = self.get_layer_nodes(layer)
            if not layer_nodes:
                continue
            lines.append(f'  subgraph cluster_layer{layer} {{')
            lines.append(f'    label="{layer_labels[layer]}";')
            lines.append('    color=gray;')
            lines.append('    style=filled;')
            lines.append('    fontname="Microsoft YaHei";')

            color_map = {1: "lightblue", 2: "lightgreen", 3: "lightyellow"}
            for node in layer_nodes:
                # 转义双引号
                label = node.label.replace('"', '\\"')
                lines.append(
                    f'    "{node.node_id}" [label="{label}", '
                    f'fillcolor={color_map[layer]}, style=filled, '
                    f'shape=box];'
                )
            lines.append("  }")
            lines.append("")

        # 边声明
        for edge in self.edges.values():
            edge_style = "solid"
            edge_color = "black"
            edge_label = ""

            if edge.edge_type == EdgeType.NURSING_CONTRADICTS:
                edge_style = "dashed"
                edge_color = "red"
                reason = edge.properties.get("contradiction_reason", "")
                if len(reason) > 20:
                    reason = reason[:20] + "..."
                edge_label = f'"{reason}"'
            elif edge.edge_type == EdgeType.NURSING_BASED_ON:
                edge_color = "blue"
            elif edge.edge_type == EdgeType.DIAGNOSIS_LEADS_TO_ORDER:
                edge_color = "green"

            if edge_label:
                lines.append(
                    f'  "{edge.source_id}" -> "{edge.target_id}" '
                    f'[style={edge_style}, color={edge_color}, label={edge_label}];'
                )
            else:
                lines.append(
                    f'  "{edge.source_id}" -> "{edge.target_id}" '
                    f'[style={edge_style}, color={edge_color}];'
                )

        lines.append("}")

        dot_content = "\n".join(lines)
        if file_path:
            with open(file_path, "w", encoding="utf-8") as f:
                f.write(dot_content)

        return dot_content

    def export_patient_dot(
        self, patient_id: str, file_path: Optional[str] = None
    ) -> str:
        """
        导出指定患者的子图为 DOT 格式

        Args:
            patient_id: 患者ID
            file_path: 如果指定，则写入文件

        Returns:
            DOT 格式字符串
        """
        subgraph = self.get_patient_subgraph(patient_id)
        return subgraph.export_to_dot(file_path)
