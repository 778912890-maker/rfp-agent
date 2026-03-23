# agent/agents/planner_agent.py
"""
规划 Agent：分析任务，制定执行计划

职责：
- 分析用户请求
- 确定需要执行哪些步骤
- 生成执行计划
"""

from typing import Dict, List
from .base_agent import BaseAgent, AgentContext, AgentResult, AgentStatus


class PlannerAgent(BaseAgent):
    """
    规划 Agent
    
    输入：用户请求 + 文件信息
    输出：执行计划
    """
    
    name = "planner"
    description = "分析任务，制定执行计划"
    
    def run(self, context: AgentContext) -> AgentResult:
        """执行规划"""
        # 1. 分析请求类型
        request_type = self._classify_request(context.user_request)
        
        # 2. 确定需要的步骤
        steps = self._plan_steps(request_type, context)
        
        # 3. 生成计划
        plan = self._create_plan(steps, request_type)
        
        # 4. 更新上下文
        context.plan = plan
        context.metadata["request_type"] = request_type
        
        return AgentResult(
            agent_name=self.name,
            status=AgentStatus.COMPLETED,
            output=plan,
            message=f"已制定执行计划：{len(steps)} 个步骤",
            metrics={
                "request_type": request_type,
                "steps_count": len(steps)
            }
        )
    
    def _classify_request(self, request: str) -> str:
        """分类请求类型"""
        request_lower = request.lower() if request else ""
        
        # 关键词匹配
        if any(kw in request_lower for kw in ["生成", "应答", "草稿", "处理"]):
            return "generate_draft"
        
        elif any(kw in request_lower for kw in ["评分", "得分", "预测"]):
            return "score_prediction"
        
        elif any(kw in request_lower for kw in ["审核", "检查", "风险"]):
            return "review_draft"
        
        elif any(kw in request_lower for kw in ["优化", "改进", "提升"]):
            return "optimize_draft"
        
        elif any(kw in request_lower for kw in ["案例", "经验", "做过"]):
            return "search_knowledge"
        
        else:
            return "general"
    
    def _plan_steps(self, request_type: str, context: AgentContext) -> List[Dict]:
        """规划步骤"""
        # 步骤模板
        step_templates = {
            "generate_draft": [
                {"step": "parse", "agent": "generator", "action": "parse_tender", "required": True},
                {"step": "retrieve", "agent": "generator", "action": "retrieve_knowledge", "required": True},
                {"step": "generate", "agent": "generator", "action": "generate_draft", "required": True},
                {"step": "review", "agent": "reviewer", "action": "review_draft", "required": False},
                {"step": "score", "agent": "scoring", "action": "predict_score", "required": False},
            ],
            "score_prediction": [
                {"step": "parse", "agent": "scoring", "action": "parse_criteria", "required": True},
                {"step": "score", "agent": "scoring", "action": "predict_score", "required": True},
            ],
            "review_draft": [
                {"step": "parse", "agent": "reviewer", "action": "parse_content", "required": True},
                {"step": "review", "agent": "reviewer", "action": "review_content", "required": True},
                {"step": "detect", "agent": "scoring", "action": "detect_risks", "required": False},
            ],
            "optimize_draft": [
                {"step": "analyze", "agent": "scoring", "action": "analyze_gaps", "required": True},
                {"step": "optimize", "agent": "optimizer", "action": "optimize_content", "required": True},
            ],
            "search_knowledge": [
                {"step": "search", "agent": "generator", "action": "search_knowledge", "required": True},
            ],
        }
        
        steps = step_templates.get(request_type, [
            {"step": "default", "agent": "planner", "action": "default_action", "required": True}
        ])
        
        # 根据配置过滤
        if not context.config.get("enable_review", False):
            steps = [s for s in steps if s["step"] != "review"]
        
        return steps
    
    def _create_plan(self, steps: List[Dict], request_type: str) -> List[Dict]:
        """创建完整计划"""
        plan = []
        
        for i, step in enumerate(steps):
            plan.append({
                "order": i + 1,
                "step": step["step"],
                "agent": step["agent"],
                "action": step["action"],
                "required": step.get("required", True),
                "status": "pending",
                "dependencies": [steps[j]["step"] for j in range(i) if steps[j].get("required", True)] if i > 0 else []
            })
        
        return plan