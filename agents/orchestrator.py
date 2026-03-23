# agents/orchestrator.py
"""
Agent 编排器

协调多个 Agent 协作：
- 顺序执行
- 条件分支
- 循环审核
"""

from typing import Dict, Any, List, Optional, Callable
from .base import BaseAgent, AgentResult, AgentChain, AgentParallel
import logging

logger = logging.getLogger("agent.orchestrator")


class AgentOrchestrator:
    """
    Agent 编排器
    
    协调多个 Agent 的工作流程
    
    工作流：
    1. Extractor → 提取需求
    2. Retriever → 检索知识
    3. Generator → 生成应答
    4. Checker → 废标检测
    5. Reviewer → 质量审核（可选，循环最多3次）
    """
    
    def __init__(
        self,
        extractor: Optional[BaseAgent] = None,
        retriever: Optional[BaseAgent] = None,
        generator: Optional[BaseAgent] = None,
        checker: Optional[BaseAgent] = None,
        reviewer: Optional[BaseAgent] = None,
    ):
        from .extractor import ExtractorAgent
        from .retriever import RetrieverAgent
        from .generator import GeneratorAgent
        from .checker import CheckerAgent
        from .reviewer import ReviewerAgent
        
        self.extractor = extractor or ExtractorAgent()
        self.retriever = retriever or RetrieverAgent()
        self.generator = generator or GeneratorAgent()
        self.checker = checker or CheckerAgent()
        self.reviewer = reviewer or ReviewerAgent()
        
        self.logger = logger
    
    def run(
        self,
        state: Dict[str, Any],
        enable_review: bool = False,
        max_review_attempts: int = 3,
        on_progress: Optional[Callable[[str, int, int], None]] = None
    ) -> Dict[str, Any]:
        """
        执行完整工作流
        
        Args:
            state: 初始状态
            enable_review: 是否启用审核循环
            max_review_attempts: 最大审核次数
            on_progress: 进度回调 (stage, current, total)
        
        Returns:
            最终状态
        """
        state = state.copy()
        state.setdefault("logs", [])
        
        total_steps = 5 if enable_review else 4
        current_step = 0
        
        def progress(stage: str):
            nonlocal current_step
            current_step += 1
            self.logger.info(f"[{current_step}/{total_steps}] {stage}")
            state["logs"].append(f"[{current_step}/{total_steps}] {stage}")
            if on_progress:
                on_progress(stage, current_step, total_steps)
        
        # 1. 提取需求
        progress("解析招标文件")
        result = self.extractor.run(state)
        if not result.success:
            state["error"] = result.errors
            state["stage"] = "error"
            return state
        state.update(result.data)
        
        # 2. 检索知识库
        progress("检索知识库")
        result = self.retriever.run(state)
        if not result.success:
            # 检索失败不阻止继续
            state["logs"].append(f"⚠️ 检索警告: {result.errors}")
        state.update(result.data)
        
        # 3. 生成应答
        progress("生成应答内容")
        result = self.generator.run(state)
        if not result.success:
            state["error"] = result.errors
            state["stage"] = "error"
            return state
        state.update(result.data)
        
        # 4. 废标检测
        progress("废标风险检测")
        result = self.checker.run(state)
        state.update(result.data)
        
        # 5. 审核循环（可选）
        if enable_review:
            progress("质量审核")
            
            for attempt in range(1, max_review_attempts + 1):
                state["logs"].append(f"审核第 {attempt} 次")
                
                result = self.reviewer.run(state)
                state.update(result.data)
                state.setdefault("reviews", []).append(result.to_dict())
                
                if result.data.get("review_passed", False):
                    state["logs"].append(f"✅ 审核通过（第 {attempt} 次）")
                    break
                else:
                    state["logs"].append(f"⚠️ 审核未通过，得分: {result.data.get('review_score', 0):.0%}")
                    
                    if attempt < max_review_attempts:
                        # 重新生成（这里简化处理，实际可以优化）
                        state["logs"].append("重新生成...")
                        gen_result = self.generator.run(state)
                        if gen_result.success:
                            state["drafts"] = gen_result.data.get("drafts", state["drafts"])
            
            if not state.get("review_passed"):
                state["needs_manual_review"] = True
                state["logs"].append("❌ 多次审核未通过，需要人工复核")
        
        state["stage"] = "finalize"
        state["logs"].append("✅ 工作流完成")
        
        return state
    
    def run_disqualification_check(self, state: Dict[str, Any]) -> Dict[str, Any]:
        """
        只执行废标检测（快速）
        
        用于快速检查，不生成完整应答
        """
        state = state.copy()
        
        # 解析文档
        result = self.extractor.run(state)
        if not result.success:
            state["error"] = result.errors
            return state
        state.update(result.data)
        
        # 废标检测
        result = self.checker.run(state)
        state.update(result.data)
        state["stage"] = "disqualification_check"
        
        return state


class WorkflowBuilder:
    """
    工作流构建器
    
    用于自定义工作流
    """
    
    def __init__(self):
        self.agents: List[BaseAgent] = []
        self.conditions: List[Callable] = []
    
    def add(self, agent: BaseAgent, condition: Optional[Callable] = None) -> "WorkflowBuilder":
        """添加 Agent"""
        self.agents.append(agent)
        self.conditions.append(condition)
        return self
    
    def build(self) -> AgentChain:
        """构建工作流"""
        return AgentChain(self.agents)
    
    def build_parallel(self, max_workers: int = 4) -> AgentParallel:
        """构建并行工作流"""
        return AgentParallel(self.agents, max_workers)


# 预设工作流
def create_standard_workflow(
    model: str = "deepseek-chat",
    enable_review: bool = False
) -> AgentOrchestrator:
    """创建标准工作流"""
    from .extractor import ExtractorAgent
    from .retriever import RetrieverAgent
    from .generator import GeneratorAgent
    from .checker import CheckerAgent
    from .reviewer import ReviewerAgent
    
    return AgentOrchestrator(
        extractor=ExtractorAgent(),
        retriever=RetrieverAgent(),
        generator=GeneratorAgent(model=model),
        checker=CheckerAgent(),
        reviewer=ReviewerAgent() if enable_review else None,
    )


def create_quick_workflow() -> AgentOrchestrator:
    """创建快速工作流（只做废标检测）"""
    from .extractor import ExtractorAgent
    from .checker import QuickChecker
    
    return AgentOrchestrator(
        extractor=ExtractorAgent(),
        checker=QuickChecker(),
    )