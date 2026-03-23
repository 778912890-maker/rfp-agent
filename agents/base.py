# agents/base.py
"""
Agent 基类

定义 Agent 的通用接口和行为
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Dict, Any, List, Optional
from enum import Enum
import logging
import time


class AgentStatus(str, Enum):
    """Agent 状态"""
    IDLE = "idle"
    RUNNING = "running"
    SUCCESS = "success"
    FAILED = "failed"


@dataclass
class AgentResult:
    """
    Agent 执行结果
    
    统一的结果格式，便于编排器处理
    """
    success: bool
    data: Dict[str, Any] = field(default_factory=dict)
    errors: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    logs: List[str] = field(default_factory=list)
    
    # 性能指标
    duration_ms: int = 0
    tokens_used: int = 0
    
    def to_dict(self) -> Dict[str, Any]:
        """转换为字典"""
        return {
            "success": self.success,
            "data": self.data,
            "errors": self.errors,
            "warnings": self.warnings,
            "logs": self.logs,
            "duration_ms": self.duration_ms,
            "tokens_used": self.tokens_used,
        }


class BaseAgent(ABC):
    """
    Agent 基类
    
    所有 Agent 都继承自此类，实现统一的接口
    """
    
    # Agent 元信息（子类必须覆盖）
    name: str = "base_agent"
    description: str = "基础 Agent"
    version: str = "1.0.0"
    
    def __init__(self):
        self.logger = logging.getLogger(f"agent.{self.name}")
        self.status = AgentStatus.IDLE
        self._start_time = None
    
    @abstractmethod
    def process(self, state: Dict[str, Any]) -> AgentResult:
        """
        处理状态，返回结果
        
        子类必须实现此方法
        
        Args:
            state: 当前工作流状态
        
        Returns:
            AgentResult: 执行结果
        """
        pass
    
    def run(self, state: Dict[str, Any]) -> AgentResult:
        """
        执行 Agent（带性能监控）
        
        Args:
            state: 当前工作流状态
        
        Returns:
            AgentResult: 执行结果
        """
        self._start_time = time.time()
        self.status = AgentStatus.RUNNING
        
        self.logger.info(f"🚀 {self.name} 开始执行")
        
        try:
            result = self.process(state)
            self.status = AgentStatus.SUCCESS if result.success else AgentStatus.FAILED
            
            # 计算耗时
            result.duration_ms = int((time.time() - self._start_time) * 1000)
            
            status_emoji = "✅" if result.success else "❌"
            self.logger.info(
                f"{status_emoji} {self.name} 执行完成 "
                f"(耗时: {result.duration_ms}ms, Token: {result.tokens_used})"
            )
            
            return result
            
        except Exception as e:
            self.status = AgentStatus.FAILED
            self.logger.error(f"❌ {self.name} 执行失败: {e}")
            
            return AgentResult(
                success=False,
                errors=[str(e)],
                duration_ms=int((time.time() - self._start_time) * 1000)
            )
    
    def log(self, message: str, level: str = "info"):
        """记录日志"""
        log_func = getattr(self.logger, level, self.logger.info)
        log_func(f"[{self.name}] {message}")
    
    def validate_input(self, state: Dict[str, Any], required_keys: List[str]) -> Optional[List[str]]:
        """
        验证输入状态
        
        Args:
            state: 状态字典
            required_keys: 必需的键列表
        
        Returns:
            缺失的键列表，如果全部存在返回 None
        """
        missing = [key for key in required_keys if key not in state or state[key] is None]
        return missing if missing else None


class AgentChain:
    """
    Agent 链
    
    顺序执行多个 Agent
    """
    
    def __init__(self, agents: List[BaseAgent]):
        self.agents = agents
        self.logger = logging.getLogger("agent.chain")
    
    def run(self, initial_state: Dict[str, Any]) -> Dict[str, Any]:
        """
        顺序执行所有 Agent
        
        Args:
            initial_state: 初始状态
        
        Returns:
            最终状态
        """
        state = initial_state.copy()
        
        for agent in self.agents:
            result = agent.run(state)
            
            if not result.success:
                self.logger.error(f"Agent 链在 {agent.name} 处失败")
                state["error"] = result.errors
                state["failed_agent"] = agent.name
                return state
            
            # 合并结果到状态
            state.update(result.data)
            state.setdefault("logs", []).extend(result.logs)
        
        return state


class AgentParallel:
    """
    Agent 并行执行器
    
    并行执行多个 Agent，适用于无依赖的任务
    """
    
    def __init__(self, agents: List[BaseAgent], max_workers: int = 4):
        self.agents = agents
        self.max_workers = max_workers
        self.logger = logging.getLogger("agent.parallel")
    
    def run(self, state: Dict[str, Any]) -> Dict[str, Any]:
        """
        并行执行所有 Agent
        
        Args:
            state: 当前状态
        
        Returns:
            合并后的状态
        """
        import concurrent.futures
        
        results = {}
        state = state.copy()
        
        with concurrent.futures.ThreadPoolExecutor(max_workers=self.max_workers) as executor:
            # 提交所有任务
            future_to_agent = {
                executor.submit(agent.run, state): agent
                for agent in self.agents
            }
            
            # 收集结果
            for future in concurrent.futures.as_completed(future_to_agent):
                agent = future_to_agent[future]
                try:
                    result = future.result()
                    results[agent.name] = result
                    
                    if not result.success:
                        self.logger.warning(f"Agent {agent.name} 失败: {result.errors}")
                    
                except Exception as e:
                    self.logger.error(f"Agent {agent.name} 异常: {e}")
                    results[agent.name] = AgentResult(success=False, errors=[str(e)])
        
        # 合并结果
        for agent_name, result in results.items():
            if result.success:
                state.update(result.data)
            state.setdefault("agent_results", {})[agent_name] = result.to_dict()
        
        return state