# tasks/task_queue_v2.py
"""
任务队列 V2 - 吸收企业级方案的精华

改进点：
1. SQLite 持久化（重启不丢）
2. 线程池并行处理
3. 进度回调机制
4. 任务优先级
5. 超时处理
"""

import os
import json
import time
import uuid
import sqlite3
import threading
import logging
from pathlib import Path
from typing import Dict, Any, Optional, Callable, List
from dataclasses import dataclass, asdict
from enum import Enum
from datetime import datetime
from concurrent.futures import ThreadPoolExecutor, Future
from queue import PriorityQueue
import atexit

logger = logging.getLogger(__name__)


# ==================== 数据模型 ====================

class TaskStatus(str, Enum):
    PENDING = "pending"
    QUEUED = "queued"        # 已入队
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"
    TIMEOUT = "timeout"


class TaskPriority(int, Enum):
    HIGH = 1      # 高优先级（用户交互）
    NORMAL = 5    # 普通
    LOW = 10      # 低优先级（后台清理）


@dataclass
class Task:
    """任务对象"""
    task_id: str
    task_type: str
    status: TaskStatus
    priority: int = TaskPriority.NORMAL
    progress: int = 0
    result: Any = None
    error: Optional[str] = None
    created_at: str = ""
    started_at: Optional[str] = None
    completed_at: Optional[str] = None
    timeout_seconds: int = 300
    retries: int = 0
    max_retries: int = 0
    params: Dict = None
    metadata: Dict = None
    
    def __post_init__(self):
        if not self.created_at:
            self.created_at = datetime.now().isoformat()
        if self.params is None:
            self.params = {}
        if self.metadata is None:
            self.metadata = {}
    
    def to_dict(self) -> Dict:
        d = asdict(self)
        d['status'] = self.status.value
        return d
    
    @property
    def elapsed_seconds(self) -> Optional[float]:
        """已执行时间"""
        if self.started_at:
            end = self.completed_at or datetime.now().isoformat()
            start = datetime.fromisoformat(self.started_at)
            end_dt = datetime.fromisoformat(end)
            return (end_dt - start).total_seconds()
        return None
    
    @property
    def is_terminal(self) -> bool:
        """是否已终结"""
        return self.status in [
            TaskStatus.COMPLETED, 
            TaskStatus.FAILED, 
            TaskStatus.CANCELLED,
            TaskStatus.TIMEOUT
        ]


# ==================== SQLite 持久化 ====================

class TaskStorage:
    """任务持久化存储（SQLite）"""
    
    CREATE_TABLE_SQL = """
    CREATE TABLE IF NOT EXISTS tasks (
        task_id TEXT PRIMARY KEY,
        task_type TEXT NOT NULL,
        status TEXT NOT NULL,
        priority INTEGER DEFAULT 5,
        progress INTEGER DEFAULT 0,
        result TEXT,
        error TEXT,
        created_at TEXT,
        started_at TEXT,
        completed_at TEXT,
        timeout_seconds INTEGER DEFAULT 300,
        retries INTEGER DEFAULT 0,
        max_retries INTEGER DEFAULT 0,
        params TEXT,
        metadata TEXT
    );
    
    CREATE INDEX IF NOT EXISTS idx_status ON tasks(status);
    CREATE INDEX IF NOT EXISTS idx_created ON tasks(created_at);
    """
    
    def __init__(self, db_path: str = "./tasks/tasks.db"):
        self.db_path = db_path
        Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        self._init_db()
    
    def _init_db(self):
        """初始化数据库"""
        with sqlite3.connect(self.db_path) as conn:
            conn.executescript(self.CREATE_TABLE_SQL)
    
    def save(self, task: Task):
        """保存任务"""
        with sqlite3.connect(self.db_path) as conn:
            conn.execute("""
                INSERT OR REPLACE INTO tasks 
                (task_id, task_type, status, priority, progress, result, error,
                 created_at, started_at, completed_at, timeout_seconds, 
                 retries, max_retries, params, metadata)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                task.task_id, task.task_type, task.status.value, task.priority,
                task.progress, 
                json.dumps(task.result, ensure_ascii=False) if task.result else None,
                task.error, task.created_at, task.started_at, task.completed_at,
                task.timeout_seconds, task.retries, task.max_retries,
                json.dumps(task.params, ensure_ascii=False) if task.params else None,
                json.dumps(task.metadata, ensure_ascii=False) if task.metadata else None
            ))
    
    def load(self, task_id: str) -> Optional[Task]:
        """加载任务"""
        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            row = conn.execute(
                "SELECT * FROM tasks WHERE task_id = ?", (task_id,)
            ).fetchone()
            
            if not row:
                return None
            
            return Task(
                task_id=row['task_id'],
                task_type=row['task_type'],
                status=TaskStatus(row['status']),
                priority=row['priority'],
                progress=row['progress'],
                result=json.loads(row['result']) if row['result'] else None,
                error=row['error'],
                created_at=row['created_at'],
                started_at=row['started_at'],
                completed_at=row['completed_at'],
                timeout_seconds=row['timeout_seconds'],
                retries=row['retries'],
                max_retries=row['max_retries'],
                params=json.loads(row['params']) if row['params'] else None,
                metadata=json.loads(row['metadata']) if row['metadata'] else None
            )
    
    def list_pending(self, limit: int = 100) -> List[Task]:
        """获取待处理任务"""
        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            rows = conn.execute("""
                SELECT * FROM tasks 
                WHERE status IN ('pending', 'queued')
                ORDER BY priority, created_at
                LIMIT ?
            """, (limit,)).fetchall()
            
            return [self._row_to_task(r) for r in rows]
    
    def list_running(self) -> List[Task]:
        """获取运行中任务"""
        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            rows = conn.execute(
                "SELECT * FROM tasks WHERE status = 'running'", ()
            ).fetchall()
            return [self._row_to_task(r) for r in rows]
    
    def cleanup(self, max_age_hours: int = 24):
        """清理过期任务"""
        with sqlite3.connect(self.db_path) as conn:
            conn.execute("""
                DELETE FROM tasks 
                WHERE status IN ('completed', 'failed', 'cancelled', 'timeout')
                AND datetime(completed_at) < datetime('now', ?)
            """, (f'-{max_age_hours} hours',))
    
    def _row_to_task(self, row) -> Task:
        return Task(
            task_id=row['task_id'],
            task_type=row['task_type'],
            status=TaskStatus(row['status']),
            priority=row['priority'],
            progress=row['progress'],
            result=json.loads(row['result']) if row['result'] else None,
            error=row['error'],
            created_at=row['created_at'],
            started_at=row['started_at'],
            completed_at=row['completed_at'],
            timeout_seconds=row['timeout_seconds'],
            retries=row['retries'],
            max_retries=row['max_retries'],
            params=json.loads(row['params']) if row['params'] else {},
            metadata=json.loads(row['metadata']) if row['metadata'] else {}
        )


# ==================== 任务队列核心 ====================

class TaskQueueV2:
    """
    任务队列 V2
    
    特性：
    - SQLite 持久化（重启恢复）
    - 线程池并行处理
    - 优先级队列
    - 超时检测
    - 进度回调
    """
    
    def __init__(
        self,
        db_path: str = "./tasks/tasks.db",
        max_workers: int = 4,
        auto_start: bool = True
    ):
        self.storage = TaskStorage(db_path)
        self.max_workers = max_workers
        
        # 线程池
        self._executor: Optional[ThreadPoolExecutor] = None
        self._futures: Dict[str, Future] = {}
        
        # 处理器注册表
        self._handlers: Dict[str, Callable] = {}
        
        # 进度回调
        self._progress_callbacks: Dict[str, Callable] = {}
        
        # 状态
        self._running = False
        self._lock = threading.Lock()
        
        if auto_start:
            self.start()
        
        # 注册退出清理
        atexit.register(self.shutdown)
    
    def register_handler(self, task_type: str, handler: Callable):
        """注册任务处理器"""
        self._handlers[task_type] = handler
        logger.info(f"注册处理器: {task_type}")
    
    def start(self):
        """启动任务队列"""
        if self._running:
            return
        
        self._executor = ThreadPoolExecutor(max_workers=self.max_workers)
        self._running = True
        
        # 恢复未完成的任务
        self._recover_tasks()
        
        logger.info(f"任务队列启动，workers={self.max_workers}")
    
    def shutdown(self, wait: bool = True):
        """关闭任务队列"""
        if not self._running:
            return
        
        self._running = False
        
        if self._executor:
            self._executor.shutdown(wait=wait)
        
        logger.info("任务队列已关闭")
    
    def submit(
        self,
        task_type: str,
        params: Dict,
        priority: int = TaskPriority.NORMAL,
        timeout_seconds: int = 300,
        max_retries: int = 0,
        on_progress: Callable = None
    ) -> str:
        """
        提交任务
        
        Args:
            task_type: 任务类型
            params: 任务参数
            priority: 优先级（越小越高）
            timeout_seconds: 超时时间
            max_retries: 最大重试次数
            on_progress: 进度回调函数
        
        Returns:
            task_id
        """
        task_id = str(uuid.uuid4())[:8]
        
        task = Task(
            task_id=task_id,
            task_type=task_type,
            status=TaskStatus.PENDING,
            priority=priority,
            params=params,
            timeout_seconds=timeout_seconds,
            max_retries=max_retries
        )
        
        self.storage.save(task)
        
        # 保存进度回调
        if on_progress:
            self._progress_callbacks[task_id] = on_progress
        
        # 立即调度执行
        self._schedule_task(task)
        
        logger.info(f"任务已提交: {task_id} ({task_type})")
        return task_id
    
    def get_status(self, task_id: str) -> Optional[Task]:
        """获取任务状态"""
        return self.storage.load(task_id)
    
    def get_result(self, task_id: str) -> Optional[Dict]:
        """获取任务结果"""
        task = self.storage.load(task_id)
        if task and task.status == TaskStatus.COMPLETED:
            return task.result
        return None
    
    def cancel(self, task_id: str) -> bool:
        """取消任务"""
        task = self.storage.load(task_id)
        if not task:
            return False
        
        if task.is_terminal:
            return False
        
        # 取消 Future
        if task_id in self._futures:
            self._futures[task_id].cancel()
        
        # 更新状态
        task.status = TaskStatus.CANCELLED
        task.completed_at = datetime.now().isoformat()
        self.storage.save(task)
        
        logger.info(f"任务已取消: {task_id}")
        return True
    
    def list_tasks(
        self, 
        status: TaskStatus = None,
        limit: int = 50
    ) -> List[Task]:
        """列出任务"""
        # 简化实现，可扩展
        if status == TaskStatus.PENDING:
            return self.storage.list_pending(limit)
        elif status == TaskStatus.RUNNING:
            return self.storage.list_running()
        else:
            return []
    
    def update_progress(self, task_id: str, progress: int, message: str = ""):
        """更新进度（供 Worker 调用）"""
        task = self.storage.load(task_id)
        if task:
            task.progress = min(100, max(0, progress))
            if message:
                task.metadata['progress_message'] = message
            self.storage.save(task)
            
            # 触发回调
            if task_id in self._progress_callbacks:
                try:
                    self._progress_callbacks[task_id](progress, message)
                except Exception as e:
                    logger.warning(f"进度回调失败: {e}")
    
    # ==================== 内部方法 ====================
    
    def _schedule_task(self, task: Task):
        """调度任务执行"""
        if not self._running:
            logger.warning("任务队列未启动")
            return
        
        handler = self._handlers.get(task.task_type)
        if not handler:
            task.status = TaskStatus.FAILED
            task.error = f"未注册处理器: {task.task_type}"
            self.storage.save(task)
            return
        
        # 更新状态
        task.status = TaskStatus.QUEUED
        self.storage.save(task)
        
        # 提交到线程池
        future = self._executor.submit(
            self._execute_task,
            task.task_id,
            handler,
            task.params
        )
        self._futures[task.task_id] = future
    
    def _execute_task(
        self, 
        task_id: str, 
        handler: Callable, 
        params: Dict
    ):
        """执行任务（Worker 线程）"""
        task = self.storage.load(task_id)
        if not task:
            return
        
        try:
            # 更新状态
            task.status = TaskStatus.RUNNING
            task.started_at = datetime.now().isoformat()
            self.storage.save(task)
            
            logger.info(f"任务开始: {task_id}")
            
            # 创建进度回调
            def update_progress(progress: int, message: str = ""):
                self.update_progress(task_id, progress, message)
            
            # 执行处理器
            result = handler(params, update_progress)
            
            # 成功完成
            task.status = TaskStatus.COMPLETED
            task.result = result
            task.progress = 100
            task.completed_at = datetime.now().isoformat()
            self.storage.save(task)
            
            logger.info(f"任务完成: {task_id}, 耗时 {task.elapsed_seconds:.1f}s")
            
        except Exception as e:
            logger.error(f"任务失败: {task_id} - {e}")
            
            # 重试逻辑
            if task.retries < task.max_retries:
                task.retries += 1
                task.status = TaskStatus.PENDING
                self.storage.save(task)
                logger.info(f"任务重试: {task_id} ({task.retries}/{task.max_retries})")
                time.sleep(1)  # 延迟重试
                self._schedule_task(task)
            else:
                task.status = TaskStatus.FAILED
                task.error = str(e)
                task.completed_at = datetime.now().isoformat()
                self.storage.save(task)
        
        finally:
            # 清理 Future
            self._futures.pop(task_id, None)
            self._progress_callbacks.pop(task_id, None)
    
    def _recover_tasks(self):
        """恢复未完成的任务"""
        pending = self.storage.list_pending()
        for task in pending:
            logger.info(f"恢复任务: {task.task_id}")
            self._schedule_task(task)
    
    def _check_timeouts(self):
        """检查超时任务（可定期调用）"""
        running = self.storage.list_running()
        now = datetime.now()
        
        for task in running:
            if task.elapsed_seconds and task.elapsed_seconds > task.timeout_seconds:
                task.status = TaskStatus.TIMEOUT
                task.error = f"执行超时 ({task.timeout_seconds}s)"
                task.completed_at = now.isoformat()
                self.storage.save(task)
                
                # 取消 Future
                if task.task_id in self._futures:
                    self._futures[task.task_id].cancel()
                
                logger.warning(f"任务超时: {task.task_id}")


# ==================== 全局实例 ====================

_task_queue: Optional[TaskQueueV2] = None


def get_task_queue() -> TaskQueueV2:
    """获取全局任务队列"""
    global _task_queue
    if _task_queue is None:
        _task_queue = TaskQueueV2()
    return _task_queue


def init_task_queue(
    db_path: str = "./tasks/tasks.db",
    max_workers: int = 4
) -> TaskQueueV2:
    """初始化任务队列"""
    global _task_queue
    _task_queue = TaskQueueV2(db_path=db_path, max_workers=max_workers)
    return _task_queue