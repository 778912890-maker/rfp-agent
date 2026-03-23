# agent/agents/base_agent.py
"""
Agent 基类

所有 Agent 继承此类，统一接口
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Dict, Any, Optional, List
from enum import Enum
from datetime import datetime
import logging

logger = logging.getLogger(__name__)


class AgentStatus(str, Enum):
    """Agent 执行状态"""
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    SKIPPED = "skipped"


@dataclass
class AgentContext:
    """
    Agent 上下文（跨 Agent 共享状态）
    
    类似于 LangGraph 的 State，在 Pipeline 中传递
    """
    # 输入
    user_request: str = ""
    file_path: Optional[str] = None
    company_id: str = "default"
    
    # 解析结果
    tender_info: Dict = field(default_factory=dict)
    scoring_criteria: List[Dict] = field(default_factory=list)
    
    # 知识库检索
    relevant_cases: List[Dict] = field(default_factory=list)
    
    # 生成结果
    drafts: List[Dict] = field(default_factory=list)
    
    # 审核结果
    reviews: List[Dict] = field(default_factory=list)
    
    # 评分结果
    score_result: Dict = field(default_factory=dict)
    
    # 优化结果
    optimized_drafts: List[Dict] = field(default_factory=list)
    
    # 执行计划
    plan: List[Dict] = field(default_factory=list)
    
    # 元数据
    metadata: Dict = field(default_factory=dict)
    errors: List[str] = field(default_factory=list)
    
    # 配置
    config: Dict = field(default_factory=dict)
    
    def set(self, key: str, value: Any):
        """设置值"""
        setattr(self, key, value)
    
    def get(self, key: str, default: Any = None) -> Any:
        """获取值"""
        return getattr(self, key, default)
    
    def add_error(self, error: str):
        """添加错误"""
        self.errors.append(error)
        logger.error(f"[Context] {error}")


@dataclass
class AgentResult:
    """
    Agent 执行结果
    """
    agent_name: str
    status: AgentStatus
    output: Any = None
    message: str = ""
    errors: List[str] = field(default_factory=list)
    metrics: Dict = field(default_factory=dict)
    started_at: Optional[str] = None
    completed_at: Optional[str] = None
    duration_ms: int = 0
    
    def to_dict(self) -> Dict:
        return {
            "agent_name": self.agent_name,
            "status": self.status.value,
            "message": self.message,
            "errors": self.errors,
            "metrics": self.metrics,
            "duration_ms": self.duration_ms
        }


class BaseAgent(ABC):
    """
    Agent 基类
    
    所有 Agent 必须实现 run() 方法
    """
    
    name: str = "base_agent"
    description: str = "Base Agent"
    
    def __init__(self, config: Dict = None):
        self.config = config or {}
        self._start_time: Optional[datetime] = None
    
    def execute(self, context: AgentContext) -> AgentResult:
        """
        执行 Agent（包装 run，添加日志和计时）
        
        Args:
            context: 共享上下文
        
        Returns:
            AgentResult: 执行结果
        """
        self._start_time = datetime.now()
        logger.info(f"[{self.name}] 开始执行")
        
        try:
            # 检查是否应该跳过
            if self.should_skip(context):
                logger.info(f"[{self.name}] 跳过执行")
                return AgentResult(
                    agent_name=self.name,
                    status=AgentStatus.SKIPPED,
                    message="条件不满足，跳过执行"
                )
            
            # 执行
            result = self.run(context)
            
            # 如果 run 没有返回 AgentResult，包装一下
            if not isinstance(result, AgentResult):
                result = AgentResult(
                    agent_name=self.name,
                    status=AgentStatus.COMPLETED,
                    output=result,
                    message=f"{self.name} 执行完成"
                )
            
            # 计算耗时
            result.duration_ms = self._calc_duration()
            result.started_at = self._start_time.isoformat()
            result.completed_at = datetime.now().isoformat()
            
            logger.info(f"[{self.name}] 执行完成，耗时 {result.duration_ms}ms")
            
            return result
            
        except Exception as e:
            logger.error(f"[{self.name}] 执行失败: {e}")
            context.add_error(f"[{self.name}] {str(e)}")
            
            return AgentResult(
                agent_name=self.name,
                status=AgentStatus.FAILED,
                message=str(e),
                errors=[str(e)],
                duration_ms=self._calc_duration()
            )
    
    @abstractmethod
    def run(self, context: AgentContext) -> AgentResult:
        """
        执行 Agent 核心逻辑（子类实现）
        
        Args:
            context: 共享上下文
        
        Returns:
            AgentResult: 执行结果
        """
        pass
    
    def should_skip(self, context: AgentContext) -> bool:
        """
        是否跳过执行（子类可重写）
        
        Args:
            context: 共享上下文
        
        Returns:
            True 表示跳过
        """
        return False
    
    def _calc_duration(self) -> int:
        """计算耗时（毫秒）"""
        if self._start_time:
            return int((datetime.now() - self._start_time).total_seconds() * 1000)
        return 0
    
    def __repr__(self) -> str:
        return f"<{self.__class__.__name__}: {self.name}>"