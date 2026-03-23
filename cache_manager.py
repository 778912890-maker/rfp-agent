# cache_manager.py - 缓存管理模块

"""
缓存策略：
1. 基于招标文件 hash 缓存解析结果
2. 缓存 LLM 应答，避免重复调用
3. 支持缓存过期和手动清理
"""

import os
import json
import hashlib
from pathlib import Path
from datetime import datetime, timedelta
from typing import Dict, Any, Optional
from dataclasses import dataclass, asdict


@dataclass
class CacheEntry:
    """缓存条目"""
    file_hash: str
    file_name: str
    created_at: str
    expires_at: str
    data: Dict[str, Any]
    model_used: str = ""
    api_calls: int = 0


class CacheManager:
    """缓存管理器"""

    def __init__(self, cache_dir: str = "./cache", expire_hours: int = 24):
        self.cache_dir = Path(cache_dir)
        self.cache_dir.mkdir(exist_ok=True)
        self.expire_hours = expire_hours
        self.index_file = self.cache_dir / "index.json"
        self._load_index()

    def _load_index(self):
        """加载缓存索引"""
        if self.index_file.exists():
            with open(self.index_file, 'r', encoding='utf-8') as f:
                self.index = json.load(f)
        else:
            self.index = {}

    def _save_index(self):
        """保存缓存索引"""
        with open(self.index_file, 'w', encoding='utf-8') as f:
            json.dump(self.index, f, ensure_ascii=False, indent=2)

    def _compute_hash(self, file_path: str) -> str:
        """计算文件 hash"""
        hasher = hashlib.md5()
        with open(file_path, 'rb') as f:
            while chunk := f.read(8192):
                hasher.update(chunk)
        return hasher.hexdigest()

    def get_cache_key(self, file_path: str, operation: str = "full") -> str:
        """生成缓存键"""
        file_hash = self._compute_hash(file_path)
        return f"{file_hash}_{operation}"

    def get(self, file_path: str, operation: str = "full") -> Optional[Dict]:
        """获取缓存"""
        cache_key = self.get_cache_key(file_path, operation)

        if cache_key not in self.index:
            return None

        entry_path = self.cache_dir / f"{cache_key}.json"
        if not entry_path.exists():
            return None

        with open(entry_path, 'r', encoding='utf-8') as f:
            entry = json.load(f)

        # 检查是否过期
        expires_at = datetime.fromisoformat(entry['expires_at'])
        if datetime.now() > expires_at:
            self.delete(file_path, operation)
            return None

        return entry['data']

    def set(
        self,
        file_path: str,
        data: Dict,
        operation: str = "full",
        model_used: str = "",
        api_calls: int = 0
    ):
        """设置缓存"""
        cache_key = self.get_cache_key(file_path, operation)
        file_hash = self._compute_hash(file_path)

        now = datetime.now()
        expires_at = now + timedelta(hours=self.expire_hours)

        entry = {
            'file_hash': file_hash,
            'file_name': os.path.basename(file_path),
            'created_at': now.isoformat(),
            'expires_at': expires_at.isoformat(),
            'data': data,
            'model_used': model_used,
            'api_calls': api_calls
        }

        # 保存缓存文件
        entry_path = self.cache_dir / f"{cache_key}.json"
        with open(entry_path, 'w', encoding='utf-8') as f:
            json.dump(entry, f, ensure_ascii=False, indent=2)

        # 更新索引
        self.index[cache_key] = {
            'file_name': os.path.basename(file_path),
            'created_at': now.isoformat(),
            'expires_at': expires_at.isoformat()
        }
        self._save_index()

    def delete(self, file_path: str, operation: str = "full"):
        """删除缓存"""
        cache_key = self.get_cache_key(file_path, operation)

        # 删除缓存文件
        entry_path = self.cache_dir / f"{cache_key}.json"
        if entry_path.exists():
            entry_path.unlink()

        # 更新索引
        if cache_key in self.index:
            del self.index[cache_key]
            self._save_index()

    def clear_expired(self):
        """清理过期缓存"""
        now = datetime.now()
        expired_keys = []

        for key, info in self.index.items():
            expires_at = datetime.fromisoformat(info['expires_at'])
            if now > expires_at:
                expired_keys.append(key)

        for key in expired_keys:
            entry_path = self.cache_dir / f"{key}.json"
            if entry_path.exists():
                entry_path.unlink()
            del self.index[key]

        if expired_keys:
            self._save_index()

        return len(expired_keys)

    def clear_all(self):
        """清空所有缓存"""
        for key in list(self.index.keys()):
            entry_path = self.cache_dir / f"{key}.json"
            if entry_path.exists():
                entry_path.unlink()

        self.index = {}
        self._save_index()

    def stats(self) -> Dict:
        """获取缓存统计"""
        total_size = 0
        for key in self.index:
            entry_path = self.cache_dir / f"{key}.json"
            if entry_path.exists():
                total_size += entry_path.stat().st_size

        return {
            'total_entries': len(self.index),
            'total_size_mb': round(total_size / 1024 / 1024, 2),
            'cache_dir': str(self.cache_dir),
            'expire_hours': self.expire_hours
        }


# ==================== 测试 ====================

def test_cache():
    """测试缓存功能"""
    cache = CacheManager()

    print("缓存统计:", cache.stats())

    # 测试文件
    test_file = "./sample_data/tenders/zhejiang_tender_2022.pdf"
    if os.path.exists(test_file):
        # 尝试获取缓存
        cached = cache.get(test_file, "parse")
        if cached:
            print(f"✅ 命中缓存: {test_file}")
            print(f"   内容预览: {str(cached)[:100]}...")
        else:
            print(f"❌ 未命中缓存: {test_file}")
            # 模拟设置缓存
            cache.set(test_file, {"test": "data"}, "parse")
            print("✅ 已设置缓存")
    else:
        print(f"测试文件不存在: {test_file}")

    print("\n缓存统计:", cache.stats())


if __name__ == "__main__":
    test_cache()