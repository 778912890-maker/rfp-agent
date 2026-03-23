# agent/agents/scoring_agent.py
"""
评分 Agent：预测得分，分析差距

职责：
- 得分预测
- 扣分风险检测
- 差距分析
"""

from typing import Dict, List
from .base_agent import BaseAgent, AgentContext, AgentResult, AgentStatus


class ScoringAgent(BaseAgent):
    """
    评分 Agent
    
    输入：应答草稿 + 评分标准
    输出：得分预测 + 风险报告
    """
    
    name = "scoring"
    description = "预测得分，检测风险，分析差距"
    
    def run(self, context: AgentContext) -> AgentResult:
        """执行评分"""
        actions = {
            "predict_score": self._action_predict_score,
            "parse_criteria": self._action_parse_criteria,
            "detect_risks": self._action_detect_risks,
            "analyze_gaps": self._action_analyze_gaps,
        }
        
        current_step = self._get_current_step(context)
        action = current_step.get("action", "predict_score")
        handler = actions.get(action, self._action_predict_score)
        
        return handler(context)
    
    def _get_current_step(self, context: AgentContext) -> Dict:
        """获取当前步骤"""
        for step in context.plan:
            if step.get("agent") == self.name and step.get("status") == "pending":
                return step
        return {}
    
    def _action_predict_score(self, context: AgentContext) -> AgentResult:
        """预测得分"""
        from scoring import ScoringEngine, ScoringContext
        
        if not context.drafts and not context.scoring_criteria:
            return AgentResult(
                agent_name=self.name,
                status=AgentStatus.FAILED,
                message="缺少草稿或评分标准"
            )
        
        engine = ScoringEngine()
        
        # 构建评分上下文
        score_context = ScoringContext(
            quote_price=context.metadata.get("quote_price"),
            budget_limit=context.metadata.get("budget_limit"),
            lowest_price=context.metadata.get("lowest_price"),
            project_name=context.tender_info.get("project_name")
        )
        
        # 合并草稿内容
        combined_content = "\n\n".join([
            f"## {d.get('title', '')}\n{d.get('content', '')}"
            for d in context.drafts
        ])
        
        # 执行评分
        result = engine.score(
            response_content=combined_content,
            criteria=context.scoring_criteria,
            context=score_context
        )
        
        context.score_result = {
            "total_score": result.total_score,
            "max_score": result.max_score,
            "percentage": result.percentage,
            "confidence": result.confidence,
            "score_range": result.score_range,
            "deduction_risks": [
                {
                    "name": r.name,
                    "severity": r.severity.value,
                    "deduction": r.deduction,
                    "action": r.action
                }
                for r in result.deduction_risks
            ],
            "priority_actions": result.priority_actions
        }
        
        # 生成报告
        report = engine.generate_report(result, context.tender_info.get("project_name"))
        
        return AgentResult(
            agent_name=self.name,
            status=AgentStatus.COMPLETED,
            output=context.score_result,
            message=f"预测得分：{result.total_score}/{result.max_score} ({result.percentage}%)",
            metrics={
                "total_score": result.total_score,
                "max_score": result.max_score,
                "percentage": result.percentage,
                "risks_count": len(result.deduction_risks)
            }
        )
    
    def _action_parse_criteria(self, context: AgentContext) -> AgentResult:
        """解析评分标准"""
        if context.scoring_criteria:
            return AgentResult(
                agent_name=self.name,
                status=AgentStatus.COMPLETED,
                output=context.scoring_criteria,
                message=f"已解析 {len(context.scoring_criteria)} 条评分标准"
            )
        
        # 需要先解析文件
        if context.file_path:
            from parser.tender_parser import TenderParserV2
            
            parser = TenderParserV2()
            analysis = parser.parse(context.file_path)
            
            context.scoring_criteria = [
                {
                    "id": f"crit_{i}",
                    "category": c.category,
                    "item": c.item,
                    "max_score": c.max_score,
                    "description": c.description
                }
                for i, c in enumerate(analysis.scoring_criteria)
            ]
            
            return AgentResult(
                agent_name=self.name,
                status=AgentStatus.COMPLETED,
                output=context.scoring_criteria,
                message=f"解析完成：{len(context.scoring_criteria)} 条评分标准"
            )
        
        return AgentResult(
            agent_name=self.name,
            status=AgentStatus.FAILED,
            message="缺少评分标准数据"
        )
    
    def _action_detect_risks(self, context: AgentContext) -> AgentResult:
        """检测扣分风险"""
        from scoring import ScoringEngine, ScoringContext
        
        engine = ScoringEngine()
        
        # 合并内容
        content = "\n\n".join([d.get("content", "") for d in context.drafts])
        
        # 检测风险
        risks = engine.detect_deductions(content)
        
        context.score_result["detected_risks"] = [
            {
                "name": r.name,
                "severity": r.severity.value,
                "deduction": r.deduction,
                "action": r.action,
                "matched_text": r.matched_text
            }
            for r in risks
        ]
        
        critical = sum(1 for r in risks if r.severity.value == "critical")
        high = sum(1 for r in risks if r.severity.value == "high")
        
        return AgentResult(
            agent_name=self.name,
            status=AgentStatus.COMPLETED,
            output=context.score_result.get("detected_risks", []),
            message=f"检测到 {len(risks)} 个风险点（{critical}严重，{high}高）",
            metrics={
                "total_risks": len(risks),
                "critical": critical,
                "high": high
            }
        )
    
    def _action_analyze_gaps(self, context: AgentContext) -> AgentResult:
        """差距分析"""
        gaps = []
        
        # 分析每个评分项的差距
        for criteria in context.scoring_criteria:
            item = criteria.get("item", "")
            max_score = criteria.get("max_score", 0)
            
            # 查找对应的草稿
            matching_draft = None
            for draft in context.drafts:
                if item in draft.get("title", "") or draft.get("title", "") in item:
                    matching_draft = draft
                    break
            
            if not matching_draft:
                gaps.append({
                    "item": item,
                    "max_score": max_score,
                    "current_score": 0,
                    "gap": max_score,
                    "issue": "缺少应答内容",
                    "suggestion": "需要补充该评分项的应答"
                })
            else:
                # 简单估算
                content_length = len(matching_draft.get("content", ""))
                estimated_score = min(max_score, max_score * content_length / 500)
                gap = max_score - estimated_score
                
                if gap > max_score * 0.3:
                    gaps.append({
                        "item": item,
                        "max_score": max_score,
                        "current_score": round(estimated_score, 1),
                        "gap": round(gap, 1),
                        "issue": "内容不够充实",
                        "suggestion": "建议补充更多细节"
                    })
        
        context.metadata["gaps"] = gaps
        
        return AgentResult(
            agent_name=self.name,
            status=AgentStatus.COMPLETED,
            output=gaps,
            message=f"发现 {len(gaps)} 个差距项需要改进",
            metrics={"gaps_count": len(gaps)}
        )