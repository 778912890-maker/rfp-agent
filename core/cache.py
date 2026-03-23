# core/cache.py
"""
缓存优化模块

借鉴 Streamlit RFP Analyzer 的 @st.cache_data 设计
减少重复 API 调用，降低成本

优化：
1. 分层缓存：文档级 → 章节级 → 查询级
2. 智能失效：只更新变化的部分
3. Token 节省：避免重复处理
"""

import streamlit as st
from functools import wraps
import hashlib
import pickle
from typing import Any, Callable, Optional, Dict
from pathlib import Path
import os
import logging
import time

logger = logging.getLogger(__name__)

# ==================== 统一导入处理 ====================
# 避免每个函数都重复执行

_PROJECT_ROOT = Path(__file__).parent.parent
_imports_done = False

def _ensure_imports():
    """确保模块已导入"""
    global _imports_done
    if not _imports_done:
        import sys
        if str(_PROJECT_ROOT) not in sys.path:
            sys.path.insert(0, str(_PROJECT_ROOT))
        _imports_done = True


# ==================== Token 统计 ====================

class TokenStats:
    """Token 使用统计"""
    
    def __init__(self):
        self.total_input = 0
        self.total_output = 0
        self.total_cost = 0.0
        self.calls = []
    
    def record(self, input_tokens: int, output_tokens: int, cost: float, model: str):
        """记录一次调用"""
        self.total_input += input_tokens
        self.total_output += output_tokens
        self.total_cost += cost
        self.calls.append({
            "time": time.time(),
            "input": input_tokens,
            "output": output_tokens,
            "cost": cost,
            "model": model
        })
    
    def get_summary(self) -> Dict:
        """获取摘要"""
        return {
            "total_input": self.total_input,
            "total_output": self.total_output,
            "total_cost": self.total_cost,
            "call_count": len(self.calls)
        }


# 全局 token 统计
_token_stats = TokenStats()

def get_token_stats() -> TokenStats:
    """获取 token 统计实例"""
    return _token_stats


# ==================== Streamlit 缓存 ====================

@st.cache_data(ttl=3600, show_spinner="解析文档中...")
def parse_document_cached(file_content: bytes, file_type: str, file_name: str = "") -> dict:
    """
    缓存文档解析结果
    
    Args:
        file_content: 文件内容（字节）
        file_type: 文件类型 (pdf, docx, txt)
        file_name: 文件名（用于日志）
    
    Returns:
        解析结果字典
    """
    _ensure_imports()
    
    from parser.document_parser import parse_document
    
    logger.info(f"解析文档: {file_name or 'unknown'}")
    
    try:
        result = parse_document(file_content, file_type)
        result["cached"] = True
        return result
    except Exception as e:
        logger.error(f"文档解析失败: {e}")
        return {
            "error": str(e),
            "cached": False
        }


@st.cache_data(ttl=86400, show_spinner="检索知识库...")
def search_knowledge_cached(query: str, company_id: str, top_k: int = 5) -> list:
    """
    缓存知识库检索结果
    
    相同查询 24 小时内不重复调用
    
    Args:
        query: 查询文本
        company_id: 公司 ID
        top_k: 返回结果数量
    
    Returns:
        检索结果列表
    """
    _ensure_imports()
    
    from knowledge_base import KnowledgeBase
    
    logger.info(f"检索知识库: {query[:50]}...")
    
    try:
        kb = KnowledgeBase(company_id)
        results = kb.search(query, top_k=top_k)
        return results
    except Exception as e:
        logger.error(f"知识库检索失败: {e}")
        return []


@st.cache_data(ttl=3600)
def extract_scoring_criteria_cached(file_hash: str, file_content: bytes) -> list:
    """
    缓存评分标准提取
    
    Args:
        file_hash: 文件哈希
        file_content: 文件内容
    
    Returns:
        评分标准列表
    """
    # 延迟导入
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).parent.parent))
    
    from smart_mapping import extract_scoring_criteria
    
    logger.info(f"提取评分标准: {file_hash[:8]}")
    
    try:
        criteria = extract_scoring_criteria(file_content)
        return criteria
    except Exception as e:
        logger.error(f"评分标准提取失败: {e}")
        return []


# ==================== 文件哈希缓存 ====================

def get_file_hash(file_content: bytes) -> str:
    """计算文件哈希"""
    return hashlib.md5(file_content).hexdigest()


def cache_by_file(func: Callable) -> Callable:
    """
    按文件哈希缓存的装饰器
    
    用法:
        @cache_by_file
        def process_file(file_content, *args, **kwargs):
            ...
    """
    @wraps(func)
    def wrapper(file_content: bytes, *args, **kwargs):
        # 计算文件哈希
        file_hash = get_file_hash(file_content)
        cache_key = f"{func.__name__}_{file_hash}"
        
        # 检查 session_state 缓存
        if "file_cache" not in st.session_state:
            st.session_state.file_cache = {}
        
        if cache_key in st.session_state.file_cache:
            logger.info(f"命中缓存: {func.__name__}")
            return st.session_state.file_cache[cache_key]
        
        # 执行函数
        result = func(file_content, *args, **kwargs)
        
        # 存入缓存
        st.session_state.file_cache[cache_key] = result
        logger.info(f"已缓存: {func.__name__}")
        
        return result
    
    return wrapper


# ==================== 磁盘缓存 ====================

class DiskCache:
    """
    磁盘缓存类
    
    用于缓存较大的结果，如解析后的文档
    """
    
    def __init__(self, cache_dir: str = "cache"):
        self.cache_dir = Path(cache_dir)
        self.cache_dir.mkdir(exist_ok=True)
    
    def _get_cache_path(self, key: str) -> Path:
        """获取缓存文件路径"""
        safe_key = hashlib.md5(key.encode()).hexdigest()
        return self.cache_dir / f"{safe_key}.pkl"
    
    def get(self, key: str) -> Optional[Any]:
        """获取缓存"""
        cache_path = self._get_cache_path(key)
        
        if cache_path.exists():
            try:
                with open(cache_path, "rb") as f:
                    return pickle.load(f)
            except Exception as e:
                logger.warning(f"读取缓存失败: {e}")
                return None
        
        return None
    
    def set(self, key: str, value: Any) -> None:
        """设置缓存"""
        cache_path = self._get_cache_path(key)
        
        try:
            with open(cache_path, "wb") as f:
                pickle.dump(value, f)
        except Exception as e:
            logger.warning(f"写入缓存失败: {e}")
    
    def clear(self) -> None:
        """清空缓存"""
        for cache_file in self.cache_dir.glob("*.pkl"):
            try:
                cache_file.unlink()
            except Exception as e:
                logger.warning(f"删除缓存失败: {e}")


# 全局磁盘缓存实例
_disk_cache = None

def get_disk_cache() -> DiskCache:
    """获取磁盘缓存实例"""
    global _disk_cache
    if _disk_cache is None:
        cache_dir = Path(__file__).parent.parent / "cache"
        _disk_cache = DiskCache(str(cache_dir))
    return _disk_cache


# ==================== 缓存统计 ====================

class CacheStats:
    """缓存统计"""
    
    def __init__(self):
        self.hits = 0
        self.misses = 0
    
    def record_hit(self):
        self.hits += 1
    
    def record_miss(self):
        self.misses += 1
    
    @property
    def hit_rate(self) -> float:
        total = self.hits + self.misses
        if total == 0:
            return 0.0
        return self.hits / total
    
    def to_display(self) -> str:
        return f"缓存命中率: {self.hit_rate:.1%} ({self.hits}/{self.hits + self.misses})"


# 全局缓存统计
_cache_stats = CacheStats()

def get_cache_stats() -> CacheStats:
    """获取缓存统计"""
    return _cache_stats