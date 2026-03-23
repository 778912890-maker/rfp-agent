# agent/dialog.py
"""
对话管理：管理多轮对话状态

功能：
- 会话创建和管理
- 状态持久化
- 对话历史记录
"""

import json
import time
from pathlib import Path
from typing import Dict, Any, Optional, List
from dataclasses import dataclass, field, asdict
from datetime import datetime
from enum import Enum


class SessionState(Enum):
    """会话状态"""
    ACTIVE = "active"
    IDLE = "idle"
    CLOSED = "closed"


@dataclass
class Message:
    """消息"""
    role: str  # user / assistant / system
    content: str
    timestamp: float = field(default_factory=time.time)
    metadata: Dict[str, Any] = field(default_factory=dict)
    
    def to_dict(self) -> Dict:
        return {
            "role": self.role,
            "content": self.content,
            "timestamp": self.timestamp,
            "metadata": self.metadata
        }


@dataclass
class Session:
    """会话"""
    session_id: str
    user_id: str = "default"
    company_id: str = "default"
    state: str = SessionState.ACTIVE.value
    created_at: float = field(default_factory=time.time)
    updated_at: float = field(default_factory=time.time)
    messages: List[Dict] = field(default_factory=list)
    context: Dict[str, Any] = field(default_factory=dict)
    
    def add_message(self, role: str, content: str, metadata: Dict = None):
        """添加消息"""
        self.messages.append({
            "role": role,
            "content": content,
            "timestamp": time.time(),
            "metadata": metadata or {}
        })
        self.updated_at = time.time()
    
    def get_last_user_message(self) -> Optional[Dict]:
        """获取最后一条用户消息"""
        for msg in reversed(self.messages):
            if msg["role"] == "user":
                return msg
        return None
    
    def get_context(self, key: str, default: Any = None) -> Any:
        """获取上下文"""
        return self.context.get(key, default)
    
    def set_context(self, key: str, value: Any):
        """设置上下文"""
        self.context[key] = value
        self.updated_at = time.time()
    
    def to_dict(self) -> Dict:
        return {
            "session_id": self.session_id,
            "user_id": self.user_id,
            "company_id": self.company_id,
            "state": self.state,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "messages": self.messages,
            "context": self.context
        }
    
    @classmethod
    def from_dict(cls, data: Dict) -> 'Session':
        return cls(
            session_id=data["session_id"],
            user_id=data.get("user_id", "default"),
            company_id=data.get("company_id", "default"),
            state=data.get("state", SessionState.ACTIVE.value),
            created_at=data.get("created_at", time.time()),
            updated_at=data.get("updated_at", time.time()),
            messages=data.get("messages", []),
            context=data.get("context", {})
        )


class DialogManager:
    """
    对话管理器
    
    管理用户会话，支持会话创建、获取、更新和持久化
    """
    
    def __init__(self, storage_dir: str = "./sessions"):
        self.storage_dir = Path(storage_dir)
        self.storage_dir.mkdir(parents=True, exist_ok=True)
        self._cache: Dict[str, Session] = {}
    
    def create_session(
        self, 
        session_id: str = None,
        user_id: str = "default",
        company_id: str = "default"
    ) -> Session:
        """
        创建新会话
        
        Args:
            session_id: 会话ID（不提供则自动生成）
            user_id: 用户ID
            company_id: 公司ID
        
        Returns:
            新创建的会话
        """
        if not session_id:
            session_id = f"session_{int(time.time() * 1000)}"
        
        session = Session(
            session_id=session_id,
            user_id=user_id,
            company_id=company_id
        )
        
        self._cache[session_id] = session
        self._save_session(session)
        
        return session
    
    def get_session(self, session_id: str) -> Optional[Session]:
        """
        获取会话
        
        Args:
            session_id: 会话ID
        
        Returns:
            会话对象，不存在则返回 None
        """
        # 先从缓存获取
        if session_id in self._cache:
            return self._cache[session_id]
        
        # 从文件加载
        session = self._load_session(session_id)
        if session:
            self._cache[session_id] = session
        
        return session
    
    def get_or_create(
        self, 
        session_id: str = None,
        user_id: str = "default",
        company_id: str = "default"
    ) -> Session:
        """获取或创建会话"""
        if session_id:
            session = self.get_session(session_id)
            if session:
                return session
        
        return self.create_session(session_id, user_id, company_id)
    
    def update_session(self, session: Session):
        """更新会话"""
        session.updated_at = time.time()
        self._cache[session.session_id] = session
        self._save_session(session)
    
    def close_session(self, session_id: str):
        """关闭会话"""
        session = self.get_session(session_id)
        if session:
            session.state = SessionState.CLOSED.value
            self.update_session(session)
    
    def list_sessions(self, user_id: str = None) -> List[Session]:
        """列出会话"""
        sessions = []
        
        for file_path in self.storage_dir.glob("*.json"):
            try:
                with open(file_path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                session = Session.from_dict(data)
                
                if user_id and session.user_id != user_id:
                    continue
                
                sessions.append(session)
            except:
                continue
        
        return sorted(sessions, key=lambda s: s.updated_at, reverse=True)
    
    def _save_session(self, session: Session):
        """保存会话到文件"""
        file_path = self.storage_dir / f"{session.session_id}.json"
        with open(file_path, "w", encoding="utf-8") as f:
            json.dump(session.to_dict(), f, ensure_ascii=False, indent=2)
    
    def _load_session(self, session_id: str) -> Optional[Session]:
        """从文件加载会话"""
        file_path = self.storage_dir / f"{session_id}.json"
        
        if not file_path.exists():
            return None
        
        try:
            with open(file_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            return Session.from_dict(data)
        except:
            return None
    
    def clear_old_sessions(self, max_age_hours: int = 24):
        """清理过期会话"""
        cutoff = time.time() - (max_age_hours * 3600)
        
        for file_path in self.storage_dir.glob("*.json"):
            try:
                with open(file_path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                
                if data.get("updated_at", 0) < cutoff:
                    file_path.unlink()
                    
                    if data["session_id"] in self._cache:
                        del self._cache[data["session_id"]]
            except:
                continue


# ==================== 测试 ====================

def test_dialog_manager():
    """测试对话管理"""
    manager = DialogManager("./test_sessions")
    
    print("=== 对话管理测试 ===")
    
    # 创建会话
    session = manager.create_session(user_id="user_001", company_id="company_a")
    print(f"\n创建会话: {session.session_id}")
    
    # 添加消息
    session.add_message("user", "帮我处理招标文件")
    session.add_message("assistant", "好的，请上传招标文件")
    manager.update_session(session)
    
    # 获取会话
    loaded = manager.get_session(session.session_id)
    print(f"消息数量: {len(loaded.messages)}")
    print(f"最后消息: {loaded.messages[-1]['content']}")
    
    # 清理测试
    import shutil
    shutil.rmtree("./test_sessions", ignore_errors=True)
    print("\n✅ 测试完成")


if __name__ == "__main__":
    test_dialog_manager()