# tasks/background.py
"""
后台任务处理器

解决 Streamlit 单线程阻塞问题：
- 异步执行耗时任务（PDF解析、OCR）
- 轮询查询任务状态
- 支持多用户并发
"""

import os
import json
import time
import uuid
import threading
import logging
from pathlib import Path
from typing import Dict, Any, Optional, Callable
from dataclasses import dataclass, asdict
from enum import Enum
from datetime import datetime

logger = logging.getLogger(__name__)


class TaskStatus(str, Enum):
    """任务状态"""
    PENDING = "pending"      # 等待执行
    RUNNING = "running"      # 执行中
    COMPLETED = "completed"  # 已完成
    FAILED = "failed"        # 失败


@dataclass
class Task:
    """任务对象"""
    task_id: str
    task_type: str
    status: TaskStatus
    progress: int = 0          # 0-100
    result: Any = None
    error: Optional[str] = None
    created_at: str = ""
    started_at: Optional[str] = None
    completed_at: Optional[str] = None
    metadata: Dict = None
    
    def __post_init__(self):
        if not self.created_at:
            self.created_at = datetime.now().isoformat()
        if self.metadata is None:
            self.metadata = {}
    
    def to_dict(self) -> Dict:
        d = asdict(self)
        d['status'] = self.status.value
        return d


class TaskQueue:
    """
    任务队列（基于文件系统）
    
    轻量级实现，无需 Redis/RabbitMQ
    适合单机部署
    """
    
    def __init__(self, storage_dir: str = "./tasks"):
        self.storage_dir = Path(storage_dir)
        self.storage_dir.mkdir(parents=True, exist_ok=True)
        self._workers: Dict[str, threading.Thread] = {}
        self._stop_event = threading.Event()
    
    def submit(self, task_type: str, params: Dict, 
               handler: Callable = None) -> str:
        """
        提交任务
        
        Args:
            task_type: 任务类型
            params: 任务参数
            handler: 处理函数（如果不提供，需要启动 worker）
        
        Returns:
            task_id
        """
        task_id = str(uuid.uuid4())[:8]
        
        task = Task(
            task_id=task_id,
            task_type=task_type,
            status=TaskStatus.PENDING,
            metadata={"params": params}
        )
        
        self._save_task(task)
        
        # 如果提供了 handler，立即启动后台线程执行
        if handler:
            thread = threading.Thread(
                target=self._run_task,
                args=(task_id, handler, params),
                daemon=True
            )
            thread.start()
            self._workers[task_id] = thread
        
        logger.info(f"任务已提交: {task_id} ({task_type})")
        return task_id
    
    def get_status(self, task_id: str) -> Optional[Task]:
        """获取任务状态"""
        return self._load_task(task_id)
    
    def get_result(self, task_id: str) -> Optional[Dict]:
        """获取任务结果"""
        task = self._load_task(task_id)
        if task and task.status == TaskStatus.COMPLETED:
            return task.result
        return None
    
    def cancel(self, task_id: str) -> bool:
        """取消任务"""
        task = self._load_task(task_id)
        if task and task.status == TaskStatus.PENDING:
            task.status = TaskStatus.FAILED
            task.error = "已取消"
            self._save_task(task)
            return True
        return False
    
    def cleanup(self, max_age_hours: int = 24):
        """清理过期任务"""
        now = datetime.now()
        for task_file in self.storage_dir.glob("*.json"):
            try:
                with open(task_file, 'r') as f:
                    data = json.load(f)
                completed = data.get('completed_at')
                if completed:
                    completed_time = datetime.fromisoformat(completed)
                    if (now - completed_time).total_seconds() > max_age_hours * 3600:
                        task_file.unlink()
                        logger.info(f"清理过期任务: {task_file.stem}")
            except Exception as e:
                logger.warning(f"清理任务失败: {task_file} - {e}")
    
    def _run_task(self, task_id: str, handler: Callable, params: Dict):
        """执行任务（后台线程）"""
        task = self._load_task(task_id)
        if not task:
            return
        
        try:
            # 更新状态为运行中
            task.status = TaskStatus.RUNNING
            task.started_at = datetime.now().isoformat()
            self._save_task(task)
            
            # 执行任务
            logger.info(f"任务开始执行: {task_id}")
            
            # 支持进度回调
            def update_progress(progress: int):
                task.progress = progress
                self._save_task(task)
            
            result = handler(params, update_progress)
            
            # 更新状态为完成
            task.status = TaskStatus.COMPLETED
            task.result = result
            task.progress = 100
            task.completed_at = datetime.now().isoformat()
            self._save_task(task)
            
            logger.info(f"任务完成: {task_id}")
            
        except Exception as e:
            logger.error(f"任务失败: {task_id} - {e}")
            task.status = TaskStatus.FAILED
            task.error = str(e)
            task.completed_at = datetime.now().isoformat()
            self._save_task(task)
    
    def _save_task(self, task: Task):
        """保存任务到文件"""
        task_file = self.storage_dir / f"{task.task_id}.json"
        with open(task_file, 'w', encoding='utf-8') as f:
            json.dump(task.to_dict(), f, ensure_ascii=False, indent=2)
    
    def _load_task(self, task_id: str) -> Optional[Task]:
        """从文件加载任务"""
        task_file = self.storage_dir / f"{task_id}.json"
        if not task_file.exists():
            return None
        
        try:
            with open(task_file, 'r', encoding='utf-8') as f:
                data = json.load(f)
            
            return Task(
                task_id=data['task_id'],
                task_type=data['task_type'],
                status=TaskStatus(data['status']),
                progress=data.get('progress', 0),
                result=data.get('result'),
                error=data.get('error'),
                created_at=data.get('created_at', ''),
                started_at=data.get('started_at'),
                completed_at=data.get('completed_at'),
                metadata=data.get('metadata')
            )
        except Exception as e:
            logger.error(f"加载任务失败: {task_id} - {e}")
            return None


# ==================== 任务处理器 ====================

def parse_pdf_handler(params: Dict, update_progress: Callable) -> Dict:
    """PDF解析处理器"""
    file_path = params.get('file_path')
    
    if not file_path or not os.path.exists(file_path):
        raise ValueError(f"文件不存在: {file_path}")
    
    update_progress(10)
    
    # 导入解析器
    from parser.tender_parser import TenderParserV2
    
    parser = TenderParserV2()
    
    update_progress(20)
    
    # 解析
    analysis = parser.parse(file_path)
    
    update_progress(80)
    
    # 返回结果
    result = {
        'file_name': analysis.file_name,
        'total_pages': analysis.total_pages,
        'project_name': analysis.project_name,
        'budget': analysis.budget,
        'scoring_criteria': [
            {
                'category': c.category,
                'item': c.item,
                'max_score': c.max_score,
                'description': c.description[:200] if c.description else ''
            }
            for c in analysis.scoring_criteria
        ]
    }
    
    update_progress(100)
    
    return result


def score_response_handler(params: Dict, update_progress: Callable) -> Dict:
    """评分处理器"""
    from scoring import ScoringEngine, ScoringContext
    
    update_progress(10)
    
    engine = ScoringEngine()
    
    update_progress(20)
    
    result = engine.score(
        response_content=params.get('response_content', ''),
        criteria=params.get('criteria', []),
        context=ScoringContext(
            quote_price=params.get('quote_price'),
            budget_limit=params.get('budget_limit'),
            lowest_price=params.get('lowest_price')
        )
    )
    
    update_progress(100)
    
    return {
        'total_score': result.total_score,
        'max_score': result.max_score,
        'percentage': result.percentage,
        'confidence': result.confidence
    }


# ==================== 全局任务队列 ====================

_task_queue: Optional[TaskQueue] = None


def get_task_queue() -> TaskQueue:
    """获取全局任务队列"""
    global _task_queue
    if _task_queue is None:
        _task_queue = TaskQueue()
    return _task_queue


def submit_parse_task(file_path: str) -> str:
    """提交PDF解析任务"""
    queue = get_task_queue()
    return queue.submit(
        task_type="parse_pdf",
        params={"file_path": file_path},
        handler=parse_pdf_handler
    )


def submit_score_task(params: Dict) -> str:
    """提交评分任务"""
    queue = get_task_queue()
    return queue.submit(
        task_type="score_response",
        params=params,
        handler=score_response_handler
    )


# ==================== Streamlit 集成 ====================

def st_poll_task(st, task_id: str, poll_interval: float = 0.5, 
                 timeout: float = 300) -> Optional[Dict]:
    """
    Streamlit 任务轮询
    
    用法:
        task_id = submit_parse_task(file_path)
        result = st_poll_task(st, task_id)
    
    Args:
        st: streamlit 模块
        task_id: 任务ID
        poll_interval: 轮询间隔（秒）
        timeout: 超时时间（秒）
    
    Returns:
        任务结果，超时返回 None
    """
    import time as time_module
    
    queue = get_task_queue()
    start_time = time_module.time()
    
    progress_bar = st.progress(0)
    status_text = st.empty()
    
    while True:
        # 检查超时
        elapsed = time_module.time() - start_time
        if elapsed > timeout:
            status_text.error(f"任务超时 ({timeout}秒)")
            return None
        
        # 获取状态
        task = queue.get_status(task_id)
        
        if not task:
            status_text.error("任务不存在")
            return None
        
        # 更新UI
        progress_bar.progress(task.progress / 100)
        
        if task.status == TaskStatus.PENDING:
            status_text.info(f"⏳ 等待执行... {task.progress}%")
        
        elif task.status == TaskStatus.RUNNING:
            status_text.info(f"🔄 执行中... {task.progress}%")
        
        elif task.status == TaskStatus.COMPLETED:
            progress_bar.progress(1.0)
            status_text.success("✅ 执行完成")
            return task.result
        
        elif task.status == TaskStatus.FAILED:
            status_text.error(f"❌ 执行失败: {task.error}")
            return None
        
        # 等待下一次轮询
        time_module.sleep(poll_interval)