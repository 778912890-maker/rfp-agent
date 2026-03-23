# agent/agent.py
"""
RFP Agent：智能应答代理

整合：
- 意图识别
- 对话管理
- 执行引擎
"""

import sys
from pathlib import Path
from typing import Dict, Any, Optional

sys.path.insert(0, str(Path(__file__).parent.parent))

from agent.intent import IntentRecognizer, RecognizedIntent
from agent.dialog import DialogManager, Session
from agent.executor import Executor


class RFPAgent:
    """
    RFP 智能应答 Agent
    
    主入口类，协调各个模块完成用户请求
    """
    
    def __init__(
        self,
        sessions_dir: str = "./sessions",
        default_company_id: str = "default"
    ):
        """
        初始化 Agent
        
        Args:
            sessions_dir: 会话存储目录
            default_company_id: 默认公司ID
        """
        self.intent_recognizer = IntentRecognizer()
        self.dialog_manager = DialogManager(sessions_dir)
        self.executor = Executor()
        self.default_company_id = default_company_id
    
    def process(
        self,
        user_input: str,
        session_id: Optional[str] = None,
        user_id: str = "default",
        company_id: Optional[str] = None,
        context: Optional[Dict] = None
    ) -> Dict[str, Any]:
        """
        处理用户输入
        
        Args:
            user_input: 用户输入文本
            session_id: 会话ID（可选，不提供则创建新会话）
            user_id: 用户ID
            company_id: 公司ID
            context: 额外上下文
        
        Returns:
            {
                "success": bool,
                "message": str,  # 回复给用户的消息
                "data": dict,    # 详细数据
                "session_id": str # 会话ID
            }
        """
        # 获取或创建会话
        company_id = company_id or self.default_company_id
        session = self.dialog_manager.get_or_create(
            session_id=session_id,
            user_id=user_id,
            company_id=company_id
        )
        
        # 合并上下文
        if context:
            for key, value in context.items():
                session.set_context(key, value)
        
        # 记录用户消息
        session.add_message("user", user_input)
        
        # 1. 意图识别
        recognized = self.intent_recognizer.recognize(
            user_input, 
            context=session.context
        )
        
        # 2. 执行
        result = self.executor.execute(recognized, session)
        
        # 3. 记录回复
        session.add_message(
            "assistant", 
            result["message"],
            metadata={"intent": recognized.intent.value, "success": result["success"]}
        )
        
        # 4. 更新会话
        self.dialog_manager.update_session(session)
        
        return {
            **result,
            "session_id": session.session_id,
            "intent": recognized.intent.value
        }
    
    def upload_file(
        self,
        file_path: str,
        session_id: Optional[str] = None,
        user_id: str = "default",
        company_id: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        上传文件
        
        Args:
            file_path: 文件路径
            session_id: 会话ID
            user_id: 用户ID
            company_id: 公司ID
        
        Returns:
            上传结果
        """
        company_id = company_id or self.default_company_id
        session = self.dialog_manager.get_or_create(
            session_id=session_id,
            user_id=user_id,
            company_id=company_id
        )
        
        # 保存文件路径到上下文
        session.set_context("uploaded_file", file_path)
        
        # 获取文件信息
        path = Path(file_path)
        file_name = path.name
        file_size = path.stat().st_size if path.exists() else 0
        
        session.add_message("user", f"[上传文件: {file_name}]")
        session.add_message("assistant", f"文件已上传: {file_name} ({file_size / 1024:.1f} KB)")
        
        self.dialog_manager.update_session(session)
        
        return {
            "success": True,
            "message": f"文件已上传: {file_name}",
            "data": {
                "file_path": file_path,
                "file_name": file_name,
                "file_size_kb": file_size / 1024
            },
            "session_id": session.session_id
        }
    
    def set_config(
        self,
        session_id: str,
        config: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        设置会话配置
        
        Args:
            session_id: 会话ID
            config: 配置项（enable_review, max_items, model 等）
        
        Returns:
            配置结果
        """
        session = self.dialog_manager.get_session(session_id)
        
        if not session:
            return {
                "success": False,
                "message": "会话不存在"
            }
        
        for key, value in config.items():
            session.set_context(key, value)
        
        self.dialog_manager.update_session(session)
        
        return {
            "success": True,
            "message": "配置已更新",
            "data": config
        }
    
    def get_session(self, session_id: str) -> Optional[Session]:
        """获取会话"""
        return self.dialog_manager.get_session(session_id)
    
    def get_history(
        self,
        session_id: str,
        limit: int = 10
    ) -> list:
        """获取对话历史"""
        session = self.dialog_manager.get_session(session_id)
        
        if not session:
            return []
        
        return session.messages[-limit:]


# ==================== 测试 ====================

def test_agent():
    """测试 Agent"""
    print("="*50)
    print("RFP Agent 测试")
    print("="*50)
    
    agent = RFPAgent(sessions_dir="./test_sessions")
    
    # 测试意图识别
    print("\n1. 测试意图识别...")
    result = agent.process("我们做过智慧城市项目吗？")
    print(f"   意图: {result.get('intent')}")
    print(f"   回复: {result.get('message')}")
    
    # 测试帮助
    print("\n2. 测试帮助...")
    result = agent.process("这个怎么用？")
    print(f"   意图: {result.get('intent')}")
    print(f"   回复: {result.get('message')[:100]}...")
    
    # 测试统计
    print("\n3. 测试统计...")
    result = agent.process("看看统计信息")
    print(f"   意图: {result.get('intent')}")
    print(f"   回复: {result.get('message')}")
    print(f"   数据: {result.get('data')}")
    
    # 清理
    import shutil
    shutil.rmtree("./test_sessions", ignore_errors=True)
    
    print("\n✅ Agent 测试完成")


if __name__ == "__main__":
    test_agent()