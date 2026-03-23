# tasks/lightweight.py
"""
轻量级任务处理（Streamlit 原生方案）

核心理念：
- 不过度设计
- 利用 Streamlit 的 session_state
- 单机场景最优解

适用场景：
- 单用户 / 少量并发
- MVP 快速验证
- 任务不需要跨会话持久化
"""

import threading
import time
import streamlit as st
from typing import Dict, Any, Callable, Optional
from dataclasses import dataclass, field
from datetime import datetime
import uuid


@dataclass
class TaskState:
    """任务状态（存放在 session_state）"""
    task_id: str
    status: str = "pending"  # pending, running, completed, failed
    progress: int = 0
    message: str = ""
    result: Any = None
    error: Optional[str] = None
    started_at: Optional[str] = None
    completed_at: Optional[str] = None
    
    def to_dict(self) -> Dict:
        return {
            "task_id": self.task_id,
            "status": self.status,
            "progress": self.progress,
            "message": self.message,
            "result": self.result,
            "error": self.error
        }


class LightweightTaskRunner:
    """
    轻量级任务运行器
    
    特点：
    - 直接使用 session_state 存储状态
    - 后台线程执行
    - 无需数据库轮询
    """
    
    def __init__(self, session_state_key: str = "task_runner"):
        self.session_state_key = session_state_key
    
    def _get_state(self) -> TaskState:
        """获取当前任务状态"""
        if self.session_state_key not in st.session_state:
            st.session_state[self.session_state_key] = TaskState(
                task_id=str(uuid.uuid4())[:8]
            )
        return st.session_state[self.session_state_key]
    
    def _set_state(self, state: TaskState):
        """设置任务状态"""
        st.session_state[self.session_state_key] = state
    
    def submit(
        self, 
        handler: Callable, 
        params: Dict,
        on_complete: Callable = None
    ) -> str:
        """
        提交任务
        
        Args:
            handler: 处理函数 fn(params, update_progress) -> result
            params: 任务参数
            on_complete: 完成回调 fn(result)
        
        Returns:
            task_id
        """
        state = self._get_state()
        
        # 重置状态
        state.status = "pending"
        state.progress = 0
        state.message = "准备执行..."
        state.result = None
        state.error = None
        state.started_at = datetime.now().isoformat()
        
        self._set_state(state)
        
        # 启动后台线程
        def run_in_thread():
            try:
                # 更新状态函数
                def update_progress(progress: int, message: str = ""):
                    state.progress = progress
                    state.message = message
                    self._set_state(state)
                
                # 标记运行
                state.status = "running"
                self._set_state(state)
                
                # 执行任务
                result = handler(params, update_progress)
                
                # 完成
                state.status = "completed"
                state.progress = 100
                state.result = result
                state.completed_at = datetime.now().isoformat()
                self._set_state(state)
                
                # 回调
                if on_complete:
                    on_complete(result)
                    
            except Exception as e:
                state.status = "failed"
                state.error = str(e)
                state.completed_at = datetime.now().isoformat()
                self._set_state(state)
        
        thread = threading.Thread(target=run_in_thread, daemon=True)
        thread.start()
        
        return state.task_id
    
    def get_status(self) -> TaskState:
        """获取当前状态"""
        return self._get_state()
    
    def is_running(self) -> bool:
        """是否正在运行"""
        return self._get_state().status == "running"
    
    def is_complete(self) -> bool:
        """是否已完成"""
        state = self._get_state()
        return state.status in ["completed", "failed"]
    
    def get_result(self) -> Any:
        """获取结果"""
        state = self._get_state()
        return state.result if state.status == "completed" else None
    
    def clear(self):
        """清除状态"""
        if self.session_state_key in st.session_state:
            del st.session_state[self.session_state_key]


# ==================== Streamlit 组件 ====================

def st_task_component(
    st_module,
    submit_label: str,
    handler: Callable,
    params: Dict,
    show_progress: bool = True,
    on_complete: Callable = None
) -> Optional[Any]:
    """
    Streamlit 任务组件（一站式）
    
    自动处理：
    - 提交按钮
    - 进度显示
    - 结果返回
    
    用法:
        result = st_task_component(
            st,
            submit_label="解析文档",
            handler=parse_pdf_handler,
            params={"file_path": file_path}
        )
        if result:
            st.json(result)
    
    Returns:
        任务结果（完成时），否则 None
    """
    runner = LightweightTaskRunner()
    
    # 提交按钮（只在空闲时显示）
    state = runner.get_status()
    
    if state.status not in ["running"]:
        if st_module.button(submit_label, type="primary"):
            runner.submit(handler, params, on_complete)
            st_module.rerun()
    
    # 显示状态
    if state.status == "running":
        if show_progress:
            st_module.progress(state.progress / 100)
            st_module.info(f"🔄 {state.message} ({state.progress}%)")
        return None
    
    elif state.status == "completed":
        st_module.success(f"✅ 完成！")
        result = state.result
        runner.clear()  # 清除状态
        return result
    
    elif state.status == "failed":
        st_module.error(f"❌ 失败: {state.error}")
        runner.clear()
        return None
    
    return None


def st_progress_placeholder(st_module, runner: LightweightTaskRunner) -> Optional[Any]:
    """
    进度占位符（用于更灵活的控制）
    
    用法:
        runner = LightweightTaskRunner()
        
        if st.button("开始"):
            runner.submit(handler, params)
        
        result = st_progress_placeholder(st, runner)
        if result:
            # 处理结果
    """
    state = runner.get_status()
    
    if state.status == "pending":
        return None
    
    elif state.status == "running":
        st_module.progress(state.progress / 100)
        st_module.caption(f"🔄 {state.message}")
        return None
    
    elif state.status == "completed":
        st_module.success("✅ 完成")
        return state.result
    
    elif state.status == "failed":
        st_module.error(f"❌ {state.error}")
        return None
    
    return None


# ==================== 预定义处理器 ====================

def create_parse_handler():
    """创建 PDF 解析处理器"""
    def handler(params: Dict, update_progress: Callable) -> Dict:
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
    
    return handler


def create_score_handler():
    """创建评分处理器"""
    def handler(params: Dict, update_progress: Callable) -> Dict:
        from scoring import ScoringEngine, ScoringContext
        
        update_progress(20, "初始化...")
        
        engine = ScoringEngine()
        
        context = ScoringContext(
            quote_price=params.get('quote_price'),
            budget_limit=params.get('budget_limit'),
            lowest_price=params.get('lowest_price')
        )
        
        update_progress(50, "计算中...")
        
        result = engine.score(
            response_content=params.get('response_content', ''),
            criteria=params.get('criteria', []),
            context=context
        )
        
        update_progress(100, "完成")
        
        return {
            'total_score': result.total_score,
            'max_score': result.max_score,
            'percentage': result.percentage
        }
    
    return handler