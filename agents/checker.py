# agents/checker.py
"""
废标检测 Agent

检测可能导致废标的问题：
- 资质问题
- 形式问题
- 报价问题
- 响应完整性
"""

from typing import Dict, Any, List
from .base import BaseAgent, AgentResult


class CheckerAgent(BaseAgent):
    """
    废标检测 Agent
    
    核心差异化功能！
    
    职责：
    1. 检测资质问题
    2. 检测形式问题
    3. 检测报价问题
    4. 生成检测报告和解决方案
    """
    
    name = "Checker"
    description = "废标风险检测（核心功能）"
    version = "1.0.0"
    
    def process(self, state: Dict[str, Any]) -> AgentResult:
        """执行废标检测"""
        
        # 获取招标要求和应答内容
        qualifications = state.get("qualification_requirements", [])
        scoring_criteria = state.get("scoring_criteria", [])
        drafts = state.get("drafts", [])
        budget = state.get("budget", "")
        
        self.log("开始废标风险检测")
        
        issues = []
        
        # 1. 资质检查
        qual_issues = self._check_qualifications(qualifications, drafts)
        issues.extend(qual_issues)
        
        # 2. 形式检查
        form_issues = self._check_format(scoring_criteria, drafts)
        issues.extend(form_issues)
        
        # 3. 响应完整性检查
        response_issues = self._check_response_completeness(scoring_criteria, drafts)
        issues.extend(response_issues)
        
        # 4. 报价检查
        price_issues = self._check_pricing(budget, drafts)
        issues.extend(price_issues)
        
        # 分类
        critical = [i for i in issues if i["severity"] == "critical"]
        warnings = [i for i in issues if i["severity"] != "critical"]
        
        is_qualified = len(critical) == 0
        
        self.log(f"检测完成: {len(critical)} 个致命问题, {len(warnings)} 个警告")
        
        return AgentResult(
            success=True,
            data={
                "is_qualified": is_qualified,
                "disqualification_issues": issues,
                "critical_count": len(critical),
                "warning_count": len(warnings),
                "checklist": self._generate_checklist(issues),
            },
            logs=[
                f"{'✅ 通过' if is_qualified else '❌ 发现风险'}",
                f"🔴 致命: {len(critical)}",
                f"🟡 警告: {len(warnings)}",
            ]
        )
    
    def _check_qualifications(self, requirements: List, drafts: List) -> List[Dict]:
        """检查资质"""
        issues = []
        
        # 强制资质
        mandatory_quals = [
            "营业执照",
            "资质证书",
            "安全生产许可证",
            "ISO9001",
            "ISO27001",
            "CMMI",
        ]
        
        # 合并所有应答内容
        all_content = " ".join([d.get("content", "") for d in drafts])
        
        for qual in mandatory_quals:
            # 检查是否在要求中
            in_requirements = any(qual in str(r) for r in requirements)
            
            if in_requirements and qual not in all_content:
                issues.append({
                    "type": "missing_qualification",
                    "severity": "critical",
                    "title": f"缺少强制资质：{qual}",
                    "description": f"招标文件要求提供 {qual}，但应答中未发现",
                    "impact": "资格审查不通过，直接废标",
                    "solution": f"补充 {qual} 证书扫描件",
                    "auto_fixable": False,
                })
        
        return issues
    
    def _check_format(self, criteria: List, drafts: List) -> List[Dict]:
        """检查格式"""
        issues = []
        
        # 必须响应的文档
        required_docs = [
            "投标函",
            "法定代表人授权书",
            "投标承诺书",
        ]
        
        draft_titles = [d.get("title", "") for d in drafts]
        
        for doc in required_docs:
            if not any(doc in title for title in draft_titles):
                issues.append({
                    "type": "missing_document",
                    "severity": "critical",
                    "title": f"缺少必须文档：{doc}",
                    "description": f"未发现 {doc} 相关内容",
                    "impact": "形式审查不通过，可能废标",
                    "solution": f"补充 {doc}",
                    "auto_fixable": False,
                })
        
        # 检查签章位置
        all_content = " ".join([d.get("content", "") for d in drafts])
        if "请在此处盖章" in all_content or "请在此处签字" in all_content:
            issues.append({
                "type": "missing_seal",
                "severity": "critical",
                "title": "存在未签章位置",
                "description": "文档中存在需要盖章/签字但未处理的位置",
                "impact": "形式审查不通过",
                "solution": "检查所有需要盖章、签字的位置",
                "auto_fixable": False,
            })
        
        return issues
    
    def _check_response_completeness(self, criteria: List, drafts: List) -> List[Dict]:
        """检查响应完整性"""
        issues = []
        
        # 检查是否有必答项未响应
        mandatory_items = [
            c for c in criteria
            if c.get("is_mandatory") or "★" in c.get("description", "")
        ]
        
        draft_titles = [d.get("title", "") for d in drafts]
        
        for item in mandatory_items:
            item_name = item.get("item", "")
            if item_name and not any(item_name in title for title in draft_titles):
                issues.append({
                    "type": "missing_response",
                    "severity": "high",
                    "title": f"未响应必答项：{item_name}",
                    "description": f"评分标准中的必答项未响应",
                    "impact": "可能扣分或废标",
                    "solution": f"补充 {item_name} 的应答内容",
                    "auto_fixable": True,
                })
        
        return issues
    
    def _check_pricing(self, budget: str, drafts: List) -> List[Dict]:
        """检查报价"""
        issues = []
        
        # 简化：检查是否有报价相关内容
        all_content = " ".join([d.get("content", "") for d in drafts])
        
        if "报价" not in all_content and "价格" not in all_content:
            issues.append({
                "type": "missing_price",
                "severity": "medium",
                "title": "未发现报价内容",
                "description": "应答中未发现报价相关信息",
                "impact": "报价缺失可能导致废标",
                "solution": "补充报价一览表",
                "auto_fixable": False,
            })
        
        return issues
    
    def _generate_checklist(self, issues: List[Dict]) -> List[str]:
        """生成人工复核清单"""
        return [
            f"□ {i['title']}: {i['solution']}"
            for i in issues
        ]


class QuickChecker(BaseAgent):
    """
    快速检查器
    
    只检查最关键的问题（更快）
    """
    
    name = "QuickChecker"
    description = "快速废标检测"
    
    def process(self, state: Dict[str, Any]) -> AgentResult:
        """快速检查"""
        
        drafts = state.get("drafts", [])
        all_content = " ".join([d.get("content", "") for d in drafts])
        
        # 只检查最关键的几个点
        issues = []
        
        # 1. 内容是否为空
        if not all_content.strip():
            issues.append({
                "type": "empty_content",
                "severity": "critical",
                "title": "应答内容为空",
                "solution": "生成应答内容",
            })
        
        # 2. 是否有"请填写"等占位符
        placeholders = ["请填写", "请补充", "待填写", "XXX"]
        for p in placeholders:
            if p in all_content:
                issues.append({
                    "type": "placeholder",
                    "severity": "high",
                    "title": f"存在占位符：{p}",
                    "solution": "替换占位符内容",
                })
                break
        
        is_qualified = not any(i["severity"] == "critical" for i in issues)
        
        return AgentResult(
            success=True,
            data={
                "is_qualified": is_qualified,
                "issues": issues,
            },
            logs=["✅ 快速检查通过" if is_qualified else "❌ 发现问题"]
        )