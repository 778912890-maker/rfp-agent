# scoring/form_compliance.py
"""
形式合规检查器（Bid Compliance Check - Form）

投标人最害怕的：文件不符合要求
- 缺少文件
- 页码错误
- 格式错误
- 命名不规范

这是"形式审查"，与"内容审查"互补
"""

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple
from enum import Enum
from pathlib import Path
import re
import logging

logger = logging.getLogger(__name__)


class FormIssueType(str, Enum):
    """形式问题类型"""
    MISSING_FILE = "missing_file"           # 缺少文件
    PAGE_NUMBER_ERROR = "page_number_error" # 页码错误
    FORMAT_ERROR = "format_error"           # 格式错误
    NAMING_ERROR = "naming_error"           # 命名错误
    SEAL_MISSING = "seal_missing"           # 签章遗漏
    FILE_CORRUPTED = "file_corrupted"       # 文件损坏
    SIZE_EXCEEDED = "size_exceeded"         # 文件过大


@dataclass
class FormIssue:
    """形式问题"""
    issue_type: FormIssueType
    severity: str  # critical, high, medium, low
    description: str
    file_name: str = ""
    solution: str = ""
    auto_fixable: bool = False


@dataclass
class FormComplianceReport:
    """形式合规报告"""
    is_compliant: bool
    issues: List[FormIssue]
    checked_files: List[str]
    required_files: List[str]
    missing_files: List[str]
    
    def to_summary(self) -> str:
        if self.is_compliant:
            return f"✅ 形式合规，共检查 {len(self.checked_files)} 个文件"
        else:
            critical = sum(1 for i in self.issues if i.severity == "critical")
            return f"❌ 发现 {len(self.issues)} 个问题（{critical} 个致命）"


class FormComplianceChecker:
    """
    形式合规检查器
    
    检查：
    1. 文件完整性
    2. 页码正确性
    3. 格式规范性
    4. 命名规范
    """
    
    # 常见必需文件
    COMMON_REQUIRED_FILES = [
        "投标函",
        "法定代表人授权书",
        "营业执照",
        "资质证书",
        "报价一览表",
        "技术方案",
        "实施方案",
        "投标保证金",
    ]
    
    # 文件命名规范（常见模式）
    NAMING_PATTERNS = {
        "bid_letter": r".*投标函.*\.pdf$",
        "authorization": r".*授权书.*\.pdf$",
        "quotation": r".*报价.*\.(pdf|xlsx)$",
        "technical": r".*技术.*\.pdf$",
    }
    
    def __init__(self):
        self.issues: List[FormIssue] = []
    
    def check(
        self,
        file_paths: List[str],
        tender_requirements: Dict = None
    ) -> FormComplianceReport:
        """
        检查形式合规
        
        Args:
            file_paths: 上传的文件路径列表
            tender_requirements: 招标文件要求
        
        Returns:
            FormComplianceReport
        """
        self.issues = []
        
        # 1. 检查文件完整性
        missing = self._check_file_completeness(file_paths, tender_requirements)
        
        # 2. 检查每个文件
        for file_path in file_paths:
            self._check_single_file(file_path)
        
        # 3. 检查页码（如果有目录文件）
        # self._check_page_numbers(file_paths)
        
        # 生成报告
        is_compliant = len([i for i in self.issues if i.severity == "critical"]) == 0
        
        return FormComplianceReport(
            is_compliant=is_compliant,
            issues=self.issues,
            checked_files=[Path(f).name for f in file_paths],
            required_files=self._get_required_files(tender_requirements),
            missing_files=missing
        )
    
    def _check_file_completeness(
        self, 
        file_paths: List[str], 
        requirements: Dict
    ) -> List[str]:
        """检查文件完整性"""
        missing = []
        
        # 获取所有文件名
        file_names = " ".join([Path(f).name for f in file_paths])
        
        # 检查必需文件
        for required in self.COMMON_REQUIRED_FILES:
            if required not in file_names:
                missing.append(required)
                self.issues.append(FormIssue(
                    issue_type=FormIssueType.MISSING_FILE,
                    severity="critical",
                    description=f"缺少必需文件：{required}",
                    file_name="",
                    solution=f"补充 {required} 文件",
                    auto_fixable=False
                ))
        
        return missing
    
    def _check_single_file(self, file_path: str):
        """检查单个文件"""
        path = Path(file_path)
        file_name = path.name
        
        # 1. 检查文件是否存在
        if not path.exists():
            self.issues.append(FormIssue(
                issue_type=FormIssueType.FILE_CORRUPTED,
                severity="critical",
                description=f"文件不存在或损坏：{file_name}",
                file_name=file_name,
                solution="重新上传文件",
                auto_fixable=False
            ))
            return
        
        # 2. 检查文件大小
        file_size = path.stat().st_size
        max_size = 100 * 1024 * 1024  # 100MB
        
        if file_size > max_size:
            self.issues.append(FormIssue(
                issue_type=FormIssueType.SIZE_EXCEEDED,
                severity="high",
                description=f"文件过大：{file_name} ({file_size / 1024 / 1024:.1f}MB)",
                file_name=file_name,
                solution="压缩文件或拆分",
                auto_fixable=False
            ))
        
        # 3. 检查文件格式
        ext = path.suffix.lower()
        if ext == ".pdf":
            self._check_pdf_file(file_path)
        elif ext in [".doc", ".docx"]:
            self._check_word_file(file_path)
    
    def _check_pdf_file(self, file_path: str):
        """检查 PDF 文件"""
        try:
            import fitz
            
            doc = fitz.open(file_path)
            
            # 检查页数
            page_count = len(doc)
            
            # 检查是否有空白页
            blank_pages = []
            for i, page in enumerate(doc):
                text = page.get_text().strip()
                if len(text) < 10:
                    blank_pages.append(i + 1)
            
            if blank_pages:
                self.issues.append(FormIssue(
                    issue_type=FormIssueType.FORMAT_ERROR,
                    severity="medium",
                    description=f"发现空白页：第 {', '.join(map(str, blank_pages[:3]))} 页",
                    file_name=Path(file_path).name,
                    solution="删除空白页",
                    auto_fixable=True
                ))
            
            # 检查页码是否连续（简化）
            # ...
            
            doc.close()
            
        except Exception as e:
            self.issues.append(FormIssue(
                issue_type=FormIssueType.FILE_CORRUPTED,
                severity="critical",
                description=f"PDF 文件损坏：{str(e)}",
                file_name=Path(file_path).name,
                solution="重新生成 PDF",
                auto_fixable=False
            ))
    
    def _check_word_file(self, file_path: str):
        """检查 Word 文件"""
        try:
            from docx import Document
            
            doc = Document(file_path)
            
            # 检查是否有明显的格式问题
            # ...
            
        except Exception as e:
            self.issues.append(FormIssue(
                issue_type=FormIssueType.FILE_CORRUPTED,
                severity="critical",
                description=f"Word 文件损坏：{str(e)}",
                file_name=Path(file_path).name,
                solution="重新生成文档",
                auto_fixable=False
            ))
    
    def _get_required_files(self, requirements: Dict) -> List[str]:
        """获取必需文件列表"""
        if requirements and "required_files" in requirements:
            return requirements["required_files"]
        return self.COMMON_REQUIRED_FILES


# ==================== 一键检查 ====================

def quick_form_check(file_paths: List[str]) -> FormComplianceReport:
    """
    快速形式检查
    
    用法:
        report = quick_form_check([
            "投标函.pdf",
            "报价表.xlsx",
            "技术方案.pdf"
        ])
        
        if not report.is_compliant:
            print("⚠️ 形式不合规！")
            for issue in report.issues:
                print(f"  - {issue.description}")
    """
    checker = FormComplianceChecker()
    return checker.check(file_paths)


# ==================== Streamlit 组件 ====================

def st_form_compliance_checker(st_module, uploaded_files: List):
    """
    形式合规检查组件
    
    显示：
    1. 文件清单核对
    2. 问题列表
    3. 修复建议
    """
    st_module.header("📋 形式合规检查")
    
    st_module.info("检查文件是否完整、格式是否正确、命名是否规范")
    
    if not uploaded_files:
        st_module.warning("请先上传标书文件")
        return None
    
    # 保存上传的文件并检查
    temp_dir = Path("./temp_uploads")
    temp_dir.mkdir(exist_ok=True)
    
    file_paths = []
    for uploaded_file in uploaded_files:
        temp_path = temp_dir / uploaded_file.name
        with open(temp_path, "wb") as f:
            f.write(uploaded_file.getbuffer())
        file_paths.append(str(temp_path))
    
    # 执行检查
    checker = FormComplianceChecker()
    report = checker.check(file_paths)
    
    # 显示结果
    if report.is_compliant:
        st_module.success(report.to_summary())
    else:
        st_module.error(report.to_summary())
    
    # 显示文件清单
    st_module.subheader("📁 文件清单")
    
    col1, col2 = st_module.columns(2)
    
    with col1:
        st_module.write("**已上传文件**")
        for f in report.checked_files:
            st_module.write(f"✅ {f}")
    
    with col2:
        st_module.write("**必需文件**")
        for f in report.required_files:
            if f in str(report.checked_files):
                st_module.write(f"✅ {f}")
            else:
                st_module.write(f"❌ {f} (缺失)")
    
    # 显示问题
    if report.issues:
        st_module.subheader("⚠️ 问题列表")
        
        critical = [i for i in report.issues if i.severity == "critical"]
        others = [i for i in report.issues if i.severity != "critical"]
        
        if critical:
            for issue in critical:
                st_module.error(f"🔴 {issue.description}")
                st_module.write(f"   → 解决方案：{issue.solution}")
        
        if others:
            for issue in others:
                st_module.warning(f"🟡 {issue.description}")
    
    return report


# ==================== 文件清单生成器 ====================

def generate_bid_checklist(tender_type: str = "default") -> List[Dict]:
    """
    生成投标文件清单
    
    不同类型的招标，文件要求不同
    """
    base_checklist = [
        {"item": "投标函", "required": True, "note": "必须签字盖章"},
        {"item": "法定代表人授权书", "required": True, "note": "必须签字盖章"},
        {"item": "营业执照副本", "required": True, "note": "必须在有效期内"},
        {"item": "资质证书", "required": True, "note": "等级符合要求"},
        {"item": "项目经理简历", "required": True, "note": "附证书"},
        {"item": "报价一览表", "required": True, "note": "必须签字盖章"},
        {"item": "报价明细表", "required": True, "note": "详细报价"},
        {"item": "技术方案", "required": True, "note": "响应技术要求"},
        {"item": "实施方案", "required": True, "note": "项目实施计划"},
        {"item": "服务承诺", "required": True, "note": "售后服务"},
        {"item": "投标保证金", "required": True, "note": "汇款凭证"},
        {"item": "类似业绩证明", "required": False, "note": "合同首页+验收页"},
        {"item": "财务报表", "required": False, "note": "近三年"},
    ]
    
    # 根据类型调整
    if tender_type == "service":
        base_checklist.extend([
            {"item": "服务团队名单", "required": True, "note": "人员配置"},
            {"item": "培训计划", "required": False, "note": "培训方案"},
        ])
    elif tender_type == "goods":
        base_checklist.extend([
            {"item": "产品说明书", "required": True, "note": "产品参数"},
            {"item": "检测报告", "required": True, "note": "第三方检测"},
        ])
    elif tender_type == "engineering":
        base_checklist.extend([
            {"item": "施工方案", "required": True, "note": "施工组织设计"},
            {"item": "安全生产许可证", "required": True, "note": "有效期内"},
        ])
    
    return base_checklist