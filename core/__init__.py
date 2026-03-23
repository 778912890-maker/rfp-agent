# core/__init__.py
"""
核心能力模块

包含：
- confidence: 置信度评分
- cache: 缓存优化 + Token 统计
- config: 统一配置管理
- parallel: 并行处理工具
"""

from .confidence import ConfidenceScore, calculate_confidence, get_confidence_badge
from .cache import (
    cache_by_file,
    parse_document_cached,
    search_knowledge_cached,
    get_token_stats,
    get_cache_stats,
)
from .config import (
    config,
    get_llm_config,
    get_cache_config,
    get_workflow_config,
    LLMConfig,
)
from .parallel import (
    process_in_parallel,
    process_with_rate_limit,
    BatchProcessor,
)

__all__ = [
    # 置信度
    "ConfidenceScore",
    "calculate_confidence",
    "get_confidence_badge",
    # 缓存
    "cache_by_file",
    "parse_document_cached",
    "search_knowledge_cached",
    "get_token_stats",
    "get_cache_stats",
    # 配置
    "config",
    "get_llm_config",
    "get_cache_config",
    "get_workflow_config",
    "LLMConfig",
    # 并行
    "process_in_parallel",
    "process_with_rate_limit",
    "BatchProcessor",
]