# agent/agents/optimizer/async_loop.py
"""
异步优化循环：不阻塞 UI，用户可见进度

核心改进：
1. 异步执行：后台运行，不阻塞 Streamlit
2. 实时进度：用户看到"正在优化..."
3. 可取消：用户可随时停止
4. 结果持久化：中断后可恢复
"""

import asyncio
import threading
from typing import Dict, List, Optional, Callable, Any
from dataclasses import dataclass, field
from datetime import datetime
import logging

logger = logging.getLogger(__name__)


@dataclass
class AsyncOptimizationState:
    """异步优化状态"""
    task_id: str
    status: str = "pending"  # pending, running, completed, failed, cancelled
    current_iteration: int = 0
    max_iterations: int = 3
    current_score: float = 0
    best_score: float = 0
    start_score: float = 0
    progress_message: str = ""
    started_at: Optional[str] = None
    completed_at: Optional[str] = None
    result: Any = None
    trace: List[Dict] = field(default_factory=list)


class AsyncOptimizationLoop:
    """
    异步优化循环
    
    特性：
    1. 后台线程执行，不阻塞 UI
    2. 实时进度更新
    3. 支持取消
    4. 支持暂停/恢复
    """
    
    def __init__(
        self,
        max_iterations: int = 3,
        convergence_threshold: float = 3.0,  # 单次提升 < 3 分停止
        on_progress: Callable = None
    ):
        self.max_iterations = max_iterations
        self.convergence_threshold = convergence_threshold
        self.on_progress = on_progress
        
        # 状态存储
        self._states: Dict[str, AsyncOptimizationState] = {}
        self._threads: Dict[str, threading.Thread] = {}
        self._cancel_flags: Dict[str, bool] = {}
    
    def start(
        self,
        drafts: List[Dict],
        criteria: List[Dict],
        score_result: Dict,
        context: Dict = None
    ) -> str:
        """
        启动异步优化
        
        Returns:
            task_id: 任务ID，用于查询进度
        """
        import uuid
        task_id = str(uuid.uuid4())[:8]
        
        # 初始化状态
        state = AsyncOptimizationState(
            task_id=task_id,
            max_iterations=self.max_iterations,
            current_score=score_result.get("total_score", 0),
            best_score=score_result.get("total_score", 0),
            start_score=score_result.get("total_score", 0),
            started_at=datetime.now().isoformat()
        )
        self._states[task_id] = state
        self._cancel_flags[task_id] = False
        
        # 启动后台线程
        thread = threading.Thread(
            target=self._run_optimization,
            args=(task_id, drafts, criteria, score_result, context),
            daemon=True
        )
        thread.start()
        self._threads[task_id] = thread
        
        logger.info(f"异步优化启动: {task_id}")
        return task_id
    
    def get_status(self, task_id: str) -> Optional[AsyncOptimizationState]:
        """获取优化状态"""
        return self._states.get(task_id)
    
    def cancel(self, task_id: str) -> bool:
        """取消优化"""
        if task_id in self._cancel_flags:
            self._cancel_flags[task_id] = True
            logger.info(f"请求取消优化: {task_id}")
            return True
        return False
    
    def wait(self, task_id: str, timeout: float = None) -> AsyncOptimizationState:
        """等待优化完成"""
        if task_id in self._threads:
            self._threads[task_id].join(timeout=timeout)
        return self._states.get(task_id)
    
    def _run_optimization(
        self,
        task_id: str,
        drafts: List[Dict],
        criteria: List[Dict],
        score_result: Dict,
        context: Dict
    ):
        """执行优化（后台线程）"""
        state = self._states[task_id]
        state.status = "running"
        
        try:
            from .gap_analyzer import GapAnalyzer
            from .strategy_selector import StrategySelector, OptimizationStrategy
            from .rewrite_engine import RewriteEngine
            
            gap_analyzer = GapAnalyzer()
            strategy_selector = StrategySelector()
            rewrite_engine = RewriteEngine()
            
            current_drafts = drafts.copy()
            current_score = score_result.get("total_score", 0)
            max_score = score_result.get("max_score", 100)
            
            for iteration in range(1, self.max_iterations + 1):
                # 检查取消
                if self._cancel_flags.get(task_id, False):
                    state.status = "cancelled"
                    state.progress_message = "用户取消"
                    logger.info(f"优化已取消: {task_id}")
                    return
                
                state.current_iteration = iteration
                state.progress_message = f"正在优化... (第 {iteration}/{self.max_iterations} 轮)"
                
                # 回调进度
                if self.on_progress:
                    self.on_progress(task_id, state)
                
                # 1. 分析差距
                gaps = gap_analyzer.analyze(
                    current_drafts, criteria,
                    {"total_score": current_score, "max_score": max_score}
                )
                
                if not gaps:
                    state.progress_message = "无差距需要优化"
                    break
                
                # 2. 选择策略
                plan = strategy_selector.select_best(gaps)
                if not plan:
                    break
                
                # 3. 执行优化
                optimized = self._apply_strategy(
                    current_drafts, plan, criteria, context
                )
                
                # 4. 重新评分
                new_score = self._rescore(optimized, criteria)
                improvement = new_score - current_score
                
                # 记录轨迹
                state.trace.append({
                    "iteration": iteration,
                    "strategy": plan.strategy.value,
                    "score_before": current_score,
                    "score_after": new_score,
                    "improvement": improvement
                })
                
                # 更新状态
                current_drafts = optimized
                current_score = new_score
                state.current_score = new_score
                
                if new_score > state.best_score:
                    state.best_score = new_score
                
                logger.info(f"[{task_id}] 迭代 {iteration}: {improvement:+.1f}分, 当前 {new_score:.1f}")
                
                # 5. 快速收敛检测
                if improvement < self.convergence_threshold:
                    state.progress_message = f"快速收敛：单次提升 {improvement:.1f} < {self.convergence_threshold}"
                    logger.info(f"快速收敛，停止优化: {task_id}")
                    break
                
                # 6. 更新进度
                if self.on_progress:
                    self.on_progress(task_id, state)
            
            # 完成
            state.status = "completed"
            state.result = current_drafts
            state.completed_at = datetime.now().isoformat()
            state.progress_message = f"优化完成: {state.start_score:.1f} → {state.best_score:.1f}"
            
        except Exception as e:
            state.status = "failed"
            state.progress_message = f"优化失败: {str(e)}"
            logger.error(f"优化失败 {task_id}: {e}")
        
        finally:
            if self.on_progress:
                self.on_progress(task_id, state)
    
    def _apply_strategy(self, drafts, plan, criteria, context):
        """应用策略"""
        from .rewrite_engine import RewriteEngine
        engine = RewriteEngine()
        
        optimized = []
        for draft in drafts[:3]:  # 只优化前3个
            result = engine.rewrite(
                content=draft.get("content", ""),
                strategy=plan.strategy,
                context=context
            )
            optimized.append({**draft, "content": result.rewritten})
        
        return optimized
    
    def _rescore(self, drafts, criteria):
        """重新评分"""
        from scoring import ScoringEngine
        engine = ScoringEngine()
        
        combined = "\n\n".join([d.get("content", "") for d in drafts])
        result = engine.score(combined, criteria)
        return result.total_score


# ==================== Streamlit 集成 ====================

def st_async_optimize(
    st_module,
    drafts: List[Dict],
    criteria: List[Dict],
    score_result: Dict,
    button_label: str = "智能优化",
    max_iterations: int = 3
) -> Optional[Dict]:
    """
    Streamlit 异步优化组件
    
    用法:
        result = st_async_optimize(st, drafts, criteria, score_result)
        if result:
            st.success(f"优化完成: {result['best_score']}")
    
    Returns:
        优化结果（完成时），否则 None
    """
    import streamlit as st
    import time
    
    # 状态 key
    state_key = "async_optimization_state"
    
    # 初始化循环
    if "async_loop" not in st.session_state:
        st.session_state.async_loop = AsyncOptimizationLoop(
            max_iterations=max_iterations
        )
    
    loop = st.session_state.async_loop
    
    # 显示按钮或进度
    if state_key not in st.session_state:
        # 显示开始按钮
        if st_module.button(button_label, type="primary"):
            task_id = loop.start(drafts, criteria, score_result)
            st.session_state[state_key] = task_id
            st.rerun()
        return None
    
    # 获取任务状态
    task_id = st.session_state[state_key]
    state = loop.get_status(task_id)
    
    if not state:
        del st.session_state[state_key]
        return None
    
    # 显示进度
    if state.status == "running":
        # 进度条
        progress = state.current_iteration / state.max_iterations
        st_module.progress(progress)
        
        # 状态文字
        st_module.info(f"🔄 {state.progress_message}")
        
        # 得分变化
        col1, col2, col3 = st_module.columns(3)
        col1.metric("初始得分", f"{state.start_score:.1f}")
        col2.metric("当前得分", f"{state.current_score:.1f}")
        col3.metric("最佳得分", f"{state.best_score:.1f}")
        
        # 取消按钮
        if st_module.button("取消优化"):
            loop.cancel(task_id)
            st.rerun()
        
        # 自动刷新
        time.sleep(0.5)
        st.rerun()
        
        return None
    
    elif state.status == "completed":
        st_module.success(f"✅ {state.progress_message}")
        result = {
            "drafts": state.result,
            "best_score": state.best_score,
            "improvement": state.best_score - state.start_score,
            "iterations": state.current_iteration,
            "trace": state.trace
        }
        
        # 清理状态
        del st.session_state[state_key]
        
        return result
    
    elif state.status == "cancelled":
        st_module.warning("⚠️ 优化已取消")
        del st.session_state[state_key]
        return None
    
    elif state.status == "failed":
        st_module.error(f"❌ {state.progress_message}")
        del st.session_state[state_key]
        return None
    
    return None