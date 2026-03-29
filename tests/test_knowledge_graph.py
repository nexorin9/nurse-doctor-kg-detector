"""
测试知识图谱构建器
"""

import pytest
from datetime import datetime
import json

from src.models.knowledge_graph import NodeType, EdgeType, KGNode, KGEdge
from src.models.nursing import NursingDiagnosis, NursingCategory
from src.models.medical import MedicalDiagnosis, DiagnosisType
from src.models.order import MedicalOrder, OrderType
from src.graph.knowledge_graph_builder import KnowledgeGraphBuilder


class TestKGNode:
    """测试 KGNode 模型"""

    def test_to_dict(self):
        """测试转换为字典"""
        node = KGNode(
            node_id="N001",
            node_type=NodeType.NURSING_DIAGNOSIS,
            label="护理诊断",
            properties={"patient_id": "P001"},
        )
        data = node.to_dict()
        assert data["node_id"] == "N001"
        assert data["node_type"] == "nursing_diagnosis"
        assert data["label"] == "护理诊断"

    def test_from_dict(self):
        """测试从字典创建"""
        data = {
            "node_id": "N001",
            "node_type": "nursing_diagnosis",
            "label": "护理诊断",
            "properties": {"patient_id": "P001"},
            "created_at": "2024-01-15T10:30:00",
        }
        node = KGNode.from_dict(data)
        assert node.node_id == "N001"
        assert node.node_type == NodeType.NURSING_DIAGNOSIS


class TestKGEdge:
    """测试 KGEdge 模型"""

    def test_to_dict(self):
        """测试转换为字典"""
        edge = KGEdge(
            edge_id="E001",
            source_id="N001",
            target_id="N002",
            edge_type=EdgeType.NURSING_CONTRADICTS,
            weight=1.0,
            properties={"is_contradiction": True},
        )
        data = edge.to_dict()
        assert data["edge_id"] == "E001"
        assert data["source_id"] == "N001"
        assert data["target_id"] == "N002"
        assert data["edge_type"] == "nursing_contradicts"

    def test_from_dict(self):
        """测试从字典创建"""
        data = {
            "edge_id": "E001",
            "source_id": "N001",
            "target_id": "N002",
            "edge_type": "nursing_contradicts",
            "weight": 1.0,
            "properties": {"is_contradiction": True},
            "created_at": "2024-01-15T10:30:00",
        }
        edge = KGEdge.from_dict(data)
        assert edge.edge_id == "E001"
        assert edge.edge_type == EdgeType.NURSING_CONTRADICTS


class TestKnowledgeGraphBuilder:
    """测试 KnowledgeGraphBuilder 类"""

    def setup_method(self):
        """每个测试方法前初始化"""
        self.builder = KnowledgeGraphBuilder(name="测试知识图谱")

    def test_add_nursing_diagnosis_node(self):
        """测试添加护理诊断节点"""
        nursing = NursingDiagnosis(
            patient_id="P001",
            record_id="R001",
            diagnosis_code="NANDA001",
            diagnosis_text="低盐饮食",
            category=NursingCategory.DIET,
        )
        node_id = self.builder.add_nursing_diagnosis_node(nursing)
        assert node_id is not None
        assert node_id in self.builder.nodes
        assert len(self.builder.nodes) == 1

    def test_add_nursing_diagnosis_node_dedup(self):
        """测试添加护理诊断节点去重"""
        nursing = NursingDiagnosis(
            patient_id="P001",
            record_id="R001",
            diagnosis_code="NANDA001",
            diagnosis_text="低盐饮食",
            category=NursingCategory.DIET,
        )
        node_id1 = self.builder.add_nursing_diagnosis_node(nursing)
        node_id2 = self.builder.add_nursing_diagnosis_node(nursing)
        assert node_id1 == node_id2
        assert len(self.builder.nodes) == 1

    def test_add_medical_diagnosis_node(self):
        """测试添加医疗诊断节点"""
        diagnosis = MedicalDiagnosis(
            patient_id="P001",
            diagnosis_id="D001",
            icd_code="E119",
            diagnosis_text="2型糖尿病",
        )
        node_id = self.builder.add_medical_diagnosis_node(diagnosis)
        assert node_id is not None
        assert len(self.builder.nodes) == 1

    def test_add_medical_order_node(self):
        """测试添加医嘱节点"""
        order = MedicalOrder(
            patient_id="P001",
            order_id="O001",
            order_type=OrderType.MEDICATION,
            order_text="0.9% 氯化钠注射液 500ml",
        )
        node_id = self.builder.add_medical_order_node(order)
        assert node_id is not None
        assert len(self.builder.nodes) == 1

    def test_get_layer_nodes(self):
        """测试获取指定层节点"""
        nursing = NursingDiagnosis(
            patient_id="P001",
            record_id="R001",
            diagnosis_code="NANDA001",
            diagnosis_text="低盐饮食",
            category=NursingCategory.DIET,
        )
        self.builder.add_nursing_diagnosis_node(nursing)

        medical = MedicalDiagnosis(
            patient_id="P001",
            diagnosis_id="D001",
            icd_code="E119",
            diagnosis_text="2型糖尿病",
        )
        self.builder.add_medical_diagnosis_node(medical)

        nursing_nodes = self.builder.get_layer_nodes(1)
        assert len(nursing_nodes) == 1
        assert nursing_nodes[0].node_type == NodeType.NURSING_DIAGNOSIS

        medical_nodes = self.builder.get_layer_nodes(2)
        assert len(medical_nodes) == 1
        assert medical_nodes[0].node_type == NodeType.MEDICAL_DIAGNOSIS

    def test_get_contradiction_edges(self):
        """测试获取矛盾边"""
        # 添加节点和边
        nursing = NursingDiagnosis(
            patient_id="P001",
            record_id="R001",
            diagnosis_code="NANDA001",
            diagnosis_text="低盐饮食",
            category=NursingCategory.DIET,
        )
        nursing_node_id = self.builder.add_nursing_diagnosis_node(nursing)

        order = MedicalOrder(
            patient_id="P001",
            order_id="O001",
            order_type=OrderType.MEDICATION,
            order_text="0.9% 氯化钠注射液 500ml",
            route="静脉注射",
        )
        order_node_id = self.builder.add_medical_order_node(order)

        # 手动添加矛盾边
        self.builder._add_edge(
            source_id=nursing_node_id,
            target_id=order_node_id,
            edge_type=EdgeType.NURSING_CONTRADICTS,
            weight=1.0,
            properties={"is_contradiction": True},
        )

        contradiction_edges = self.builder.get_contradiction_edges()
        assert len(contradiction_edges) == 1

    def test_get_statistics(self):
        """测试获取图谱统计信息"""
        nursing = NursingDiagnosis(
            patient_id="P001",
            record_id="R001",
            diagnosis_code="NANDA001",
            diagnosis_text="低盐饮食",
            category=NursingCategory.DIET,
        )
        self.builder.add_nursing_diagnosis_node(nursing)

        stats = self.builder.get_statistics()
        assert stats["total_nodes"] == 1
        assert stats["nursing_diagnosis_nodes"] == 1
        assert stats["patients"] == 1

    def test_get_patient_subgraph(self):
        """测试获取患者子图"""
        nursing = NursingDiagnosis(
            patient_id="P001",
            record_id="R001",
            diagnosis_code="NANDA001",
            diagnosis_text="低盐饮食",
            category=NursingCategory.DIET,
        )
        self.builder.add_nursing_diagnosis_node(nursing)

        subgraph = self.builder.get_patient_subgraph("P001")
        assert subgraph is not None
        assert len(subgraph.nodes) == 1

        # 不存在的患者
        empty_subgraph = self.builder.get_patient_subgraph("P999")
        assert len(empty_subgraph.nodes) == 0


class TestKnowledgeGraphSerialization:
    """测试知识图谱序列化"""

    def setup_method(self):
        """每个测试方法前初始化"""
        self.builder = KnowledgeGraphBuilder(name="测试知识图谱")

    def test_to_dict(self):
        """测试转换为字典"""
        nursing = NursingDiagnosis(
            patient_id="P001",
            record_id="R001",
            diagnosis_code="NANDA001",
            diagnosis_text="低盐饮食",
            category=NursingCategory.DIET,
        )
        self.builder.add_nursing_diagnosis_node(nursing)

        data = self.builder.to_dict()
        assert "graph_id" in data
        assert "nodes" in data
        assert "edges" in data
        assert len(data["nodes"]) == 1

    def test_to_json(self):
        """测试序列化为 JSON"""
        nursing = NursingDiagnosis(
            patient_id="P001",
            record_id="R001",
            diagnosis_code="NANDA001",
            diagnosis_text="低盐饮食",
            category=NursingCategory.DIET,
        )
        self.builder.add_nursing_diagnosis_node(nursing)

        json_str = self.builder.to_json()
        data = json.loads(json_str)
        assert len(data["nodes"]) == 1

    def test_from_dict(self):
        """测试从字典恢复"""
        nursing = NursingDiagnosis(
            patient_id="P001",
            record_id="R001",
            diagnosis_code="NANDA001",
            diagnosis_text="低盐饮食",
            category=NursingCategory.DIET,
        )
        self.builder.add_nursing_diagnosis_node(nursing)

        data = self.builder.to_dict()
        restored = KnowledgeGraphBuilder.from_dict(data)

        assert len(restored.nodes) == len(self.builder.nodes)
        assert restored.name == self.builder.name

    def test_from_json(self):
        """测试从 JSON 恢复"""
        nursing = NursingDiagnosis(
            patient_id="P001",
            record_id="R001",
            diagnosis_code="NANDA001",
            diagnosis_text="低盐饮食",
            category=NursingCategory.DIET,
        )
        self.builder.add_nursing_diagnosis_node(nursing)

        json_str = self.builder.to_json()
        restored = KnowledgeGraphBuilder.from_json(json_str=json_str)

        assert len(restored.nodes) == len(self.builder.nodes)


class TestKnowledgeGraphDotExport:
    """测试 DOT 格式导出"""

    def setup_method(self):
        """每个测试方法前初始化"""
        self.builder = KnowledgeGraphBuilder(name="测试知识图谱")

    def test_export_to_dot(self):
        """测试导出为 DOT 格式"""
        nursing = NursingDiagnosis(
            patient_id="P001",
            record_id="R001",
            diagnosis_code="NANDA001",
            diagnosis_text="低盐饮食",
            category=NursingCategory.DIET,
        )
        self.builder.add_nursing_diagnosis_node(nursing)

        dot_content = self.builder.export_to_dot()
        assert "digraph" in dot_content
        assert "KnowledgeGraph" in dot_content
        assert "护理诊断层" in dot_content

    def test_export_to_dot_empty_graph(self):
        """测试空图导出"""
        dot_content = self.builder.export_to_dot()
        assert "digraph" in dot_content
        assert "KnowledgeGraph" in dot_content


class TestKnowledgeGraphBuilding:
    """测试知识图谱构建方法"""

    def setup_method(self):
        """每个测试方法前初始化"""
        self.builder = KnowledgeGraphBuilder(name="测试知识图谱")

    def test_build_nursing_to_diagnosis_edges(self):
        """测试构建护理诊断到医疗诊断的边"""
        nursing = NursingDiagnosis(
            patient_id="P001",
            record_id="R001",
            diagnosis_code="NANDA001",
            diagnosis_text="低盐饮食",
            category=NursingCategory.DIET,
        )

        medical = MedicalDiagnosis(
            patient_id="P001",
            diagnosis_id="D001",
            icd_code="I10",
            diagnosis_text="高血压",
        )

        self.builder.add_nursing_diagnosis_node(nursing)
        self.builder.add_medical_diagnosis_node(medical)

        edge_count = self.builder.build_nursing_to_diagnosis_edges([nursing], [medical])
        assert edge_count > 0

    def test_build_nursing_to_order_edges_contradiction(self):
        """测试构建护理诊断到医嘱的边（矛盾检测）"""
        nursing = NursingDiagnosis(
            patient_id="P001",
            record_id="R001",
            diagnosis_code="NANDA001",
            diagnosis_text="低盐饮食",
            category=NursingCategory.DIET,
        )

        order = MedicalOrder(
            patient_id="P001",
            order_id="O001",
            order_type=OrderType.MEDICATION,
            order_text="0.9% 氯化钠注射液 500ml",
            route="静脉注射",
        )

        self.builder.add_nursing_diagnosis_node(nursing)
        self.builder.add_medical_order_node(order)

        edge_count = self.builder.build_nursing_to_order_edges([nursing], [order])
        assert edge_count > 0

    def test_build_diagnosis_to_order_edges(self):
        """测试构建医疗诊断到医嘱的边"""
        medical = MedicalDiagnosis(
            patient_id="P001",
            diagnosis_id="D001",
            icd_code="E119",
            diagnosis_text="2型糖尿病",
        )

        order = MedicalOrder(
            patient_id="P001",
            order_id="O001",
            order_type=OrderType.MEDICATION,
            order_text="胰岛素注射液",
        )

        self.builder.add_medical_diagnosis_node(medical)
        self.builder.add_medical_order_node(order)

        edge_count = self.builder.build_diagnosis_to_order_edges([medical], [order])
        assert edge_count > 0
