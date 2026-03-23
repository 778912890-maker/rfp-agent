# parser/table_detection/__init__.py
"""
表格检测模块：多策略表格识别

策略优先级：
1. PyMuPDF find_tables() - 标准PDF表格
2. pdfplumber - 复杂表格  
3. Table Detection (视觉模型) - 扫描版PDF

增强功能：
- 表格结构解析
- 评分表专项识别
- 人工校验接口
"""

from .detector import TableDetector, DetectionResult, TableBounds
from .strategies import PyMuPDFStrategy, PDFPlumberStrategy, TableDetectionStrategy
from .enhanced_parser import (
    EnhancedTableParser,
    ScoringTableExtractor,
    StructuredTable,
    ScoringTableResult,
    TableType,
    extract_scoring_tables
)
from .manual_verify import (
    ManualVerificationHelper,
    VerificationResult,
    st_table_verification,
    export_scoring_template,
    import_manual_scoring
)

__all__ = [
    # 基础检测
    'TableDetector',
    'DetectionResult',
    'TableBounds',
    
    # 策略
    'PyMuPDFStrategy',
    'PDFPlumberStrategy',
    'TableDetectionStrategy',
    
    # 增强解析
    'EnhancedTableParser',
    'ScoringTableExtractor',
    'StructuredTable',
    'ScoringTableResult',
    'TableType',
    'extract_scoring_tables',
    
    # 人工校验
    'ManualVerificationHelper',
    'VerificationResult',
    'st_table_verification',
    'export_scoring_template',
    'import_manual_scoring'
]