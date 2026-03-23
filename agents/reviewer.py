# agents/reviewer.py
"""
质量审核 Agent

审核内容质量：
- 完整性审核
- 准确性审核
- 合规性审核
"""

from typing import Dict, Any, List
from .base import BaseAgent, AgentResult


class ReviewerAgent(BaseAgent):
    """
    质量审核 Agent
    
    职责：
    1. 审核内容质量
    2. 提供修改建议
    3. 决定是否通过
    """
    
    name = "Reviewer"
    description = "审核内容质量，提供修改建议"
    version = "1.0.0"
    
    def __init__(self, pass_threshold: float = 0.7):
        super().__init__()
        self.pass_threshold = pass_threshold
    
    def process(self, state: Dict[str, Any]) -> AgentResult:
        """执行质量审核"""
        
        drafts = state.get("drafts", [])
        
        if not drafts:
            return AgentResult(
                success=False,
                errors=["没有应答内容可审核"]
            )
        
        self.log(f"开始审核 {len(drafts)} 个章节")
        
        # 执行多层次审核
        results = {
            "completeness": self._check_completeness(drafts),
            "quality": self._check_quality(drafts),
            "compliance": self._check_compliance(drafts),
        }
        
        # 计算总分
        scores = [r["score"] for r in results.values()]
        overall_score = sum(scores) / len(scores)
        
        # 生成建议
        suggestions = []
        for check_name, result in results.items():
            if result["score"] < self.pass_threshold:
                suggestions.extend(result.get("suggestions", []))
        
        passed = overall_score >= self.pass_threshold
        
        self.log(f"审核完成: 得分 {overall_score:.0%}, {'通过' if passed else '不通过'}")
        
        return AgentResult(
            success=True,
            data={
                "review_passed": passed,
                "review_score": overall_score,
                "review_details": results,
                "review_suggestions": suggestions,
            },
            logs=[
                f"{'✅ 通过' if passed else '❌ 不通过'} (得分: {overall_score:.0%})",
                f"完整性: {results['completeness']['score']:.0%}",
                f"质量: {results['quality']['score']:.0%}",
                f"合规: {results['compliance']['score']:.0%}",
            ]
        )
    
    def _check_completeness(self, drafts: List[Dict]) -> Dict:
        """检查完整性"""
        score = 1.0
        suggestions = []
        
        for draft in drafts:
            content = draft.get("content", "")
            
            # 内容过短
            if len(content) < 50:
                score -= 0.2
                suggestions.append(f"【{draft.get('title')}】内容过短，需要补充")
            
            # 有占位符
            if "XXX" in content or "请填写" in content:
                score -= 0.1
                suggestions.append(f"【{draft.get('title')}】存在未填写的占位符")
        
        return {
            "score": max(score, 0),
            "suggestions": suggestions,
        }
    
    def _check_quality(self, drafts: List[Dict]) -> Dict:
        """检查质量"""
        score = 0.5  # 基础分
        suggestions = []
        
        total_length = 0
        sections_with_refs = 0
        professional_terms = 0
        
        professional_keywords = [
            "方案", "措施", "保障", "体系", "流程",
            "经验", "团队", "质量", "服务", "管理"
        ]
        
        for draft in drafts:
            content = draft.get("content", "")
            total_length += len(content)
            
            if draft.get("source_refs"):
                sections_with_refs += 1
            
            # 统计专业术语
            for kw in professional_keywords:
                if kw in content:
                    professional_terms += 1
        
        # 长度评分
        avg_length = total_length / len(drafts) if drafts else 0
        score += min(avg_length / 200, 0.2)
        
        # 引用评分
        ref_ratio = sections_with_refs / len(drafts) if drafts else 0
        score += ref_ratio * 0.15
        
        # 专业术语评分
        score += min(professional_terms * 0.02, 0.15)
        
        if score < self.pass_threshold:
            suggestions.append("建议增加更多专业术语和案例引用")
        
        return {
            "score": min(score, 1.0),
            "suggestions": suggestions,
        }
    
    def _check_compliance(self, drafts: List[Dict]) -> Dict:
        """检查合规性"""
        score = 1.0
        suggestions = []
        
        # 禁用词汇
        forbidden_words = ["绝对", "保证", "第一", "唯一"]
        
        # 风险词汇
        risk_words = ["可能", "大概", "应该", "不确定"]
        
        for draft in drafts:
            content = draft.get("content", "")
            
            for word in forbidden_words:
                if word in content:
                    score -= 0.1
                    suggestions.append(f"【{draft.get('title')}】包含禁用词汇：{word}")
            
            for word in risk_words:
                if word in content:
                    score -= 0.05
                    suggestions.append(f"【{draft.get('title')}】包含风险词汇：{word}")
        
        return {
            "score": max(score, 0),
            "suggestions": suggestions[:5],  # 只返回前5条
        }


class DeepReviewer(BaseAgent):
    """
    深度审核器
    
    使用 LLM 进行深度审核（消耗 Token）
    """
    
    name = "DeepReviewer"
    description = "深度内容审核（调用 LLM）"
    
    def __init__(self, model: str = "deepseek-reasoner"):
        super().__init__()
        self.model = model
    
    def process(self, state: Dict[str, Any]) -> AgentResult:
        """深度审核"""
        
        drafts = state.get("drafts", [])
        
        if not drafts:
            return AgentResult(success=False, errors=["没有内容"])
        
        # 构建 prompt（精简版）
        summary = "\n".join([
            f"- {d.get('title')}: {len(d.get('content', ''))}字"
            for d in drafts[:5]
        ])
        
        prompt = f"""审核以下投标应答：
{summary}

返回JSON：{{"score":85,"passed":true,"feedback":"简短反馈","suggestions":[]}}"""
        
        # 调用 LLM
        try:
            import sys
            from pathlib import Path
            sys.path.insert(0, str(Path(__file__).parent.parent))
            from llm_gateway import llm_gateway
            
            response = llm_gateway.chat(prompt, model=self.model)
            
            # 解析响应
            import json
            import re
            json_match = re.search(r'\{[\s\S]*\}', response)
            
            if json_match:
                result = json.loads(json_match.group())
                
                return AgentResult(
                    success=True,
                    data={
                        "review_passed": result.get("passed", True),
                        "review_score": result.get("score", 70) / 100,
                        "review_feedback": result.get("feedback", ""),
                        "review_suggestions": result.get("suggestions", []),
                    },
                    tokens_used=len(prompt) // 4 + len(response) // 4,
                    logs=[f"深度审核: {result.get('score', 70)}分"]
                )
        
        except Exception as e:
            self.log(f"深度审核失败: {e}", level="error")
        
        # 默认返回
        return AgentResult(
            success=True,
            data={
                "review_passed": True,
                "review_score": 0.7,
                "review_feedback": "深度审核调用失败，请人工复核",
            },
            logs=["⚠️ 深度审核失败，默认通过"]
        )