# tools/scoring_tool.py
"""
评分工具：集成 scoring 模块到工具层

功能：
- 预测得分
- 检测扣分风险
- 生成评分报告
"""

import os
from typing import Dict, Any, Optional, List

from .base import BaseTool, ToolResult, ToolStatus, registry


class ScoringTool(BaseTool):
    """评分工具"""
    
    name = "score_response"
    description = "对投标应答内容进行评分预测"
    
    input_schema = {
        "required": ["response_content", "criteria"],
        "properties": {
            "response_content": {"type": "string", "description": "应答内容"},
            "criteria": {
                "type": "array",
                "description": "评分标准列表",
                "items": {
                    "type": "object",
                    "properties": {
                        "id": {"type": "string"},
                        "item": {"type": "string", "description": "评分项名称"},
                        "max_score": {"type": "number", "description": "满分"},
                        "description": {"type": "string", "description": "评分依据"}
                    }
                }
            },
            "context": {
                "type": "object",
                "description": "评分上下文",
                "properties": {
                    "quote_price": {"type": "number", "description": "我方报价"},
                    "budget_limit": {"type": "number", "description": "预算上限"},
                    "lowest_price": {"type": "number", "description": "最低报价"},
                    "project_name": {"type": "string"}
                }
            }
        }
    }
    
    def __init__(self, config: Optional[Dict] = None):
        super().__init__(config)
        self._engine = None
    
    @property
    def engine(self):
        if self._engine is None:
            from scoring import ScoringEngine, ScoringContext
            self._engine = ScoringEngine(
                llm_api_key=os.getenv("LLM_API_KEY", "")
            )
        return self._engine
    
    def run(self, input: Dict[str, Any]) -> ToolResult:
        """执行评分"""
        response_content = input.get("response_content", "")
        criteria = input.get("criteria", [])
        context_data = input.get("context", {})
        
        if not response_content:
            return ToolResult(
                status=ToolStatus.ERROR,
                error="应答内容不能为空"
            )
        
        if not criteria:
            return ToolResult(
                status=ToolStatus.ERROR,
                error="评分标准不能为空"
            )
        
        try:
            from scoring import ScoringContext
            
            context = ScoringContext(
                quote_price=context_data.get("quote_price"),
                budget_limit=context_data.get("budget_limit"),
                lowest_price=context_data.get("lowest_price"),
                project_name=context_data.get("project_name")
            )
            
            result = self.engine.score(response_content, criteria, context)
            
            return ToolResult(
                status=ToolStatus.SUCCESS,
                data={
                    "total_score": result.total_score,
                    "max_score": result.max_score,
                    "percentage": result.percentage,
                    "confidence": result.confidence,
                    "score_range": result.score_range,
                    "criteria_scores": [
                        {
                            "criterion_name": cs.criterion_name,
                            "score": cs.score,
                            "max_score": cs.max_score,
                            "percentage": cs.percentage,
                            "rule_type": cs.rule_type.value,
                            "confidence": cs.confidence
                        }
                        for cs in result.criteria_scores
                    ],
                    "deduction_risks": [
                        {
                            "name": r.name,
                            "severity": r.severity.value,
                            "deduction": r.deduction,
                            "action": r.action
                        }
                        for r in result.deduction_risks
                    ],
                    "priority_actions": result.priority_actions[:5]
                },
                metadata={
                    "criteria_count": len(criteria),
                    "risks_count": len(result.deduction_risks)
                }
            )
        except Exception as e:
            return ToolResult(
                status=ToolStatus.ERROR,
                error=f"评分失败: {str(e)}"
            )


class DeductionDetectTool(BaseTool):
    """扣分风险检测工具"""
    
    name = "detect_deductions"
    description = "检测应答内容中的扣分风险"
    
    input_schema = {
        "required": ["content"],
        "properties": {
            "content": {"type": "string", "description": "应答内容"},
            "context": {"type": "object", "description": "上下文信息"}
        }
    }
    
    def __init__(self, config: Optional[Dict] = None):
        super().__init__(config)
        self._engine = None
    
    @property
    def engine(self):
        if self._engine is None:
            from scoring import ScoringEngine
            self._engine = ScoringEngine()
        return self._engine
    
    def run(self, input: Dict[str, Any]) -> ToolResult:
        """检测风险"""
        content = input.get("content", "")
        context_data = input.get("context", {})
        
        if not content:
            return ToolResult(
                status=ToolStatus.ERROR,
                error="内容不能为空"
            )
        
        try:
            from scoring import ScoringContext
            
            context = ScoringContext(
                quote_price=context_data.get("quote_price"),
                budget_limit=context_data.get("budget_limit"),
                lowest_price=context_data.get("lowest_price")
            )
            
            risks = self.engine.detect_deductions(content, context)
            
            # 按严重程度分组
            by_severity = {}
            for r in risks:
                sev = r.severity.value
                if sev not in by_severity:
                    by_severity[sev] = []
                by_severity[sev].append({
                    "name": r.name,
                    "deduction": r.deduction,
                    "action": r.action
                })
            
            return ToolResult(
                status=ToolStatus.SUCCESS,
                data={
                    "total_risks": len(risks),
                    "by_severity": by_severity,
                    "risks": [
                        {
                            "rule_id": r.rule_id,
                            "name": r.name,
                            "severity": r.severity.value,
                            "deduction": r.deduction,
                            "action": r.action
                        }
                        for r in risks
                    ]
                },
                metadata={
                    "critical_count": len(by_severity.get("critical", [])),
                    "high_count": len(by_severity.get("high", []))
                }
            )
        except Exception as e:
            return ToolResult(
                status=ToolStatus.ERROR,
                error=f"检测失败: {str(e)}"
            )


class ScoreReportTool(BaseTool):
    """评分报告生成工具"""
    
    name = "generate_score_report"
    description = "生成评分报告"
    
    input_schema = {
        "required": ["scoring_result"],
        "properties": {
            "scoring_result": {"type": "object", "description": "评分结果"},
            "project_name": {"type": "string", "description": "项目名称"},
            "format": {"type": "string", "description": "输出格式", "enum": ["markdown", "json"], "default": "markdown"}
        }
    }
    
    def run(self, input: Dict[str, Any]) -> ToolResult:
        """生成报告"""
        from scoring import ScoringResult, ScoreReport
        from datetime import datetime
        
        result_data = input.get("scoring_result", {})
        project_name = input.get("project_name")
        output_format = input.get("format", "markdown")
        
        try:
            # 重建 ScoringResult（简化版）
            result = ScoringResult(
                total_score=result_data.get("total_score", 0),
                max_score=result_data.get("max_score", 100),
                percentage=result_data.get("percentage", 0),
                score_range=result_data.get("score_range", [0, 0]),
                confidence=result_data.get("confidence", "medium"),
                priority_actions=result_data.get("priority_actions", [])
            )
            
            report = ScoreReport(
                project_name=project_name,
                generated_at=datetime.now().isoformat(),
                result=result,
                summary=f"预估得分 {result.percentage:.1f}%",
                action_items=result.priority_actions,
                priority_order=result.priority_actions[:5]
            )
            
            if output_format == "markdown":
                output = report.to_markdown()
            else:
                output = report.model_dump_json(indent=2)
            
            return ToolResult(
                status=ToolStatus.SUCCESS,
                data={
                    "report": output,
                    "format": output_format
                }
            )
        except Exception as e:
            return ToolResult(
                status=ToolStatus.ERROR,
                error=f"生成报告失败: {str(e)}"
            )


class RuleManageTool(BaseTool):
    """规则管理工具"""
    
    name = "manage_scoring_rules"
    description = "管理评分规则（新增/禁用/启用）"
    
    input_schema = {
        "required": ["action"],
        "properties": {
            "action": {
                "type": "string",
                "description": "操作类型",
                "enum": ["add_deduction", "add_scoring", "disable", "enable", "update_weights", "list"]
            },
            "rule": {"type": "object", "description": "规则数据（新增时使用）"},
            "rule_id": {"type": "string", "description": "规则ID（禁用/启用时使用）"},
            "weights": {"type": "object", "description": "权重配置"}
        }
    }
    
    def run(self, input: Dict[str, Any]) -> ToolResult:
        """管理规则"""
        from scoring import RuleLoader
        
        action = input.get("action")
        loader = RuleLoader()
        
        try:
            if action == "list":
                return ToolResult(
                    status=ToolStatus.SUCCESS,
                    data=loader.get_rules_summary()
                )
            
            elif action == "add_deduction":
                rule = input.get("rule", {})
                success = loader.add_deduction_rule(rule)
                return ToolResult(
                    status=ToolStatus.SUCCESS if success else ToolStatus.ERROR,
                    data={"success": success},
                    error=None if success else "添加失败"
                )
            
            elif action == "add_scoring":
                rule = input.get("rule", {})
                success = loader.add_scoring_rule(rule)
                return ToolResult(
                    status=ToolStatus.SUCCESS if success else ToolStatus.ERROR,
                    data={"success": success},
                    error=None if success else "添加失败"
                )
            
            elif action == "disable":
                rule_id = input.get("rule_id", "")
                success = loader.disable_rule(rule_id)
                return ToolResult(
                    status=ToolStatus.SUCCESS if success else ToolStatus.ERROR,
                    data={"success": success},
                    error=None if success else f"规则不存在: {rule_id}"
                )
            
            elif action == "enable":
                rule_id = input.get("rule_id", "")
                success = loader.enable_rule(rule_id)
                return ToolResult(
                    status=ToolStatus.SUCCESS if success else ToolStatus.ERROR,
                    data={"success": success},
                    error=None if success else f"规则不存在: {rule_id}"
                )
            
            elif action == "update_weights":
                weights = input.get("weights", {})
                success = loader.update_category_weights(weights)
                return ToolResult(
                    status=ToolStatus.SUCCESS if success else ToolStatus.ERROR,
                    data={"success": success, "new_weights": weights}
                )
            
            else:
                return ToolResult(
                    status=ToolStatus.ERROR,
                    error=f"未知操作: {action}"
                )
        
        except Exception as e:
            return ToolResult(
                status=ToolStatus.ERROR,
                error=f"操作失败: {str(e)}"
            )


# 注册工具
registry.register(ScoringTool())
registry.register(DeductionDetectTool())
registry.register(ScoreReportTool())
registry.register(RuleManageTool())