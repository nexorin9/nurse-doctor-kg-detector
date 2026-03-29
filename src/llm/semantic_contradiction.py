"""
LLM 辅助语义矛盾检测模块
用于对规则引擎无法判定的模糊情况进行语义层面的矛盾分析
"""

import json
import hashlib
import os
from dataclasses import dataclass
from datetime import datetime
from typing import Optional, List, Dict
from pathlib import Path

from src.models.contradiction import (
    ContradictionEvent,
    ContradictionType,
    RiskLevel,
    DetectionMethod,
)
from src.models.nursing import NursingDiagnosis
from src.models.order import MedicalOrder


# =============================================================================
# Prompt 模板
# =============================================================================

SEMANTIC_CONTRADICTION_PROMPT = """【角色】你是一位资深临床护理专家，擅长识别医护记录中的潜在矛盾。

【任务】判断护理诊断描述与医嘱内容之间是否存在语义层面的矛盾。

【判断标准】
1. 矛盾（YES）：护理诊断要求的照护目标与医嘱内容存在明显冲突，可能影响患者安全
2. 一致（NO）：护理诊断与医嘱内容相互配合或无直接关联
3. 不确定（UNCERTAIN）：信息不足或语义模糊，需要人工核实

【输入信息】
- 患者ID：{patient_id}
- 护理诊断文本：{nursing_text}
- 护理诊断分类：{nursing_category}
- 医嘱文本：{order_text}
- 医嘱类型：{order_type}

【输出格式】请严格按以下 JSON 格式输出，不要包含任何其他文字：
{{
    "verdict": "YES" | "NO" | "UNCERTAIN",
    "confidence": 0.0-1.0,
    "reasoning": "判断理由（50字以内）",
    "suggestion": "处理建议（50字以内）",
    "risk_level": "critical" | "high" | "medium" | "low" | "info"
}}
"""


BATCH_CONTRADICTION_PROMPT = """【角色】你是一位资深临床护理专家，擅长识别医护记录中的潜在矛盾。

【任务】批量判断多对护理诊断与医嘱之间是否存在语义层面的矛盾。

【判断标准】
1. 矛盾（YES）：护理诊断要求的照护目标与医嘱内容存在明显冲突，可能影响患者安全
2. 一致（NO）：护理诊断与医嘱内容相互配合或无直接关联
3. 不确定（UNCERTAIN）：信息不足或语义模糊，需要人工核实

【输入信息】
{records}

【输出格式】请严格按以下 JSON 数组格式输出，不要包含任何其他文字：
[
    {{
        "patient_id": "患者ID",
        "nursing_text": "护理诊断文本",
        "order_text": "医嘱文本",
        "verdict": "YES" | "NO" | "UNCERTAIN",
        "confidence": 0.0-1.0,
        "reasoning": "判断理由（50字以内）",
        "suggestion": "处理建议（50字以内）",
        "risk_level": "critical" | "high" | "medium" | "low" | "info"
    }}
]
"""


# =============================================================================
# 缓存管理
# =============================================================================

class LLMCache:
    """LLM 判断结果缓存"""

    def __init__(self, cache_dir: str = "data/llm_cache"):
        self.cache_dir = Path(cache_dir)
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self._index_file = self.cache_dir / "index.json"
        self._index = self._load_index()

    def _load_index(self) -> dict:
        """加载缓存索引"""
        if self._index_file.exists():
            try:
                with open(self._index_file, "r", encoding="utf-8") as f:
                    return json.load(f)
            except (json.JSONDecodeError, IOError):
                return {}
        return {}

    def _save_index(self):
        """保存缓存索引"""
        with open(self._index_file, "w", encoding="utf-8") as f:
            json.dump(self._index, f, ensure_ascii=False, indent=2)

    def _make_key(self, nursing_text: str, order_text: str, patient_id: str) -> str:
        """生成缓存键"""
        content = f"{patient_id}|{nursing_text}|{order_text}"
        return hashlib.sha256(content.encode("utf-8")).hexdigest()[:32]

    def get(self, nursing_text: str, order_text: str, patient_id: str) -> Optional[dict]:
        """获取缓存的判断结果"""
        key = self._make_key(nursing_text, order_text, patient_id)
        if key in self._index:
            cache_file = self.cache_dir / f"{key}.json"
            if cache_file.exists():
                try:
                    with open(cache_file, "r", encoding="utf-8") as f:
                        return json.load(f)
                except (json.JSONDecodeError, IOError):
                    pass
        return None

    def set(self, nursing_text: str, order_text: str, patient_id: str, result: dict):
        """缓存判断结果"""
        key = self._make_key(nursing_text, order_text, patient_id)
        cache_file = self.cache_dir / f"{key}.json"
        with open(cache_file, "w", encoding="utf-8") as f:
            json.dump(result, f, ensure_ascii=False, indent=2)
        self._index[key] = {
            "nursing_text": nursing_text,
            "order_text": order_text,
            "patient_id": patient_id,
            "cached_at": datetime.now().isoformat(),
        }
        self._save_index()

    def clear(self):
        """清空缓存"""
        for f in self.cache_dir.glob("*.json"):
            if f.name != "index.json":
                f.unlink()
        self._index = {}
        self._save_index()


# =============================================================================
# LLM API 封装
# =============================================================================

class LLMProvider:
    """LLM API 提供者基类"""

    def __init__(self, api_key: str, model: str = "claude-sonnet-4-20250514"):
        self.api_key = api_key
        self.model = model

    def chat(self, messages: List[dict], temperature: float = 0.3) -> str:
        """发送对话请求"""
        raise NotImplementedError


class AnthropicProvider(LLMProvider):
    """Anthropic Claude API 提供者"""

    def chat(self, messages: List[dict], temperature: float = 0.3) -> str:
        """发送对话请求到 Claude"""
        import anthropic

        client = anthropic.Anthropic(api_key=self.api_key)

        # 转换消息格式
        converted_messages = []
        for msg in messages:
            role = msg.get("role", "user")
            content = msg.get("content", "")
            if role == "assistant":
                role = "assistant"
            else:
                role = "user"
            converted_messages.append({"role": role, "content": content})

        response = client.messages.create(
            model=self.model,
            max_tokens=1024,
            temperature=temperature,
            messages=converted_messages,
        )
        return response.content[0].text


class OpenAIProvider(LLMProvider):
    """OpenAI API 提供者"""

    def chat(self, messages: List[dict], temperature: float = 0.3) -> str:
        """发送对话请求到 OpenAI"""
        from openai import OpenAI

        client = OpenAI(api_key=self.api_key)

        response = client.chat.completions.create(
            model=self.model,
            temperature=temperature,
            messages=messages,
        )
        return response.choices[0].message.content


def create_llm_provider(provider: str = "anthropic", api_key: Optional[str] = None, model: Optional[str] = None) -> LLMProvider:
    """创建 LLM 提供者实例"""
    if api_key is None:
        from dotenv import load_dotenv
        load_dotenv()
        if provider == "anthropic":
            api_key = os.getenv("ANTHROPIC_API_KEY", "")
        else:
            api_key = os.getenv("OPENAI_API_KEY", "")

    if model is None:
        if provider == "anthropic":
            model = os.getenv("ANTHROPIC_MODEL", "claude-sonnet-4-20250514")
        else:
            model = os.getenv("OPENAI_MODEL", "gpt-4o-mini")

    if provider == "anthropic":
        return AnthropicProvider(api_key=api_key, model=model)
    else:
        return OpenAIProvider(api_key=api_key, model=model)


# =============================================================================
# 语义矛盾检测器
# =============================================================================

@dataclass
class SemanticCheckItem:
    """语义检查项"""
    patient_id: str
    nursing_diagnosis: NursingDiagnosis
    medical_order: MedicalOrder


@dataclass
class SemanticCheckResult:
    """语义检查结果"""
    patient_id: str
    nursing_text: str
    nursing_category: str
    order_text: str
    order_type: str
    verdict: str  # YES / NO / UNCERTAIN
    confidence: float
    reasoning: str
    suggestion: str
    risk_level: str
    cached: bool = False

    def to_contradiction_event(self) -> Optional[ContradictionEvent]:
        """转换为矛盾事件（如果判定为矛盾）"""
        if self.verdict != "YES":
            return None

        # 映射风险等级
        risk_map = {
            "critical": RiskLevel.CRITICAL,
            "high": RiskLevel.HIGH,
            "medium": RiskLevel.MEDIUM,
            "low": RiskLevel.LOW,
            "info": RiskLevel.INFO,
        }
        risk = risk_map.get(self.risk_level, RiskLevel.MEDIUM)

        # 推断矛盾类型
        contradiction_type = self._infer_contradiction_type()

        # 生成矛盾ID
        content = f"{self.patient_id}|{self.nursing_text}|{self.order_text}"
        contradiction_id = hashlib.md5(content.encode("utf-8")).hexdigest()[:12]

        return ContradictionEvent(
            patient_id=self.patient_id,
            contradiction_id=contradiction_id,
            contradiction_type=contradiction_type,
            risk_level=risk,
            detection_method=DetectionMethod.LLM_SEMANTIC,
            nursing_diagnosis_text=self.nursing_text,
            medical_order_text=self.order_text,
            description=f"护理诊断「{self.nursing_text}」与医嘱「{self.order_text}」存在语义矛盾",
            reason=self.reasoning,
            suggestion=self.suggestion,
            confidence=self.confidence,
            llm_reasoning=self.reasoning,
        )

    def _infer_contradiction_type(self) -> ContradictionType:
        """推断矛盾类型"""
        nursing_lower = self.nursing_text.lower()
        order_lower = self.order_text.lower()

        # 饮食相关
        if any(kw in nursing_lower for kw in ["饮食", "盐", "脂", "蛋白", "糖", "禁食", "流食"]):
            if any(kw in order_lower for kw in ["输液", "注射", "口服", "进食"]):
                return ContradictionType.DIET_MEDICATION

        # 活动相关
        if any(kw in nursing_lower for kw in ["卧床", "活动", "制动", "下床"]):
            if any(kw in order_lower for kw in ["下床", "活动", "步行", "康复"]):
                return ContradictionType.ACTIVITY_MEDICATION

        # 监测相关
        if any(kw in nursing_lower for kw in ["监测", "监护", "记录", "观察"]):
            if any(kw in order_lower for kw in ["未", "无", "停止", "取消"]):
                return ContradictionType.MONITORING_MEDICATION

        return ContradictionType.UNKNOWN


class SemanticContradictionDetector:
    """LLM 语义矛盾检测器"""

    def __init__(
        self,
        provider: str = "anthropic",
        api_key: Optional[str] = None,
        model: Optional[str] = None,
        cache_dir: str = "data/llm_cache",
        use_cache: bool = True,
        dry_run: bool = False,
    ):
        """
        初始化语义矛盾检测器

        Args:
            provider: LLM 提供者 ("anthropic" 或 "openai")
            api_key: API 密钥（为空则从环境变量读取）
            model: 模型名称
            cache_dir: 缓存目录
            use_cache: 是否使用缓存
            dry_run: 是否为 dry-run 模式（返回模拟结果，不调用 API）
        """
        self.provider_name = provider
        self.llm_provider = None
        if not dry_run:
            self.llm_provider = create_llm_provider(provider, api_key, model)
        self.cache = LLMCache(cache_dir) if use_cache else None
        self.dry_run = dry_run

    def check_single(
        self,
        nursing_diagnosis: NursingDiagnosis,
        medical_order: MedicalOrder,
        use_cache: bool = True,
    ) -> SemanticCheckResult:
        """
        检测单对护理诊断与医嘱的语义矛盾

        Args:
            nursing_diagnosis: 护理诊断
            medical_order: 医嘱
            use_cache: 是否使用缓存

        Returns:
            SemanticCheckResult: 语义检查结果
        """
        patient_id = nursing_diagnosis.patient_id
        nursing_text = nursing_diagnosis.diagnosis_text
        order_text = medical_order.order_text

        # 检查缓存
        if use_cache and self.cache:
            cached = self.cache.get(nursing_text, order_text, patient_id)
            if cached:
                return SemanticCheckResult(
                    patient_id=patient_id,
                    nursing_text=nursing_text,
                    nursing_category=nursing_diagnosis.category.value,
                    order_text=order_text,
                    order_type=medical_order.order_type.value,
                    verdict=cached["verdict"],
                    confidence=cached["confidence"],
                    reasoning=cached["reasoning"],
                    suggestion=cached["suggestion"],
                    risk_level=cached["risk_level"],
                    cached=True,
                )

        # Dry-run 模式：返回模拟结果
        if self.dry_run:
            return self._mock_result(patient_id, nursing_text, order_text, nursing_diagnosis.category.value, medical_order.order_type.value)

        # 构建 prompt
        prompt = SEMANTIC_CONTRADICTION_PROMPT.format(
            patient_id=patient_id,
            nursing_text=nursing_text,
            nursing_category=nursing_diagnosis.category.value,
            order_text=order_text,
            order_type=medical_order.order_type.value,
        )

        try:
            # 调用 LLM
            messages = [{"role": "user", "content": prompt}]
            response = self.llm_provider.chat(messages)

            # 解析结果
            result = self._parse_response(response)

            # 缓存结果
            if self.cache:
                self.cache.set(nursing_text, order_text, patient_id, result)

            return SemanticCheckResult(
                patient_id=patient_id,
                nursing_text=nursing_text,
                nursing_category=nursing_diagnosis.category.value,
                order_text=order_text,
                order_type=medical_order.order_type.value,
                verdict=result["verdict"],
                confidence=result["confidence"],
                reasoning=result["reasoning"],
                suggestion=result["suggestion"],
                risk_level=result["risk_level"],
                cached=False,
            )

        except Exception as e:
            # API 调用失败时返回不确定结果
            return SemanticCheckResult(
                patient_id=patient_id,
                nursing_text=nursing_text,
                nursing_category=nursing_diagnosis.category.value,
                order_text=order_text,
                order_type=medical_order.order_type.value,
                verdict="UNCERTAIN",
                confidence=0.0,
                reasoning=f"API 调用失败: {str(e)[:30]}",
                suggestion="请人工核实",
                risk_level="info",
                cached=False,
            )

    def check_batch(
        self,
        items: List[SemanticCheckItem],
        use_cache: bool = True,
    ) -> List[SemanticCheckResult]:
        """
        批量检测语义矛盾（优化：减少 API 调用次数）

        Args:
            items: 检查项列表
            use_cache: 是否使用缓存

        Returns:
            List[SemanticCheckResult]: 检查结果列表
        """
        results: List[SemanticCheckResult] = []
        uncached_items: List[SemanticCheckItem] = []

        # 先检查缓存
        for item in items:
            if use_cache and self.cache:
                cached = self.cache.get(
                    item.nursing_diagnosis.diagnosis_text,
                    item.medical_order.order_text,
                    item.patient_id,
                )
                if cached:
                    results.append(
                        SemanticCheckResult(
                            patient_id=item.patient_id,
                            nursing_text=item.nursing_diagnosis.diagnosis_text,
                            nursing_category=item.nursing_diagnosis.category.value,
                            order_text=item.medical_order.order_text,
                            order_type=item.medical_order.order_type.value,
                            verdict=cached["verdict"],
                            confidence=cached["confidence"],
                            reasoning=cached["reasoning"],
                            suggestion=cached["suggestion"],
                            risk_level=cached["risk_level"],
                            cached=True,
                        )
                    )
                    continue
            uncached_items.append(item)

        # Dry-run 模式：为未缓存项返回模拟结果
        if self.dry_run:
            for item in uncached_items:
                results.append(
                    self._mock_result(
                        item.patient_id,
                        item.nursing_diagnosis.diagnosis_text,
                        item.medical_order.order_text,
                        item.nursing_diagnosis.category.value,
                        item.medical_order.order_type.value,
                    )
                )
            return results

        # 批量调用 LLM（每批最多 10 条）
        batch_size = 10
        for i in range(0, len(uncached_items), batch_size):
            batch = uncached_items[i:i + batch_size]
            batch_results = self._call_batch_llm(batch)
            results.extend(batch_results)

            # 缓存结果
            if self.cache:
                for item, result in zip(batch, batch_results):
                    self.cache.set(
                        item.nursing_diagnosis.diagnosis_text,
                        item.medical_order.order_text,
                        item.patient_id,
                        {
                            "verdict": result.verdict,
                            "confidence": result.confidence,
                            "reasoning": result.reasoning,
                            "suggestion": result.suggestion,
                            "risk_level": result.risk_level,
                        },
                    )

        return results

    def _call_batch_llm(self, items: List[SemanticCheckItem]) -> List[SemanticCheckResult]:
        """调用 LLM 批量判断"""
        # 构建批量 prompt
        records_text = []
        for item in items:
            records_text.append(
                f"- 患者ID: {item.patient_id}, "
                f"护理诊断: {item.nursing_diagnosis.diagnosis_text}, "
                f"医嘱: {item.medical_order.order_text}"
            )

        prompt = BATCH_CONTRADICTION_PROMPT.format(records="\n".join(records_text))

        try:
            messages = [{"role": "user", "content": prompt}]
            response = self.llm_provider.chat(messages)
            return self._parse_batch_response(response, items)
        except Exception as e:
            # API 调用失败时为所有项返回不确定结果
            return [
                SemanticCheckResult(
                    patient_id=item.patient_id,
                    nursing_text=item.nursing_diagnosis.diagnosis_text,
                    nursing_category=item.nursing_diagnosis.category.value,
                    order_text=item.medical_order.order_text,
                    order_type=item.medical_order.order_type.value,
                    verdict="UNCERTAIN",
                    confidence=0.0,
                    reasoning=f"API 调用失败: {str(e)[:30]}",
                    suggestion="请人工核实",
                    risk_level="info",
                    cached=False,
                )
                for item in items
            ]

    def _parse_response(self, response: str) -> dict:
        """解析 LLM 响应"""
        # 尝试提取 JSON
        text = response.strip()

        # 去掉可能的 markdown 代码块
        if text.startswith("```"):
            lines = text.split("\n")
            text = "\n".join(lines[1:-1] if lines[-1] == "```" else lines[1:])

        result = json.loads(text)

        # 验证字段
        required_fields = ["verdict", "confidence", "reasoning", "suggestion", "risk_level"]
        for field in required_fields:
            if field not in result:
                raise ValueError(f"Missing field: {field}")

        # 验证 verdict
        if result["verdict"] not in ["YES", "NO", "UNCERTAIN"]:
            result["verdict"] = "UNCERTAIN"

        # 验证 confidence
        result["confidence"] = max(0.0, min(1.0, float(result["confidence"])))

        # 验证 risk_level
        valid_risks = ["critical", "high", "medium", "low", "info"]
        if result["risk_level"] not in valid_risks:
            result["risk_level"] = "medium"

        return result

    def _parse_batch_response(self, response: str, items: List[SemanticCheckItem]) -> List[SemanticCheckResult]:
        """解析批量 LLM 响应"""
        text = response.strip()

        # 去掉可能的 markdown 代码块
        if text.startswith("```"):
            lines = text.split("\n")
            text = "\n".join(lines[1:-1] if lines[-1] == "```" else lines[1:])

        try:
            results_list = json.loads(text)
        except json.JSONDecodeError:
            # 解析失败，为所有项返回不确定结果
            return [
                SemanticCheckResult(
                    patient_id=item.patient_id,
                    nursing_text=item.nursing_diagnosis.diagnosis_text,
                    nursing_category=item.nursing_diagnosis.category.value,
                    order_text=item.medical_order.order_text,
                    order_type=item.medical_order.order_type.value,
                    verdict="UNCERTAIN",
                    confidence=0.0,
                    reasoning="批量解析失败",
                    suggestion="请人工核实",
                    risk_level="info",
                    cached=False,
                )
                for item in items
            ]

        results_map = {}
        for r in results_list:
            key = f"{r.get('patient_id', '')}|{r.get('nursing_text', '')}|{r.get('order_text', '')}"
            results_map[key] = r

        results = []
        for item in items:
            key = f"{item.patient_id}|{item.nursing_diagnosis.diagnosis_text}|{item.medical_order.order_text}"
            if key in results_map:
                r = results_map[key]
                results.append(
                    SemanticCheckResult(
                        patient_id=item.patient_id,
                        nursing_text=item.nursing_diagnosis.diagnosis_text,
                        nursing_category=item.nursing_diagnosis.category.value,
                        order_text=item.medical_order.order_text,
                        order_type=item.medical_order.order_type.value,
                        verdict=r.get("verdict", "UNCERTAIN"),
                        confidence=max(0.0, min(1.0, float(r.get("confidence", 0.0)))),
                        reasoning=r.get("reasoning", ""),
                        suggestion=r.get("suggestion", ""),
                        risk_level=r.get("risk_level", "medium"),
                        cached=False,
                    )
                )
            else:
                results.append(
                    SemanticCheckResult(
                        patient_id=item.patient_id,
                        nursing_text=item.nursing_diagnosis.diagnosis_text,
                        nursing_category=item.nursing_diagnosis.category.value,
                        order_text=item.medical_order.order_text,
                        order_type=item.medical_order.order_type.value,
                        verdict="UNCERTAIN",
                        confidence=0.0,
                        reasoning="未找到对应结果",
                        suggestion="请人工核实",
                        risk_level="info",
                        cached=False,
                    )
                )

        return results

    def _mock_result(
        self,
        patient_id: str,
        nursing_text: str,
        order_text: str,
        nursing_category: str,
        order_type: str,
    ) -> SemanticCheckResult:
        """生成模拟结果（用于 dry-run）"""
        # 简单的启发式模拟
        verdict = "NO"
        confidence = 0.95
        reasoning = "dry-run 模式：模拟判断"
        suggestion = "实际使用时需调用 LLM API"
        risk_level = "info"

        # 简单模拟矛盾检测
        nursing_lower = nursing_text.lower()
        order_lower = order_text.lower()

        if "低盐" in nursing_lower and ("氯化钠" in order_lower or "生理盐水" in order_lower):
            verdict = "YES"
            confidence = 0.85
            reasoning = "护理要求低盐但医嘱含高盐输液"
            suggestion = "请确认是否需要调整医嘱或护理措施"
            risk_level = "high"

        return SemanticCheckResult(
            patient_id=patient_id,
            nursing_text=nursing_text,
            nursing_category=nursing_category,
            order_text=order_text,
            order_type=order_type,
            verdict=verdict,
            confidence=confidence,
            reasoning=reasoning,
            suggestion=suggestion,
            risk_level=risk_level,
            cached=False,
        )


# =============================================================================
# 便捷函数
# =============================================================================

def detect_semantic_contradictions(
    nursing_diagnoses: List[NursingDiagnosis],
    medical_orders: List[MedicalOrder],
    provider: str = "anthropic",
    api_key: Optional[str] = None,
    use_cache: bool = True,
    dry_run: bool = False,
) -> List[ContradictionEvent]:
    """
    检测护理诊断与医嘱之间的语义矛盾

    Args:
        nursing_diagnoses: 护理诊断列表
        medical_orders: 医嘱列表
        provider: LLM 提供者
        api_key: API 密钥
        use_cache: 是否使用缓存
        dry_run: 是否为 dry-run 模式

    Returns:
        List[ContradictionEvent]: 矛盾事件列表
    """
    detector = SemanticContradictionDetector(
        provider=provider,
        api_key=api_key,
        use_cache=use_cache,
        dry_run=dry_run,
    )

    # 按患者分组
    patient_nursing: Dict[str, List[NursingDiagnosis]] = {}
    for nd in nursing_diagnoses:
        patient_nursing.setdefault(nd.patient_id, []).append(nd)

    patient_orders: Dict[str, List[MedicalOrder]] = {}
    for mo in medical_orders:
        patient_orders.setdefault(mo.patient_id, []).append(mo)

    # 构建检查项
    items: List[SemanticCheckItem] = []
    for patient_id in patient_nursing:
        nursing_list = patient_nursing.get(patient_id, [])
        orders_list = patient_orders.get(patient_id, [])
        for nursing in nursing_list:
            for order in orders_list:
                items.append(
                    SemanticCheckItem(
                        patient_id=patient_id,
                        nursing_diagnosis=nursing,
                        medical_order=order,
                    )
                )

    # 批量检测
    results = detector.check_batch(items, use_cache=use_cache)

    # 转换为矛盾事件
    contradictions = []
    for result in results:
        event = result.to_contradiction_event()
        if event:
            contradictions.append(event)

    return contradictions