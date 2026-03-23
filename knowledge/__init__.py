# knowledge/__init__.py
"""
知识库模块

三层架构：
1. 公司知识：产品、资质、案例、团队
2. 行业模板：技术/实施/运维模板
3. 历史标书：成功/失败案例 + 得分记录

特性：
- JSON Schema 元数据规范
- 多格式解析器（PDF/Word/HTML/Markdown）
- 统一预处理流程
- 可视化管理界面
- 知识图谱支持
"""

from .layered_kb import (
    KnowledgeLayer,
    ContentType,
    DocumentFormat,
    KnowledgeMetadata,
    KnowledgeChunk,
    BaseParser,
    PDFParser,
    WordParser,
    HTMLParser,
    ParserFactory,
    LayeredKnowledgeBase,
    SimpleKnowledgeGraph,
    create_layered_kb,
    import_company_knowledge
)

from .schema import (
    KNOWLEDGE_METADATA_SCHEMA,
    validate_metadata,
    get_schema_documentation,
    COMPANY_METADATA_SCHEMA,
    TEMPLATE_METADATA_SCHEMA,
    HISTORICAL_METADATA_SCHEMA
)

from .processor import (
    DocumentProcessor,
    TextSplitter,
    SemanticSplitter,
    SectionExtractor,
    MetadataEnricher,
    ProcessedDocument,
    process_document,
    batch_process
)

from .ui import (
    st_knowledge_manager,
    st_upload_page,
    st_metadata_editor,
    st_search_page,
    st_stats_page
)

__all__ = [
    # 枚举
    'KnowledgeLayer',
    'ContentType',
    'DocumentFormat',
    
    # 数据模型
    'KnowledgeMetadata',
    'KnowledgeChunk',
    'ProcessedDocument',
    
    # Schema
    'KNOWLEDGE_METADATA_SCHEMA',
    'validate_metadata',
    'get_schema_documentation',
    
    # 解析器
    'BaseParser',
    'PDFParser',
    'WordParser',
    'HTMLParser',
    'ParserFactory',
    
    # 处理器
    'DocumentProcessor',
    'SemanticSplitter',
    'SectionExtractor',
    'MetadataEnricher',
    'process_document',
    'batch_process',
    
    # 知识库
    'LayeredKnowledgeBase',
    'SimpleKnowledgeGraph',
    
    # UI
    'st_knowledge_manager',
    
    # 便捷函数
    'create_layered_kb',
    'import_company_knowledge'
]