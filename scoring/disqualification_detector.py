# scoring/disqualification_detector.py
"""
废标检测器 - 投标人最害怕的痛点

专门检测可能导致废标的问题：
1. 资格审查问题
2. 形式审查问题  
3. 报价问题
4. 响应完整性
5. 时间问题

优先级最高：比得高分更重要的是不废标
"""

from dataclasses import dataclass, field
from typing import Dict, List, Optional
from enum import Enum
import re
import logging

logger = logging.getLogger(__name__)


class DisqualificationType(str, Enum):
    """废标类型"""
    # 资格问题
    MISSING_QUALIFICATION = "missing_qualification"    # 缺少资质
    EXPIRED_QUALIFICATION = "expired_qualification"    # 资质过期
    INSUFFICIENT_LEVEL = "insufficient_level"          # 资质等级不够
    
    # 形式问题
    MISSING_SEAL = "missing_seal"                      # 缺少签章
    WRONG_FORMAT = "wrong_format"                      # 格式错误
    FILE_CORRUPTED = "file_corrupted"                  # 文件损坏
    WRONG_NAMING = "wrong_naming"                      # 命名错误
    
    # 报价问题
    OVER_BUDGET = "over_budget"                        # 超预算
    PRICE_INCONSISTENT = "price_inconsistent"          # 报价不一致
    MISSING_PRICE = "missing_price"                    # 缺少报价
    
    # 响应问题
    MISSING_RESPONSE = "missing_response"              # 漏响应
    INCOMPLETE_RESPONSE = "incomplete_response"        # 响应不完整
    
    # 时间问题
    LATE_SUBMISSION = "late_submission"                # 逾期提交
    
    # 合规问题
    SUSPECTED_COLLUSION = "suspected_collusion"        # 串标嫌疑


@dataclass
class DisqualificationIssue:
    """废标问题"""
    issue_type: DisqualificationType
    severity: str  # critical, high, medium
    description: str
    impact: str      # 后果说明
    solution: str    # 解决方案
    auto_fixable: bool = False  # 是否可自动修复
    checked: bool = False       # 是否已检查
    passed: bool = False        # 是否通过


@dataclass
class DisqualificationReport:
    """废标检测报告"""
    is_qualified: bool                           # 是否合格（不会废标）
    critical_issues: List[DisqualificationIssue]  # 致命问题
    warnings: List[DisqualificationIssue]         # 警告
    checklist: List[DisqualificationIssue]        # 完整检查清单
    
    def to_summary(self) -> str:
        """生成摘要"""
        if self.is_qualified:
            return f"✅ 检测通过，未发现废标风险"
        else:
            critical_count = len(self.critical_issues)
            return f"❌ 发现 {critical_count} 个废标风险，必须立即处理！"


class DisqualificationDetector:
    """
    废标检测器
    
    核心原则：
    - 宁可误报，不可漏报
    - 优先级高于一切
    """
    
    # 强制资质关键词
    MANDATORY_QUALIFICATIONS = [
        "营业执照",
        "资质证书",
        "安全生产许可证",
        "ISO9001",
        "ISO27001",
        "CMMI",
        "高新技术企业",
    ]
    
    # 必须响应的关键词
    REQUIRED_RESPONSES = [
        "投标函",
        "法定代表人授权书",
        "投标承诺书",
        "报价一览表",
        "技术方案",
        "实施方案",
    ]
    
    # 常见签章位置关键词
    SEAL_KEYWORDS = [
        "盖章",
        "签字",
        "法定代表人",
        "授权代表",
        "公章",
    ]
    
    def __init__(self):
        self.issues: List[DisqualificationIssue] = []
    
    def detect(
        self,
        content: str,
        tender_requirements: Dict,
        context: Dict = None
    ) -> DisqualificationReport:
        """
        执行废标检测
        
        Args:
            content: 标书内容
            tender_requirements: 招标文件要求
            context: 上下文（报价、预算等）
        
        Returns:
            DisqualificationReport: 检测报告
        """
        context = context or {}
        self.issues = []
        
        # 1. 资格审查
        self._check_qualifications(content, tender_requirements)
        
        # 2. 形式审查
        self._check_format(content, tender_requirements)
        
        # 3. 报价检查
        self._check_pricing(content, context)
        
        # 4. 响应完整性
        self._check_responses(content, tender_requirements)
        
        # 分类
        critical = [i for i in self.issues if i.severity == "critical"]
        warnings = [i for i in self.issues if i.severity != "critical"]
        
        return DisqualificationReport(
            is_qualified=len(critical) == 0,
            critical_issues=critical,
            warnings=warnings,
            checklist=self.issues
        )
    
    def _check_qualifications(self, content: str, requirements: Dict):
        """检查资质"""
        # 检查强制资质
        for qual in self.MANDATORY_QUALIFICATIONS:
            if qual in str(requirements.get("required_qualifications", [])):
                if qual not in content:
                    self.issues.append(DisqualificationIssue(
                        issue_type=DisqualificationType.MISSING_QUALIFICATION,
                        severity="critical",
                        description=f"缺少强制资质：{qual}",
                        impact="资格审查不通过，直接废标",
                        solution=f"补充 {qual} 证书扫描件"
                    ))
        
        # 检查资质有效期（简化检测）
        expired_pattern = r"有效期[：:]\s*(\d{4}年\d{1,2}月\d{1,2}日)"
        for match in re.finditer(expired_pattern, content):
            date_str = match.group(1)
            # 简单判断：如果年份 < 2025，可能过期
            if "2024" in date_str or "2023" in date_str:
                self.issues.append(DisqualificationIssue(
                    issue_type=DisqualificationType.EXPIRED_QUALIFICATION,
                    severity="critical",
                    description=f"资质可能已过期：{date_str}",
                    impact="资格审查不通过，直接废标",
                    solution="检查并更新过期资质"
                ))
    
    def _check_format(self, content: str, requirements: Dict):
        """检查格式"""
        # 检查签章
        for seal_keyword in self.SEAL_KEYWORDS:
            if seal_keyword in content:
                # 检查是否真的有签章标记
                if "（盖章）" in content or "（签字）" in content:
                    # 检查后面是否有实际的签章
                    pass  # 简化实现
        
        # 检查是否有明显的格式问题
        if "请在此处盖章" in content or "请在此处签字" in content:
            self.issues.append(DisqualificationIssue(
                issue_type=DisqualificationType.MISSING_SEAL,
                severity="critical",
                description="存在未盖章/签字的位置",
                impact="形式审查不通过，可能废标",
                solution="检查所有需要盖章、签字的位置",
                auto_fixable=False
            ))
    
    def _check_pricing(self, content: str, context: Dict):
        """检查报价"""
        budget = context.get("budget_limit")
        quote = context.get("quote_price")
        
        # 超预算
        if budget and quote:
            if quote > budget:
                self.issues.append(DisqualificationIssue(
                    issue_type=DisqualificationType.OVER_BUDGET,
                    severity="critical",
                    description=f"报价 {quote} 超过预算 {budget}",
                    impact="超预算报价，直接废标",
                    solution=f"调整报价至 {budget} 以内",
                    auto_fixable=False
                ))
        
        # 报价不一致（简化检测）
        prices = re.findall(r'(\d+(?:\.\d{2})?)\s*万元', content)
        if len(prices) > 1:
            unique_prices = set(prices)
            if len(unique_prices) > 1:
                self.issues.append(DisqualificationIssue(
                    issue_type=DisqualificationType.PRICE_INCONSISTENT,
                    severity="critical",
                    description=f"报价不一致：{', '.join(prices[:3])}...",
                    impact="报价不一致，可能废标",
                    solution="核对并统一所有报价数据",
                    auto_fixable=False
                ))
        
        # 缺少报价
        if "报价" in content and not prices:
            self.issues.append(DisqualificationIssue(
                issue_type=DisqualificationType.MISSING_PRICE,
                severity="high",
                description="未找到明确报价",
                impact="可能被视为无效投标",
                solution="补充明确的报价金额"
            ))
    
    def _check_responses(self, content: str, requirements: Dict):
        """检查响应完整性"""
        for response_item in self.REQUIRED_RESPONSES:
            if response_item not in content:
                self.issues.append(DisqualificationIssue(
                    issue_type=DisqualificationType.MISSING_RESPONSE,
                    severity="high",
                    description=f"缺少响应项：{response_item}",
                    impact="响应不完整，可能废标",
                    solution=f"补充 {response_item}",
                    auto_fixable=False
                ))
    
    def get_checklist(self) -> List[Dict]:
        """获取完整检查清单（供人工核对）"""
        return [
            {"item": "营业执照", "checked": False, "note": "是否在有效期内"},
            {"item": "资质证书", "checked": False, "note": "是否符合等级要求"},
            {"item": "法定代表人授权书", "checked": False, "note": "是否签字盖章"},
            {"item": "投标函", "checked": False, "note": "是否签字盖章"},
            {"item": "报价一览表", "checked": False, "note": "是否填写完整"},
            {"item": "技术方案", "checked": False, "note": "是否响应所有要求"},
            {"item": "投标保证金", "checked": False, "note": "是否已缴纳"},
            {"item": "文件格式", "checked": False, "note": "是否符合招标文件要求"},
            {"item": "签章位置", "checked": False, "note": "所有需要盖章的地方是否已盖"},
            {"item": "提交时间", "checked": False, "note": "是否在截止时间前提交"},
        ]


# ==================== 快速检测 ====================

def quick_disqualification_check(
    content: str,
    budget_limit: float = None,
    quote_price: float = None
) -> DisqualificationReport:
    """
    快速废标检测
    
    用法:
        report = quick_disqualification_check(
            content,
            budget_limit=1000000,
            quote_price=980000
        )
        
        if not report.is_qualified:
            print("⚠️ 废标风险！")
            for issue in report.critical_issues:
                print(f"  - {issue.description}")
    """
    detector = DisqualificationDetector()
    
    return detector.detect(
        content,
        {},
        {
            "budget_limit": budget_limit,
            "quote_price": quote_price
        }
    )


# ==================== Streamlit 组件 ====================

def st_disqualification_checker(st_module, content: str, context: Dict = None):
    """
    废标检测组件
    
    显示检测结果和人工核对清单
    """
    st_module.header("🚨 废标风险检测")
    
    st_module.warning("⚠️ 比得高分更重要的是：**不废标**")
    
    # 执行检测
    detector = DisqualificationDetector()
    report = detector.detect(content, {}, context or {})
    
    # 显示结果
    if report.is_qualified:
        st_module.success(report.to_summary())
    else:
        st_module.error(report.to_summary())
        
        # 显示致命问题
        st_module.subheader("❌ 必须立即处理")
        for issue in report.critical_issues:
            with st_module.expander(f"🔴 {issue.description}", expanded=True):
                st_module.write(f"**后果**：{issue.impact}")
                st_module.write(f"**解决**：{issue.solution}")
    
    # 显示警告
    if report.warnings:
        st_module.subheader("⚠️ 警告")
        for issue in report.warnings:
            st_module.write(f"- {issue.description}")
    
    # 人工核对清单
    st_module.subheader("📋 人工核对清单")
    st_module.info("以下项目请人工逐一核对")
    
    checklist = detector.get_checklist()
    
    for item in checklist:
        checked = st_module.checkbox(
            f"{item['item']} - {item['note']}",
            key=f"check_{item['item']}"
        )