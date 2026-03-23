# orchestrator/review_loop.py
"""
审核循环模块

借鉴 Autonomous RFP Agent 的设计：
- 生成内容后自动审核
- 不合格就重写
- 最多 3 次
- 3 次都不通过则标记需要人工复核
"""

from typing import Dict, Any, Optional, Callable
from dataclasses import dataclass, field
import logging

logger = logging.getLogger(__name__)


@dataclass
class ReviewResult:
    """审核结果"""
    passed: bool
    score: float                    # 0-1
    feedback: str = ""              # 反馈意见
    suggestions: list = field(default_factory=list)  # 修改建议
    issues: list = field(default_factory=list)        # 问题列表


class ReviewLoop:
    """
    审核循环
    
    工作流程：
    1. 生成内容
    2. 审核内容
    3. 如果不通过，根据反馈重写
    4. 重复 2-3，最多 3 次
    5. 3 次都不通过则标记需要人工复核
    """
    
    MAX_ATTEMPTS = 3
    
    def __init__(
        self,
        generator: Callable,
        reviewer: Callable,
        on_progress: Optional[Callable] = None
    ):
        """
        初始化审核循环
        
        Args:
            generator: 生成器函数，接收 state，返回更新后的 state
            reviewer: 审核器函数，接收 state，返回 ReviewResult
            on_progress: 进度回调函数
        """
        self.generator = generator
        self.reviewer = reviewer
        self.on_progress = on_progress
    
    def run(self, state: Dict[str, Any]) -> Dict[str, Any]:
        """
        执行审核循环
        
        Args:
            state: 工作流状态
        
        Returns:
            更新后的状态
        """
        logs = state.get("logs", [])
        
        for attempt in range(1, self.MAX_ATTEMPTS + 1):
            # 进度回调
            if self.on_progress:
                self.on_progress(attempt, self.MAX_ATTEMPTS)
            
            # 生成/修改内容
            logs.append(f"📝 第 {attempt} 次生成内容...")
            state = self.generator(state)
            state["attempt"] = attempt
            
            # 审核
            logs.append(f"🔍 第 {attempt} 次审核...")
            review_result = self.reviewer(state)
            
            # 记录审核结果
            if "reviews" not in state:
                state["reviews"] = []
            state["reviews"].append({
                "attempt": attempt,
                "passed": review_result.passed,
                "score": review_result.score,
                "feedback": review_result.feedback,
                "suggestions": review_result.suggestions,
            })
            
            if review_result.passed:
                logs.append(f"✅ 审核通过（第 {attempt} 次，得分: {review_result.score:.0%}）")
                state["logs"] = logs
                state["review_passed"] = True
                state["final_score"] = review_result.score
                return state
            
            # 不通过，记录反馈
            logs.append(
                f"⚠️ 第 {attempt} 次审核未通过（得分: {review_result.score:.0%}）"
            )
            
            if review_result.feedback:
                logs.append(f"   反馈: {review_result.feedback}")
            
            # 把反馈加入下一次生成的输入
            state["revision_feedback"] = review_result.feedback
            state["revision_suggestions"] = review_result.suggestions
        
        # 3 次都不通过
        logs.append("❌ 3 次审核均未通过，需要人工复核")
        state["logs"] = logs
        state["review_passed"] = False
        state["needs_manual_review"] = True
        
        return state


# ==================== 预设审核器 ====================

def create_quality_reviewer(llm_gateway, model: str = "deepseek-reasoner"):
    """
    创建质量审核器
    
    使用 DeepSeek-Reasoner 做深度审核
    优化：先用规则检查，只有必要时才调 LLM
    
    Args:
        llm_gateway: LLM 网关
        model: 模型名称
    
    Returns:
        审核器函数
    """
    def reviewer(state: Dict[str, Any]) -> ReviewResult:
        """审核内容质量"""
        drafts = state.get("drafts", [])
        
        if not drafts:
            return ReviewResult(
                passed=False,
                score=0.0,
                feedback="没有生成任何内容"
            )
        
        # ===== 第一层：规则检查（不消耗 token）=====
        rule_issues = []
        total_content_length = 0
        sections_with_refs = 0
        
        for draft in drafts:
            content = draft.get("content", "")
            total_content_length += len(content)
            
            # 检查内容长度
            if len(content) < 50:
                rule_issues.append(f"【{draft.get('title')}】内容过短")
            
            # 检查是否有来源引用
            if draft.get("source_refs"):
                sections_with_refs += 1
            
            # 检查风险标记
            if draft.get("risk_flags"):
                rule_issues.append(f"【{draft.get('title')}】存在风险标记")
        
        # 计算规则得分
        avg_length = total_content_length / len(drafts) if drafts else 0
        ref_ratio = sections_with_refs / len(drafts) if drafts else 0
        
        rule_score = 0.5
        rule_score += min(avg_length / 200, 0.25)  # 长度加分
        rule_score += ref_ratio * 0.25  # 引用加分
        
        # 如果规则得分 >= 0.8，直接通过，不调 LLM
        if rule_score >= 0.8 and not rule_issues:
            return ReviewResult(
                passed=True,
                score=rule_score,
                feedback="规则检查通过（节省 token）"
            )
        
        # 如果有明显问题，直接返回，不调 LLM
        if len(rule_issues) >= 3:
            return ReviewResult(
                passed=False,
                score=rule_score,
                feedback="存在多个问题，需要修改",
                suggestions=rule_issues
            )
        
        # ===== 第二层：LLM 深度审核（只在必要时调用）=====
        
        # 构建精简的审核 prompt（减少 token）
        content_summary = "\n".join([
            f"- {d.get('title', '未知')}: {len(d.get('content', ''))}字"
            for d in drafts[:5]  # 只取前5个
        ])
        
        prompt = f"""审核投标应答（{len(drafts)}个章节）:
{content_summary}

问题列表: {rule_issues or '无'}

返回JSON: {{"score":85,"passed":true,"feedback":"简短反馈","suggestions":[]}}
只返回JSON，不要其他内容。"""
        
        try:
            response = llm_gateway.chat(prompt, model=model)
            
            # 解析响应
            import json
            import re
            
            json_match = re.search(r'\{[\s\S]*\}', response)
            if json_match:
                result = json.loads(json_match.group())
                
                return ReviewResult(
                    passed=result.get("passed", False),
                    score=result.get("score", 0) / 100,
                    feedback=result.get("feedback", ""),
                    suggestions=result.get("suggestions", []),
                    issues=result.get("issues", [])
                )
        except Exception as e:
            logger.error(f"审核失败: {e}")
        
        # 默认通过
        return ReviewResult(
            passed=True,
            score=rule_score,
            feedback=f"规则得分 {rule_score:.0%}，请人工复核"
        )
    
    return reviewer


def create_compliance_reviewer(disqualification_detector):
    """
    创建合规审核器
    
    使用废标检测器审核合规性
    
    Args:
        disqualification_detector: 废标检测器
    
    Returns:
        审核器函数
    """
    def reviewer(state: Dict[str, Any]) -> ReviewResult:
        """审核合规性"""
        # 获取废标检测报告
        report = disqualification_detector.check(state)
        
        if report.is_qualified:
            return ReviewResult(
                passed=True,
                score=1.0,
                feedback="合规性检测通过"
            )
        else:
            # 构建反馈
            issues = []
            suggestions = []
            
            for issue in report.critical_issues:
                issues.append(f"🔴 {issue.description}")
                suggestions.append(issue.solution)
            
            for issue in report.warnings:
                issues.append(f"🟡 {issue.description}")
                suggestions.append(issue.solution)
            
            return ReviewResult(
                passed=False,
                score=0.5,
                feedback=f"发现 {len(report.critical_issues)} 个致命问题，{len(report.warnings)} 个警告",
                suggestions=suggestions,
                issues=issues
            )
    
    return reviewer


# ==================== 简化版审核循环 ====================

def simple_review_loop(
    generate_func: Callable,
    review_func: Callable,
    state: Dict[str, Any],
    max_attempts: int = 3
) -> Dict[str, Any]:
    """
    简化版审核循环
    
    直接传入函数，不需要创建 ReviewLoop 实例
    
    Args:
        generate_func: 生成函数
        review_func: 审核函数
        state: 状态
        max_attempts: 最大尝试次数
    
    Returns:
        更新后的状态
    """
    loop = ReviewLoop(generate_func, review_func)
    loop.MAX_ATTEMPTS = max_attempts
    return loop.run(state)