# tools/base.py
"""
工具基类：定义标准化工具接口

所有工具必须继承 BaseTool，实现 run() 方法
"""

from abc import ABC, abstractmethod
from typing import Dict, Any, Optional, List
from dataclasses import dataclass, field
from enum import Enum


class ToolStatus(Enum):
    """工具执行状态"""
    SUCCESS = "success"
    ERROR = "error"
    PARTIAL = "partial"  # 部分成功


@dataclass
class ToolResult:
    """工具执行结果"""
    status: ToolStatus
    data: Dict[str, Any] = field(default_factory=dict)
    error: Optional[str] = None
    metadata: Dict[str, Any] = field(default_factory=dict)  # 执行元数据
    
    @property
    def is_success(self) -> bool:
        return self.status == ToolStatus.SUCCESS
    
    def to_dict(self) -> Dict:
        return {
            "status": self.status.value,
            "data": self.data,
            "error": self.error,
            "metadata": self.metadata
        }


class BaseTool(ABC):
    """
    工具基类
    
    所有工具必须继承此类并实现 run() 方法
    
    使用示例:
        class MyTool(BaseTool):
            name = "my_tool"
            description = "我的工具"
            
            def run(self, input: Dict) -> ToolResult:
                # 实现具体逻辑
                result = do_something(input)
                return ToolResult(
                    status=ToolStatus.SUCCESS,
                    data={"result": result}
                )
    """
    
    # 工具名称（子类必须覆盖）
    name: str = "base_tool"
    
    # 工具描述
    description: str = "基础工具"
    
    # 输入参数说明
    input_schema: Dict[str, Any] = {}
    
    # 输出参数说明
    output_schema: Dict[str, Any] = {}
    
    def __init__(self, config: Optional[Dict] = None):
        """
        初始化工具
        
        Args:
            config: 工具配置
        """
        self.config = config or {}
        self._validate_config()
    
    def _validate_config(self):
        """验证配置（子类可覆盖）"""
        pass
    
    @abstractmethod
    def run(self, input: Dict[str, Any]) -> ToolResult:
        """
        执行工具
        
        Args:
            input: 输入参数
        
        Returns:
            ToolResult: 执行结果
        """
        pass
    
    def validate_input(self, input: Dict[str, Any]) -> bool:
        """
        验证输入参数
        
        Args:
            input: 输入参数
        
        Returns:
            bool: 是否有效
        """
        if not self.input_schema:
            return True
        
        # 检查必需参数
        required = self.input_schema.get("required", [])
        for param in required:
            if param not in input:
                return False
        
        return True
    
    def __call__(self, input: Dict[str, Any]) -> ToolResult:
        """使工具可调用"""
        if not self.validate_input(input):
            return ToolResult(
                status=ToolStatus.ERROR,
                error=f"输入参数验证失败，需要: {self.input_schema.get('required', [])}"
            )
        return self.run(input)
    
    def __repr__(self) -> str:
        return f"<{self.__class__.__name__} name='{self.name}'>"


class ToolRegistry:
    """
    工具注册表
    
    管理所有可用工具，支持动态注册和查找
    """
    
    def __init__(self):
        self._tools: Dict[str, BaseTool] = {}
    
    def register(self, tool: BaseTool):
        """注册工具"""
        self._tools[tool.name] = tool
    
    def get(self, name: str) -> Optional[BaseTool]:
        """获取工具"""
        return self._tools.get(name)
    
    def list_tools(self) -> List[str]:
        """列出所有工具"""
        return list(self._tools.keys())
    
    def execute(self, name: str, input: Dict) -> ToolResult:
        """执行指定工具"""
        tool = self.get(name)
        if not tool:
            return ToolResult(
                status=ToolStatus.ERROR,
                error=f"工具不存在: {name}"
            )
        return tool(input)


# 全局工具注册表
registry = ToolRegistry()