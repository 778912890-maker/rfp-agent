# agent/agents/pipeline.py
"""
Agent Pipeline：编排多个 Agent 的执行

职责：
- 按计划调度 Agent
- 管理执行顺序
- 处理并行执行
- 汇总结果
"""

import logging
from typing import Dict, List, Optional, Callable
from dataclasses import dataclass, field
from concurrent.futures import ThreadPoolExecutor, as_completed

from .base_agent import BaseAgent, AgentContext, AgentResult, AgentStatus

logger = logging.getLogger(__name__)


@dataclass
class PipelineResult:
    """Pipeline 执行结果"""
    success: bool
    message: str
    context: AgentContext
    agent_results: List[AgentResult] = field(default_factory=list)
    total_duration_ms: int = 0
    
    def to_dict(self) -> Dict:
        return {
            "success": self.success,
            "message": self.message,
            "total_duration_ms": self.total_duration_ms,
            "agent_results": [r.to_dict() for r in self.agent_results],
            "context": {
                "tender_info": self.context.tender_info,
                "drafts_count": len(self.context.drafts),
                "score_result": self.context.score_result,
                "errors": self.context.errors
            }
        }


class AgentPipeline:
    """
    Agent Pipeline
    
    编排多个 Agent 的执行流程
    """
    
    def __init__(
        self,
        agents: Dict[str, BaseAgent] = None,
        max_parallel: int = 2
    ):
        """
        初始化 Pipeline
        
        Args:
            agents: Agent 字典 {name: agent_instance}
            max_parallel: 最大并行数
        """
        self.agents = agents or {}
        self.max_parallel = max_parallel
    
    def register(self, agent: BaseAgent):
        """注册 Agent"""
        self.agents[agent.name] = agent
        logger.info(f"注册 Agent: {agent.name}")
    
    def run(
        self,
        context: AgentContext,
        on_progress: Callable = None
    ) -> PipelineResult:
        """
        执行 Pipeline
        
        Args:
            context: 共享上下文
            on_progress: 进度回调 fn(step, result)
        
        Returns:
            PipelineResult: 执行结果
        """
        import time
        start_time = time.time()
        
        logger.info("Pipeline 开始执行")
        
        results: List[AgentResult] = []
        
        try:
            # 获取执行计划
            plan = context.plan
            
            if not plan:
                # 默认流程
                plan = self._default_plan()
                context.plan = plan
            
            # 执行每个步骤
            for step in plan:
                # 检查依赖
                if not self._check_dependencies(step, results):
                    logger.warning(f"步骤 {step['step']} 依赖未满足，跳过")
                    continue
                
                # 获取 Agent
                agent_name = step.get("agent")
                agent = self.agents.get(agent_name)
                
                if not agent:
                    logger.warning(f"Agent {agent_name} 未注册，跳过")
                    continue
                
                # 执行
                logger.info(f"执行步骤: {step['step']} (Agent: {agent_name})")
                
                result = agent.execute(context)
                results.append(result)
                
                # 更新步骤状态
                step["status"] = result.status.value
                
                # 进度回调
                if on_progress:
                    on_progress(step, result)
                
                # 检查是否需要停止
                if result.status == AgentStatus.FAILED and step.get("required", False):
                    logger.error(f"必需步骤 {step['step']} 失败，停止执行")
                    break
            
            # 汇总结果
            success = all(
                r.status in [AgentStatus.COMPLETED, AgentStatus.SKIPPED]
                for r in results
            ) or len(results) > 0
            
            message = self._generate_message(results, success)
            
            duration_ms = int((time.time() - start_time) * 1000)
            
            return PipelineResult(
                success=success,
                message=message,
                context=context,
                agent_results=results,
                total_duration_ms=duration_ms
            )
            
        except Exception as e:
            logger.error(f"Pipeline 执行失败: {e}")
            context.add_error(str(e))
            
            return PipelineResult(
                success=False,
                message=f"执行失败: {str(e)}",
                context=context,
                agent_results=results
            )
    
    def run_parallel(
        self,
        context: AgentContext,
        steps: List[Dict],
        on_progress: Callable = None
    ) -> List[AgentResult]:
        """
        并行执行多个步骤
        
        Args:
            context: 共享上下文
            steps: 要并行执行的步骤列表
            on_progress: 进度回调
        
        Returns:
            Agent 结果列表
        """
        results = []
        
        with ThreadPoolExecutor(max_workers=self.max_parallel) as executor:
            futures = {}
            
            for step in steps:
                agent_name = step.get("agent")
                agent = self.agents.get(agent_name)
                
                if agent:
                    future = executor.submit(agent.execute, context)
                    futures[future] = step
            
            for future in as_completed(futures):
                step = futures[future]
                try:
                    result = future.result()
                    results.append(result)
                    
                    if on_progress:
                        on_progress(step, result)
                        
                except Exception as e:
                    logger.error(f"并行执行失败: {step['step']} - {e}")
                    results.append(AgentResult(
                        agent_name=step.get("agent", "unknown"),
                        status=AgentStatus.FAILED,
                        message=str(e)
                    ))
        
        return results
    
    def _default_plan(self) -> List[Dict]:
        """默认执行计划"""
        return [
            {"step": "plan", "agent": "planner", "action": "plan", "required": True},
            {"step": "parse", "agent": "generator", "action": "parse_tender", "required": True},
            {"step": "retrieve", "agent": "generator", "action": "retrieve_knowledge", "required": True},
            {"step": "generate", "agent": "generator", "action": "generate_draft", "required": True},
            {"step": "review", "agent": "reviewer", "action": "review_draft", "required": False},
            {"step": "score", "agent": "scoring", "action": "predict_score", "required": False},
        ]
    
    def _check_dependencies(self, step: Dict, results: List[AgentResult]) -> bool:
        """检查步骤依赖"""
        dependencies = step.get("dependencies", [])
        
        if not dependencies:
            return True
        
        completed_steps = {
            r.agent_name 
            for r in results 
            if r.status == AgentStatus.COMPLETED
        }
        
        return all(dep in completed_steps for dep in dependencies)
    
    def _generate_message(self, results: List[AgentResult], success: bool) -> str:
        """生成汇总消息"""
        if success:
            completed = sum(1 for r in results if r.status == AgentStatus.COMPLETED)
            return f"执行完成：{completed}/{len(results)} 步骤成功"
        else:
            failed = [r for r in results if r.status == AgentStatus.FAILED]
            if failed:
                return f"执行失败：{failed[0].message}"
            return "执行失败"


# ==================== 便捷函数 ====================

def create_default_pipeline() -> AgentPipeline:
    """创建默认 Pipeline（包含所有 Agent）"""
    from .planner_agent import PlannerAgent
    from .generator_agent import GeneratorAgent
    from .reviewer_agent import ReviewerAgent
    from .scoring_agent import ScoringAgent
    from .optimizer_agent import OptimizerAgent
    
    pipeline = AgentPipeline()
    
    pipeline.register(PlannerAgent())
    pipeline.register(GeneratorAgent())
    pipeline.register(ReviewerAgent())
    pipeline.register(ScoringAgent())
    pipeline.register(OptimizerAgent())
    
    return pipeline


def run_rfp_pipeline(
    user_request: str,
    file_path: str = None,
    company_id: str = "default",
    config: Dict = None
) -> PipelineResult:
    """
    一键运行 RFP Pipeline
    
    Args:
        user_request: 用户请求
        file_path: 招标文件路径
        company_id: 公司ID
        config: 配置
    
    Returns:
        PipelineResult
    """
    pipeline = create_default_pipeline()
    
    context = AgentContext(
        user_request=user_request,
        file_path=file_path,
        company_id=company_id,
        config=config or {}
    )
    
    return pipeline.run(context)