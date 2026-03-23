# tasks/cached_runner.py
"""
缓存式任务运行器（推荐方案）

核心改进：
- 使用 @st.cache_resource 保持线程池跨会话存活
- 全局单例线程池
- st.empty() 动态更新 UI
"""

import threading
import time
from typing import Dict, Any, Callable, Optional
from dataclasses import dataclass
from datetime import datetime
import uuid
from concurrent.futures import ThreadPoolExecutor, Future
import streamlit as st


@dataclass
class TaskInfo:
    """任务信息"""
    task_id: str
    status: str = "pending"
    progress: int = 0
    message: str = ""
    result: Any = None
    error: Optional[str] = None
    started_at: Optional[str] = None
    completed_at: Optional[str] = None


@st.cache_resource
def get_global_executor(max_workers: int = 4) -> ThreadPoolExecutor:
    """
    获取全局线程池（跨会话共享）
    
    使用 @st.cache_resource 确保：
    - 线程池只创建一次
    - 多个用户共享同一个线程池
    - 不会因为页面刷新而重建
    """
    return ThreadPoolExecutor(max_workers=max_workers)


class CachedTaskRunner:
    """
    缓存式任务运行器
    
    特点：
    - 使用全局线程池（@st.cache_resource）
    - 任务状态存 session_state
    - 支持进度更新
    """
    
    # 全局任务注册表（跨会话）
    _tasks: Dict[str, TaskInfo] = {}
    _futures: Dict[str, Future] = {}
    _lock = threading.Lock()
    
    def __init__(self, session_key: str = "current_task"):
        self.session_key = session_key
        self.executor = get_global_executor()
    
    def submit(
        self,
        handler: Callable,
        params: Dict,
        on_progress: Callable = None,
        on_complete: Callable = None
    ) -> str:
        """
        提交任务到全局线程池
        
        Args:
            handler: fn(params, update_progress) -> result
            params: 任务参数
            on_progress: 进度回调 fn(progress, message)
            on_complete: 完成回调 fn(result)
        
        Returns:
            task_id
        """
        task_id = str(uuid.uuid4())[:8]
        
        # 创建任务信息
        task = TaskInfo(
            task_id=task_id,
            status="pending",
            started_at=datetime.now().isoformat()
        )
        
        # 注册到全局表
        with self._lock:
            self._tasks[task_id] = task
        
        # 记录到 session_state
        st.session_state[self.session_key] = task_id
        
        # 定义任务执行函数
        def run_task():
            try:
                # 更新状态
                with self._lock:
                    self._tasks[task_id].status = "running"
                
                # 进度更新函数
                def update_progress(progress: int, message: str = ""):
                    with self._lock:
                        if task_id in self._tasks:
                            self._tasks[task_id].progress = progress
                            self._tasks[task_id].message = message
                    
                    # 调用外部回调
                    if on_progress:
                        on_progress(progress, message)
                
                # 执行任务
                result = handler(params, update_progress)
                
                # 标记完成
                with self._lock:
                    if task_id in self._tasks:
                        self._tasks[task_id].status = "completed"
                        self._tasks[task_id].progress = 100
                        self._tasks[task_id].result = result
                        self._tasks[task_id].completed_at = datetime.now().isoformat()
                
                # 完成回调
                if on_complete:
                    on_complete(result)
                    
            except Exception as e:
                with self._lock:
                    if task_id in self._tasks:
                        self._tasks[task_id].status = "failed"
                        self._tasks[task_id].error = str(e)
                        self._tasks[task_id].completed_at = datetime.now().isoformat()
        
        # 提交到线程池
        future = self.executor.submit(run_task)
        with self._lock:
            self._futures[task_id] = future
        
        return task_id
    
    def get_task(self, task_id: str = None) -> Optional[TaskInfo]:
        """获取任务状态"""
        if task_id is None:
            task_id = st.session_state.get(self.session_key)
        
        if not task_id:
            return None
        
        with self._lock:
            return self._tasks.get(task_id)
    
    def get_current_task_id(self) -> Optional[str]:
        """获取当前会话的任务ID"""
        return st.session_state.get(self.session_key)
    
    def clear_current(self):
        """清除当前会话的任务"""
        if self.session_key in st.session_state:
            del st.session_state[self.session_key]


# ==================== Streamlit 组件（使用 st.empty）====================

def st_run_task(
    handler: Callable,
    params: Dict,
    button_label: str = "执行",
    button_type: str = "primary",
    show_progress: bool = True,
    clear_on_complete: bool = True
) -> Optional[Any]:
    """
    Streamlit 任务执行组件（推荐）
    
    特点：
    - 使用全局线程池
    - st.empty() 占位符
    - 自动处理 UI 更新
    
    用法:
        result = st_run_task(
            handler=parse_handler,
            params={"file_path": file_path},
            button_label="解析文档"
        )
        if result:
            st.json(result)
    
    Returns:
        任务结果（完成时），否则 None
    """
    runner = CachedTaskRunner()
    current_task_id = runner.get_current_task_id()
    
    # 创建 UI 占位符
    button_placeholder = st.empty()
    progress_placeholder = st.empty()
    status_placeholder = st.empty()
    
    # 检查是否有进行中的任务
    if current_task_id:
        task = runner.get_task(current_task_id)
        
        if task:
            if task.status == "running":
                # 显示进度
                if show_progress:
                    progress_placeholder.progress(task.progress / 100)
                    status_placeholder.info(f"🔄 {task.message} ({task.progress}%)")
                return None
            
            elif task.status == "completed":
                status_placeholder.success("✅ 完成")
                result = task.result
                if clear_on_complete:
                    runner.clear_current()
                return result
            
            elif task.status == "failed":
                status_placeholder.error(f"❌ {task.error}")
                if clear_on_complete:
                    runner.clear_current()
                return None
    
    # 显示执行按钮
    if button_placeholder.button(button_label, type=button_type):
        task_id = runner.submit(handler, params)
        st.rerun()
    
    return None


def st_task_progress(
    task_id: str = None,
    auto_rerun: bool = True,
    rerun_interval: float = 0.5
) -> Optional[TaskInfo]:
    """
    显示任务进度（使用 st.empty 占位符）
    
    用法:
        task_id = runner.submit(handler, params)
        
        with st.spinner("处理中..."):
            while True:
                task = st_task_progress(task_id)
                if task and task.status in ["completed", "failed"]:
                    break
                time.sleep(rerun_interval)
        
        if task.status == "completed":
            st.json(task.result)
    """
    runner = CachedTaskRunner()
    task = runner.get_task(task_id)
    
    if not task:
        st.warning("任务不存在")
        return None
    
    # 使用 st.empty 的上下文管理器模式
    progress_container = st.container()
    
    with progress_container:
        if task.status == "pending":
            st.info("⏳ 等待执行...")
        
        elif task.status == "running":
            st.progress(task.progress / 100)
            st.caption(f"🔄 {task.message} ({task.progress}%)")
            
            if auto_rerun:
                time.sleep(rerun_interval)
                st.rerun()
        
        elif task.status == "completed":
            st.success(f"✅ 完成！耗时 {_calc_elapsed(task):.1f}s")
        
        elif task.status == "failed":
            st.error(f"❌ 失败: {task.error}")
    
    return task


def _calc_elapsed(task: TaskInfo) -> float:
    """计算耗时"""
    if task.started_at:
        end = task.completed_at or datetime.now().isoformat()
        start = datetime.fromisoformat(task.started_at)
        end_dt = datetime.fromisoformat(end)
        return (end_dt - start).total_seconds()
    return 0


# ==================== 预定义处理器 ====================

def parse_pdf_handler(params: Dict, update_progress: Callable) -> Dict:
    """PDF 解析处理器"""
    from parser.tender_parser import TenderParserV2
    import os
    
    file_path = params.get('file_path')
    
    if not file_path or not os.path.exists(file_path):
        raise ValueError(f"文件不存在: {file_path}")
    
    update_progress(10, "开始解析...")
    
    parser = TenderParserV2()
    analysis = parser.parse(file_path)
    
    update_progress(100, "完成")
    
    return {
        'file_name': analysis.file_name,
        'total_pages': analysis.total_pages,
        'project_name': analysis.project_name,
        'scoring_criteria': [
            {'category': c.category, 'item': c.item, 'max_score': c.max_score}
            for c in analysis.scoring_criteria
        ]
    }


def score_response_handler(params: Dict, update_progress: Callable) -> Dict:
    """评分处理器"""
    from scoring import ScoringEngine, ScoringContext
    
    update_progress(20, "初始化评分引擎...")
    
    engine = ScoringEngine()
    
    context = ScoringContext(
        quote_price=params.get('quote_price'),
        budget_limit=params.get('budget_limit'),
        lowest_price=params.get('lowest_price')
    )
    
    update_progress(50, "计算得分...")
    
    result = engine.score(
        response_content=params.get('response_content', ''),
        criteria=params.get('criteria', []),
        context=context
    )
    
    update_progress(100, "完成")
    
    return {
        'total_score': result.total_score,
        'max_score': result.max_score,
        'percentage': result.percentage,
        'criteria_scores': [
            {'name': cs.criterion_name, 'score': cs.score}
            for cs in result.criteria_scores
        ]
    }