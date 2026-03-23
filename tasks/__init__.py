# tasks/__init__.py
"""
后台任务模块

提供四种方案，按需选择：

1. cached_runner.py - 缓存式（推荐 MVP）
   - @st.cache_resource 全局线程池
   - st.empty() 占位符
   - 单机多用户最优

2. lightweight.py - 轻量级
   - session_state 存状态
   - 简单直接

3. background.py - V1 简单版
   - 文件存储
   - 基础功能

4. task_queue_v2.py - V2 完整版
   - SQLite 持久化
   - 优先级队列
   - 需要跨会话恢复时使用
"""

# 缓存式方案（推荐 MVP）
from .cached_runner import (
    get_global_executor,
    CachedTaskRunner,
    TaskInfo,
    st_run_task,
    st_task_progress,
    parse_pdf_handler,
    score_response_handler
)

# 轻量级方案
from .lightweight import (
    LightweightTaskRunner,
    TaskState,
    st_task_component,
    st_progress_placeholder,
    create_parse_handler,
    create_score_handler
)

# V1 简单版
from .background import (
    TaskQueue,
    submit_parse_task,
    submit_score_task,
    st_poll_task,
)

# V2 完整版
from .task_queue_v2 import (
    TaskQueueV2,
    TaskPriority,
    TaskStorage,
    TaskStatus,
    Task,
    init_task_queue,
    get_task_queue
)

from .handlers import (
    register_default_handlers,
    st_submit_task,
    st_task_status_panel
)

__all__ = [
    # 缓存式（推荐）
    'get_global_executor',
    'CachedTaskRunner',
    'TaskInfo',
    'st_run_task',
    'st_task_progress',
    'parse_pdf_handler',
    'score_response_handler',
    
    # 轻量级
    'LightweightTaskRunner',
    'TaskState',
    'st_task_component',
    
    # V1
    'TaskQueue',
    'submit_parse_task',
    'submit_score_task',
    'st_poll_task',
    
    # V2
    'TaskQueueV2',
    'TaskPriority',
    'TaskStorage',
    'TaskStatus',
    'Task',
    'init_task_queue',
    'get_task_queue',
    
    # 处理器
    'register_default_handlers',
    'st_submit_task',
    'st_task_status_panel'
]