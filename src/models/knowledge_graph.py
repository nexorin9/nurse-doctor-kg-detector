"""
知识图谱节点和边定义
定义护理诊断→医疗诊断→医嘱用药三层知识图谱的结构
"""

from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional, List, Dict, Any
from enum import Enum
import uuid


class NodeType(Enum):
    """图谱节点类型"""
    NURSING_DIAGNOSIS = "nursing_diagnosis"     # 护理诊断节点
    MEDICAL_DIAGNOSIS = "medical_diagnosis"     # 医疗诊断节点
    MEDICAL_ORDER = "medical_order"             # 医嘱节点
    SYMPTOM = "symptom"                         # 症状节点
    LAB_RESULT = "lab_result"                  # 检验结果节点
    MEDICATION = "medication"                  # 药品节点


class EdgeType(Enum):
    """图谱边类型（关系类型）"""
    NURSING_RELATES_TO = "nursing_relates_to"        # 护理诊断关联医疗诊断
    NURSING_CONTRADICTS = "nursing_contradicts"       # 护理诊断矛盾医嘱
    DIAGNOSIS_LEADS_TO_ORDER = "diagnosis_leads_to_order"  # 诊断导致医嘱
    ORDER_CONTRAINDICATES = "order_contraindicates"   # 医嘱禁忌
    MEDICATION_TREATS = "medication_treats"          # 药品治疗诊断
    MEDICATION_INTERACTS = "medication_interacts"    # 药品相互作用
    NURSING_BASED_ON = "nursing_based_on"            # 护理诊断基于医疗诊断
    SYMPTOM_INDICATES = "symptom_indicates"          # 症状指示诊断


@dataclass
class KGNode:
    """
    知识图谱节点

    Attributes:
        node_id: 节点唯一ID
        node_type: 节点类型
        label: 节点标签（显示名称）
        data: 节点数据（可以是 NursingDiagnosis, MedicalDiagnosis, MedicalOrder 等）
        properties: 额外属性
        created_at: 创建时间
    """
    node_id: str = field(default_factory=lambda: str(uuid.uuid4()))
    node_type: NodeType = NodeType.NURSING_DIAGNOSIS
    label: str = ""
    data: Any = None
    properties: Dict[str, Any] = field(default_factory=dict)
    created_at: datetime = field(default_factory=datetime.now)

    def to_dict(self) -> dict:
        """转换为字典格式"""
        result = {
            "node_id": self.node_id,
            "node_type": self.node_type.value,
            "label": self.label,
            "properties": self.properties,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }
        # 如果有数据对象且有 to_dict 方法，添加数据
        if self.data is not None:
            if hasattr(self.data, "to_dict"):
                result["data"] = self.data.to_dict()
            elif isinstance(self.data, dict):
                result["data"] = self.data
            else:
                result["data"] = str(self.data)
        return result

    @classmethod
    def from_dict(cls, data: dict) -> "KGNode":
        """从字典创建对象"""
        data = data.copy()
        if "node_type" in data and isinstance(data["node_type"], str):
            data["node_type"] = NodeType(data["node_type"])
        if "created_at" in data and isinstance(data["created_at"], str):
            data["created_at"] = datetime.fromisoformat(data["created_at"])
        return cls(**data)


@dataclass
class KGEdge:
    """
    知识图谱边（关系）

    Attributes:
        edge_id: 边唯一ID
        source_id: 源节点ID
        target_id: 目标节点ID
        edge_type: 边类型
        weight: 权重（0-1），表示关联强度
        properties: 额外属性（如矛盾原因、置信度等）
        created_at: 创建时间
    """
    edge_id: str = field(default_factory=lambda: str(uuid.uuid4()))
    source_id: str = ""
    target_id: str = ""
    edge_type: EdgeType = EdgeType.NURSING_RELATES_TO
    weight: float = 1.0
    properties: Dict[str, Any] = field(default_factory=dict)
    created_at: datetime = field(default_factory=datetime.now)

    def to_dict(self) -> dict:
        """转换为字典格式"""
        return {
            "edge_id": self.edge_id,
            "source_id": self.source_id,
            "target_id": self.target_id,
            "edge_type": self.edge_type.value,
            "weight": self.weight,
            "properties": self.properties,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "KGEdge":
        """从字典创建对象"""
        data = data.copy()
        if "edge_type" in data and isinstance(data["edge_type"], str):
            data["edge_type"] = EdgeType(data["edge_type"])
        if "created_at" in data and isinstance(data["created_at"], str):
            data["created_at"] = datetime.fromisoformat(data["created_at"])
        return cls(**data)


@dataclass
class KnowledgeGraphData:
    """
    知识图谱数据容器
    包含所有节点和边，支持序列化和反序列化
    """
    graph_id: str = field(default_factory=lambda: str(uuid.uuid4()))
    name: str = "医护记录一致性知识图谱"
    nodes: List[KGNode] = field(default_factory=list)
    edges: List[KGEdge] = field(default_factory=list)
    metadata: Dict[str, Any] = field(default_factory=dict)
    created_at: datetime = field(default_factory=datetime.now)
    updated_at: datetime = field(default_factory=datetime.now)

    def to_dict(self) -> dict:
        """转换为字典格式"""
        return {
            "graph_id": self.graph_id,
            "name": self.name,
            "nodes": [n.to_dict() for n in self.nodes],
            "edges": [e.to_dict() for e in self.edges],
            "metadata": self.metadata,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "KnowledgeGraphData":
        """从字典创建对象"""
        data = data.copy()
        if "nodes" in data:
            data["nodes"] = [KGNode.from_dict(n) for n in data["nodes"]]
        if "edges" in data:
            data["edges"] = [KGEdge.from_dict(e) for e in data["edges"]]
        if "created_at" in data and isinstance(data["created_at"], str):
            data["created_at"] = datetime.fromisoformat(data["created_at"])
        if "updated_at" in data and isinstance(data["updated_at"], str):
            data["updated_at"] = datetime.fromisoformat(data["updated_at"])
        return cls(**data)

    def add_node(self, node: KGNode) -> None:
        """添加节点"""
        self.nodes.append(node)
        self.updated_at = datetime.now()

    def add_edge(self, edge: KGEdge) -> None:
        """添加边"""
        self.edges.append(edge)
        self.updated_at = datetime.now()

    def get_node(self, node_id: str) -> Optional[KGNode]:
        """根据 ID 获取节点"""
        for node in self.nodes:
            if node.node_id == node_id:
                return node
        return None

    def get_nodes_by_type(self, node_type: NodeType) -> List[KGNode]:
        """根据类型获取节点"""
        return [n for n in self.nodes if n.node_type == node_type]

    def get_edges_by_type(self, edge_type: EdgeType) -> List[KGEdge]:
        """根据类型获取边"""
        return [e for e in self.edges if e.edge_type == edge_type]

    def get_patient_subgraph(self, patient_id: str) -> "KnowledgeGraphData":
        """获取指定患者的子图"""
        # 找出该患者相关的节点
        patient_nodes = []
        patient_node_ids = set()
        for node in self.nodes:
            if node.properties.get("patient_id") == patient_id:
                patient_nodes.append(node)
                patient_node_ids.add(node.node_id)

        # 找出这些节点之间的边
        patient_edges = []
        for edge in self.edges:
            if edge.source_id in patient_node_ids or edge.target_id in patient_node_ids:
                patient_edges.append(edge)

        subgraph = KnowledgeGraphData(
            name=f"{self.name} - 患者 {patient_id}",
            nodes=patient_nodes,
            edges=patient_edges,
        )
        return subgraph