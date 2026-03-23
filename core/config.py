# core/config.py
"""
统一配置管理

将分散的配置集中管理，提高可维护性
"""

import os
from pathlib import Path
from dataclasses import dataclass, field
from typing import Dict, List, Optional
import json


# ==================== 项目路径 ====================

PROJECT_ROOT = Path(__file__).parent.parent
CACHE_DIR = PROJECT_ROOT / "cache"
KNOWLEDGE_DIR = PROJECT_ROOT / "knowledge"
UPLOADS_DIR = PROJECT_ROOT / "uploads"
DRAFTS_DIR = PROJECT_ROOT / "drafts"


# ==================== LLM 配置 ====================

@dataclass
class LLMConfig:
    """LLM 配置"""
    model: str
    base_url: str
    api_key: str
    max_tokens: int = 4096
    temperature: float = 0.7
    
    # 成本（元/百万 token）
    input_price: float = 1.0
    output_price: float = 2.0
    
    # 限流
    rpm_limit: int = 60  # 每分钟请求数


# 预设模型配置
LLM_PRESETS: Dict[str, LLMConfig] = {
    "deepseek-chat": LLMConfig(
        model="deepseek-chat",
        base_url="https://api.deepseek.com",
        api_key=os.getenv("DEEPSEEK_API_KEY", "sk-ebf5effc570548058f0b5bfdcd2d3d5d"),
        input_price=1.0,
        output_price=2.0,
        rpm_limit=60
    ),
    "deepseek-reasoner": LLMConfig(
        model="deepseek-reasoner",
        base_url="https://api.deepseek.com",
        api_key=os.getenv("DEEPSEEK_API_KEY", "sk-ebf5effc570548058f0b5bfdcd2d3d5d"),
        input_price=4.0,
        output_price=16.0,
        rpm_limit=30
    ),
}


# ==================== 缓存配置 ====================

@dataclass
class CacheConfig:
    """缓存配置"""
    enabled: bool = True
    document_ttl: int = 3600      # 文档缓存 1 小时
    knowledge_ttl: int = 86400    # 知识库缓存 24 小时
    max_cache_size: int = 100     # 最大缓存条目数


# ==================== 工作流配置 ====================

@dataclass
class WorkflowConfig:
    """工作流配置"""
    max_items: int = 15           # 最大处理项数
    max_review_attempts: int = 3  # 最大审核次数
    enable_review: bool = False   # 是否启用审核
    enable_cache: bool = True     # 是否启用缓存


# ==================== 废标检测配置 ====================

@dataclass
class DisqualificationConfig:
    """废标检测配置"""
    # 强制资质关键词
    mandatory_qualifications: List[str] = field(default_factory=lambda: [
        "营业执照",
        "资质证书",
        "安全生产许可证",
        "ISO9001",
        "ISO27001",
        "CMMI",
        "高新技术企业",
    ])
    
    # 必须响应的文档
    required_documents: List[str] = field(default_factory=lambda: [
        "投标函",
        "法定代表人授权书",
        "投标承诺书",
        "报价一览表",
        "技术方案",
        "实施方案",
    ])
    
    # 签章关键词
    seal_keywords: List[str] = field(default_factory=lambda: [
        "盖章",
        "签字",
        "法定代表人",
        "授权代表",
        "公章",
    ])


# ==================== 全局配置实例 ====================

class Config:
    """全局配置"""
    
    def __init__(self):
        self.llm = LLM_PRESETS
        self.cache = CacheConfig()
        self.workflow = WorkflowConfig()
        self.disqualification = DisqualificationConfig()
    
    def get_llm(self, model: str) -> Optional[LLMConfig]:
        """获取 LLM 配置"""
        return self.llm.get(model)
    
    def set_workflow(self, **kwargs):
        """设置工作流配置"""
        for key, value in kwargs.items():
            if hasattr(self.workflow, key):
                setattr(self.workflow, key, value)
    
    def to_dict(self) -> dict:
        """转换为字典"""
        return {
            "cache": {
                "enabled": self.cache.enabled,
                "document_ttl": self.cache.document_ttl,
            },
            "workflow": {
                "max_items": self.workflow.max_items,
                "max_review_attempts": self.workflow.max_review_attempts,
            }
        }


# 全局配置实例
config = Config()


# ==================== 便捷函数 ====================

def get_llm_config(model: str = "deepseek-chat") -> LLMConfig:
    """获取 LLM 配置"""
    llm_config = config.get_llm(model)
    if not llm_config:
        raise ValueError(f"未知的模型: {model}")
    return llm_config


def get_cache_config() -> CacheConfig:
    """获取缓存配置"""
    return config.cache


def get_workflow_config() -> WorkflowConfig:
    """获取工作流配置"""
    return config.workflow