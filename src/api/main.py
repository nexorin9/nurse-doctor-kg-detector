"""
FastAPI Web 服务主程序
提供文件上传、矛盾检测和报告生成 API
"""

import sys
import uuid
import asyncio
import logging
from pathlib import Path
from typing import Optional, List, Dict, Any
from datetime import datetime
from enum import Enum

from fastapi import FastAPI, UploadFile, File, HTTPException, WebSocket, WebSocketDisconnect, BackgroundTasks
from pydantic import BaseModel

# 添加项目根目录到 Python 路径（在标准库导入之后、第三方导入之前）
project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root))

from src.normalizers.nursing_normalizer import load_nursing_records_from_file, NursingNormalizer  # noqa: E402
from src.normalizers.order_normalizer import load_orders_from_file, OrderNormalizer  # noqa: E402
from src.normalizers.diagnosis_normalizer import load_diagnoses_from_file, DiagnosisNormalizer  # noqa: E402
from src.rules.contradiction_rules import ContradictionRuleEngine  # noqa: E402
from src.reports.contradiction_report import ContradictionReportGenerator, ReportConfig  # noqa: E402
from src.models.contradiction import RiskLevel  # noqa: E402

# 配置日志
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# 创建 FastAPI 应用
app = FastAPI(
    title="医护记录一致性知识图谱检测器 API",
    description="检测护理诊断与医嘱之间的矛盾，支持文件上传、异步检测和实时进度推送",
    version="0.1.0"
)


# ============== 数据模型 ==============

class TaskStatus(str, Enum):
    """任务状态枚举"""
    PENDING = "pending"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"


class UploadResponse(BaseModel):
    """文件上传响应"""
    task_id: str
    files_received: Dict[str, str]
    message: str


class ScanRequest(BaseModel):
    """扫描请求"""
    task_id: str
    min_risk: Optional[str] = "info"
    max_items: Optional[int] = 100
    dry_run: Optional[bool] = True


class ScanResponse(BaseModel):
    """扫描响应"""
    task_id: str
    status: TaskStatus
    message: str


class ReportResponse(BaseModel):
    """报告响应"""
    task_id: str
    status: TaskStatus
    report: Optional[Dict[str, Any]] = None
    message: str


class TaskInfo(BaseModel):
    """任务信息"""
    task_id: str
    status: TaskStatus
    progress: int = 0
    message: str = ""
    created_at: datetime
    completed_at: Optional[datetime] = None
    files: Dict[str, str] = {}
    result: Optional[Dict[str, Any]] = None
    error: Optional[str] = None


# ============== 任务队列（内存） ==============

class TaskQueue:
    """内存任务队列"""

    def __init__(self):
        self._tasks: Dict[str, TaskInfo] = {}
        self._websocket_connections: Dict[str, List[WebSocket]] = {}

    def create_task(self, files: Dict[str, str]) -> str:
        """创建新任务"""
        task_id = str(uuid.uuid4())[:8]
        self._tasks[task_id] = TaskInfo(
            task_id=task_id,
            status=TaskStatus.PENDING,
            files=files,
            created_at=datetime.now()
        )
        self._websocket_connections[task_id] = []
        logger.info(f"创建任务: {task_id}")
        return task_id

    def get_task(self, task_id: str) -> Optional[TaskInfo]:
        """获取任务信息"""
        return self._tasks.get(task_id)

    def update_task(self, task_id: str, **kwargs):
        """更新任务状态"""
        if task_id in self._tasks:
            task = self._tasks[task_id]
            for key, value in kwargs.items():
                if hasattr(task, key):
                    setattr(task, key, value)
            # 通知 WebSocket 客户端
            asyncio.create_task(self._notify_websocket(task_id))

    def add_websocket(self, task_id: str, websocket: WebSocket):
        """添加 WebSocket 连接"""
        if task_id in self._websocket_connections:
            self._websocket_connections[task_id].append(websocket)

    def remove_websocket(self, task_id: str, websocket: WebSocket):
        """移除 WebSocket 连接"""
        if task_id in self._websocket_connections:
            if websocket in self._websocket_connections[task_id]:
                self._websocket_connections[task_id].remove(websocket)

    async def _notify_websocket(self, task_id: str):
        """通知 WebSocket 客户端任务状态更新"""
        if task_id in self._websocket_connections:
            task = self._tasks.get(task_id)
            if task:
                for websocket in self._websocket_connections[task_id][:]:
                    try:
                        await websocket.send_json({
                            "task_id": task_id,
                            "status": task.status,
                            "progress": task.progress,
                            "message": task.message
                        })
                    except Exception:
                        # 连接已断开，移除
                        if websocket in self._websocket_connections[task_id]:
                            self._websocket_connections[task_id].remove(websocket)


# 全局任务队列实例
task_queue = TaskQueue()


# ============== 辅助函数 ==============

def save_upload_file(upload_file: UploadFile, task_id: str, file_type: str) -> str:
    """保存上传的文件到临时目录"""
    temp_dir = project_root / "data" / "temp" / task_id
    temp_dir.mkdir(parents=True, exist_ok=True)

    file_path = temp_dir / f"{file_type}_{upload_file.filename}"
    with open(file_path, "wb") as f:
        content = upload_file.file.read()
        f.write(content)

    return str(file_path)


async def run_detection(
    task_id: str,
    nursing_path: Optional[str],
    orders_path: Optional[str],
    diagnoses_path: Optional[str],
    min_risk: str,
    max_items: int,
    dry_run: bool
):
    """执行矛盾检测（异步）"""
    try:
        task_queue.update_task(
            task_id,
            status=TaskStatus.PROCESSING,
            progress=10,
            message="正在初始化..."
        )

        # 加载标准化器
        nursing_normalizer = NursingNormalizer()
        order_normalizer = OrderNormalizer()
        diagnosis_normalizer = DiagnosisNormalizer()

        nursing_diagnoses = []
        medical_orders = []
        medical_diagnoses = []

        # 加载护理记录
        if nursing_path:
            task_queue.update_task(
                task_id,
                progress=20,
                message="正在加载护理记录..."
            )
            nursing_diagnoses = load_nursing_records_from_file(nursing_path, nursing_normalizer)

        # 加载医嘱
        if orders_path:
            task_queue.update_task(
                task_id,
                progress=35,
                message="正在加载医嘱数据..."
            )
            medical_orders = load_orders_from_file(orders_path, order_normalizer)

        # 加载诊断
        if diagnoses_path:
            task_queue.update_task(
                task_id,
                progress=50,
                message="正在加载医疗诊断..."
            )
            medical_diagnoses = load_diagnoses_from_file(diagnoses_path, diagnosis_normalizer)

        # 初始化规则引擎
        task_queue.update_task(
            task_id,
            progress=60,
            message="正在执行矛盾检测..."
        )
        rule_engine = ContradictionRuleEngine()

        # 执行检测
        contradictions = rule_engine.detect_contradictions(
            nursing_diagnoses,
            medical_orders,
            medical_diagnoses if medical_diagnoses else None
        )

        # 生成报告
        task_queue.update_task(
            task_id,
            progress=80,
            message="正在生成报告..."
        )

        risk_map = {
            "critical": RiskLevel.CRITICAL,
            "high": RiskLevel.HIGH,
            "medium": RiskLevel.MEDIUM,
            "low": RiskLevel.LOW,
            "info": RiskLevel.INFO
        }
        min_risk_level = risk_map.get(min_risk, RiskLevel.INFO)

        config = ReportConfig(
            include_llm_unchecked=True,
            include_verified=True,
            include_info=True,
            min_risk_level=min_risk_level,
            max_items_per_section=max_items
        )

        generator = ContradictionReportGenerator(config)
        report = generator.generate(contradictions)

        # 更新任务完成
        task_queue.update_task(
            task_id,
            status=TaskStatus.COMPLETED,
            progress=100,
            message="检测完成",
            completed_at=datetime.now(),
            result=report.to_dict()
        )

        logger.info(f"任务 {task_id} 完成: 检测到 {len(contradictions)} 个矛盾")

    except Exception as e:
        logger.error(f"任务 {task_id} 失败: {e}")
        task_queue.update_task(
            task_id,
            status=TaskStatus.FAILED,
            message=f"检测失败: {str(e)}",
            error=str(e),
            completed_at=datetime.now()
        )


# ============== API 端点 ==============

@app.get("/")
async def root():
    """API 根路径"""
    return {
        "name": "医护记录一致性知识图谱检测器 API",
        "version": "0.1.0",
        "docs": "/docs"
    }


@app.get("/health")
async def health_check():
    """健康检查"""
    return {"status": "healthy"}


@app.post("/upload", response_model=UploadResponse)
async def upload_files(
    background_tasks: BackgroundTasks,
    nursing: Optional[UploadFile] = File(None),
    orders: Optional[UploadFile] = File(None),
    diagnoses: Optional[UploadFile] = File(None)
):
    """
    上传数据文件

    - **nursing**: 护理记录文件（CSV/Excel）
    - **orders**: 医嘱文件（CSV/Excel）
    - **diagnoses**: 医疗诊断文件（CSV/Excel）
    """
    # 至少需要上传一个文件
    if not nursing and not orders and not diagnoses:
        raise HTTPException(
            status_code=400,
            detail="至少需要上传一个文件（护理记录、医嘱或诊断）"
        )

    # 创建任务
    files_received = {}

    try:
        # 保存护理记录
        if nursing:
            task_id_for_upload = str(uuid.uuid4())[:8]
            save_upload_file(nursing, task_id_for_upload, "nursing")
            files_received["nursing"] = nursing.filename

        # 保存医嘱
        if orders:
            if not nursing and not diagnoses:
                task_id_for_upload = str(uuid.uuid4())[:8]
            save_upload_file(orders, task_id_for_upload, "orders")
            files_received["orders"] = orders.filename

        # 保存诊断
        if diagnoses:
            if not nursing and not orders:
                task_id_for_upload = str(uuid.uuid4())[:8]
            save_upload_file(diagnoses, task_id_for_upload, "diagnoses")
            files_received["diagnoses"] = diagnoses.filename

        # 创建任务记录
        task_id = task_queue.create_task(files_received)

        return UploadResponse(
            task_id=task_id,
            files_received=files_received,
            message="文件上传成功，请使用返回的 task_id 调用 /scan 端点开始检测"
        )

    except Exception as e:
        logger.error(f"文件上传失败: {e}")
        raise HTTPException(status_code=500, detail=f"文件上传失败: {str(e)}")


@app.post("/scan", response_model=ScanResponse)
async def start_scan(request: ScanRequest, background_tasks: BackgroundTasks):
    """
    开始矛盾检测扫描

    - **task_id**: 从 /upload 获取的任务ID
    - **min_risk**: 最低风险等级过滤（critical/high/medium/low/info）
    - **max_items**: 每个 section 最大条目数
    - **dry_run**: 是否仅使用规则引擎（不调用 LLM）
    """
    task_info = task_queue.get_task(request.task_id)
    if not task_info:
        raise HTTPException(status_code=404, detail="任务不存在或已过期")

    if task_info.status not in [TaskStatus.PENDING, TaskStatus.FAILED]:
        raise HTTPException(
            status_code=400,
            detail=f"任务状态不允许扫描（当前状态: {task_info.status}）"
        )

    # 获取文件路径
    temp_dir = project_root / "data" / "temp" / request.task_id
    nursing_path = None
    orders_path = None
    diagnoses_path = None

    for file_path in temp_dir.glob("*_*.csv"):
        if file_path.name.startswith("nursing_"):
            nursing_path = str(file_path)
        elif file_path.name.startswith("orders_"):
            orders_path = str(file_path)
        elif file_path.name.startswith("diagnoses_"):
            diagnoses_path = str(file_path)

    # 后台执行检测
    background_tasks.add_task(
        run_detection,
        request.task_id,
        nursing_path,
        orders_path,
        diagnoses_path,
        request.min_risk or "info",
        request.max_items or 100,
        request.dry_run if request.dry_run is not None else True
    )

    return ScanResponse(
        task_id=request.task_id,
        status=TaskStatus.PROCESSING,
        message="检测任务已启动，请通过 WebSocket 或 /report 端点跟踪进度"
    )


@app.get("/report/{task_id}", response_model=ReportResponse)
async def get_report(task_id: str):
    """
    获取检测报告

    - **task_id**: 任务ID
    """
    task_info = task_queue.get_task(task_id)
    if not task_info:
        raise HTTPException(status_code=404, detail="任务不存在或已过期")

    if task_info.status == TaskStatus.PENDING:
        return ReportResponse(
            task_id=task_id,
            status=TaskStatus.PENDING,
            message="任务等待中，请稍后"
        )
    elif task_info.status == TaskStatus.PROCESSING:
        return ReportResponse(
            task_id=task_id,
            status=TaskStatus.PROCESSING,
            message=f"检测进行中 ({task_info.progress}%)"
        )
    elif task_info.status == TaskStatus.FAILED:
        return ReportResponse(
            task_id=task_id,
            status=TaskStatus.FAILED,
            message=f"检测失败: {task_info.error}"
        )
    else:
        return ReportResponse(
            task_id=task_id,
            status=TaskStatus.COMPLETED,
            report=task_info.result,
            message="检测完成"
        )


@app.get("/status/{task_id}")
async def get_status(task_id: str):
    """
    获取任务状态

    - **task_id**: 任务ID
    """
    task_info = task_queue.get_task(task_id)
    if not task_info:
        raise HTTPException(status_code=404, detail="任务不存在或已过期")

    return {
        "task_id": task_id,
        "status": task_info.status,
        "progress": task_info.progress,
        "message": task_info.message,
        "created_at": task_info.created_at.isoformat(),
        "completed_at": task_info.completed_at.isoformat() if task_info.completed_at else None
    }


@app.websocket("/ws/{task_id}")
async def websocket_endpoint(websocket: WebSocket, task_id: str):
    """
    WebSocket 实时进度推送

    - **task_id**: 任务ID
    """
    task_info = task_queue.get_task(task_id)
    if not task_info:
        await websocket.close(code=4004, reason="任务不存在或已过期")
        return

    await websocket.accept()
    task_queue.add_websocket(task_id, websocket)

    try:
        # 发送当前状态
        await websocket.send_json({
            "task_id": task_id,
            "status": task_info.status,
            "progress": task_info.progress,
            "message": task_info.message
        })

        # 保持连接直到任务完成
        while True:
            task = task_queue.get_task(task_id)
            if not task or task.status in [TaskStatus.COMPLETED, TaskStatus.FAILED]:
                break
            await asyncio.sleep(1)

    except WebSocketDisconnect:
        logger.info(f"WebSocket 客户端断开: {task_id}")
    finally:
        task_queue.remove_websocket(task_id, websocket)


# ============== 启动命令 ==============

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
