# agent/agents/reviewer_agent.py
"""
审核 Agent：审核应答质量

职责：
- 内容审核
- 风险识别
- 合规检查
"""

from typing import Dict, List
from .base_agent import BaseAgent, AgentContext, AgentResult, AgentStatus


class ReviewerAgent(BaseAgent):
    """
    审核 Agent
    
    输入：应答草稿
    输出：审核意见
    """
    
    name = "reviewer"
    description = "审核应答内容，识别风险"
    
    def should_skip(self, context: AgentContext) -> bool:
        """如果没有草稿，跳过"""
        return not context.drafts and "review" not in context.user_request.lower()
    
    def run(self, context: AgentContext) -> AgentResult:
        """执行审核"""
        actions = {
            "review_draft": self._action_review_draft,
            "review_content": self._action_review_content,
            "parse_content": self._action_parse_content,
        }
        
        current_step = self._get_current_step(context)
        action = current_step.get("action", "review_draft")
        handler = actions.get(action, self._action_review_draft)
        
        return handler(context)
    
    def _get_current_step(self, context: AgentContext) -> Dict:
        """获取当前步骤"""
        for step in context.plan:
            if step.get("agent") == self.name and step.get("status") == "pending":
                return step
        return {}
    
    def _action_review_draft(self, context: AgentContext) -> AgentResult:
        """审核草稿"""
        from tools import registry
        
        if not context.drafts:
            return AgentResult(
                agent_name=self.name,
                status=AgentStatus.FAILED,
                message="没有草稿需要审核"
            )
        
        reviews = []
        
        # 只审核前几个（节省成本）
        max_reviews = min(3, len(context.drafts))
        
        for i in range(max_reviews):
            draft = context.drafts[i]
            
            result = registry.execute("llm_review", {
                "content": draft.get("content", ""),
                "context": f"评分项: {draft.get('title', '')}, 分值: {draft.get('max_score', 0)}分"
            })
            
            if result.is_success:
                reviews.append({
                    "title": draft.get("title", ""),
                    "review": result.data.get("review", ""),
                    "model": result.data.get("model", "deepseek-reasoner")
                })
            else:
                reviews.append({
                    "title": draft.get("title", ""),
                    "review": f"审核失败: {result.error}",
                    "model": "error"
                })
        
        context.reviews = reviews
        
        # 统计问题
        issues_count = sum(1 for r in reviews if "问题" in r.get("review", ""))
        
        return AgentResult(
            agent_name=self.name,
            status=AgentStatus.COMPLETED,
            output=reviews,
            message=f"审核完成：{len(reviews)}项，发现 {issues_count} 个潜在问题",
            metrics={
                "reviews_count": len(reviews),
                "issues_count": issues_count
            }
        )
    
    def _action_review_content(self, context: AgentContext) -> AgentResult:
        """审核用户内容"""
        from tools import registry
        
        # 获取要审核的内容
        content = context.user_request
        
        if context.file_path:
            with open(context.file_path, 'r', encoding='utf-8') as f:
                content = f.read()
        
        result = registry.execute("llm_review", {
            "content": content,
            "context": "用户提交的投标应答内容"
        })
        
        if result.is_success:
            review = result.data.get("review", "")
            context.reviews = [{"title": "内容审核", "review": review}]
            
            return AgentResult(
                agent_name=self.name,
                status=AgentStatus.COMPLETED,
                output=context.reviews,
                message="审核完成"
            )
        else:
            return AgentResult(
                agent_name=self.name,
                status=AgentStatus.FAILED,
                message=f"审核失败: {result.error}"
            )
    
    def _action_parse_content(self, context: AgentContext) -> AgentResult:
        """解析内容（预处理）"""
        # 简单实现，实际可以更复杂
        return AgentResult(
            agent_name=self.name,
            status=AgentStatus.COMPLETED,
            message="内容解析完成"
        )
    
    def _extract_issues(self, review_text: str) -> List[Dict]:
        """从审核文本中提取问题"""
        import re
        
        issues = []
        
        # 尝试匹配编号问题
        pattern = r'(\d+)\.\s*([^\n]+)'
        matches = re.findall(pattern, review_text)
        
        for num, desc in matches:
            severity = "medium"
            if "严重" in desc or "废标" in desc:
                severity = "critical"
            elif "风险" in desc or "问题" in desc:
                severity = "high"
            
            issues.append({
                "id": int(num),
                "description": desc.strip(),
                "severity": severity
            })
        
        return issues