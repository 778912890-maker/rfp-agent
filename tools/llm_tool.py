# tools/llm_tool.py
"""
LLM工具：调用大语言模型

功能：
- 生成应答
- 审核把关
- 文本处理
"""

import os
from typing import Dict, Any, Optional, List

from .base import BaseTool, ToolResult, ToolStatus, registry


class LLMGenerateTool(BaseTool):
    """LLM生成工具"""
    
    name = "llm_generate"
    description = "调用LLM生成文本"
    
    input_schema = {
        "required": ["prompt"],
        "properties": {
            "prompt": {"type": "string", "description": "提示词"},
            "system_prompt": {"type": "string", "description": "系统提示"},
            "model": {"type": "string", "description": "模型名称", "default": "deepseek-chat"},
            "temperature": {"type": "number", "default": 0.7},
            "max_tokens": {"type": "integer", "default": 4096}
        }
    }
    
    def __init__(self, config: Optional[Dict] = None):
        super().__init__(config)
        self.api_key = os.getenv("LLM_API_KEY", config.get("api_key", "") if config else "")
        self.base_url = os.getenv("LLM_BASE_URL", "https://api.deepseek.com")
    
    def run(self, input: Dict[str, Any]) -> ToolResult:
        """生成文本"""
        prompt = input.get("prompt", "")
        system_prompt = input.get("system_prompt", "")
        model = input.get("model", "deepseek-chat")
        temperature = input.get("temperature", 0.7)
        max_tokens = input.get("max_tokens", 4096)
        
        if not prompt:
            return ToolResult(
                status=ToolStatus.ERROR,
                error="提示词不能为空"
            )
        
        if not self.api_key:
            return ToolResult(
                status=ToolStatus.ERROR,
                error="未配置API Key"
            )
        
        try:
            import requests
            
            headers = {
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json"
            }
            
            messages = []
            if system_prompt:
                messages.append({"role": "system", "content": system_prompt})
            messages.append({"role": "user", "content": prompt})
            
            data = {
                "model": model,
                "messages": messages,
                "temperature": temperature,
                "max_tokens": max_tokens
            }
            
            response = requests.post(
                f"{self.base_url}/v1/chat/completions",
                headers=headers,
                json=data,
                timeout=120
            )
            response.raise_for_status()
            
            result = response.json()
            content = result["choices"][0]["message"]["content"]
            usage = result.get("usage", {})
            
            return ToolResult(
                status=ToolStatus.SUCCESS,
                data={
                    "content": content,
                    "model": model,
                    "usage": usage
                },
                metadata={
                    "input_tokens": usage.get("prompt_tokens", 0),
                    "output_tokens": usage.get("completion_tokens", 0)
                }
            )
        except Exception as e:
            return ToolResult(
                status=ToolStatus.ERROR,
                error=f"调用失败: {str(e)}"
            )


class LLMReviewTool(BaseTool):
    """LLM审核工具（使用reasoner模型）"""
    
    name = "llm_review"
    description = "使用专家模型审核内容"
    
    SYSTEM_PROMPT = """# 角色定位
你是一位资深的投标审核专家，拥有20年以上的政府采购项目评标经验。

# 审核重点
1. 内容完整性：是否遗漏关键信息？
2. 逻辑一致性：前后是否矛盾？
3. 风险识别：是否存在可能导致废标的问题？
4. 合规性：是否符合招标文件要求？

# 输出格式
## 审核结果：通过 / 需修改
## 发现的问题
1. [问题描述] - [严重程度] - [修改建议]
## 总体评分
内容质量：X/10
风险等级：低/中/高"""
    
    input_schema = {
        "required": ["content"],
        "properties": {
            "content": {"type": "string", "description": "待审核内容"},
            "context": {"type": "string", "description": "上下文信息"}
        }
    }
    
    def __init__(self, config: Optional[Dict] = None):
        super().__init__(config)
        self.api_key = os.getenv("LLM_API_KEY", "")
        self.base_url = os.getenv("LLM_BASE_URL", "https://api.deepseek.com")
    
    def run(self, input: Dict[str, Any]) -> ToolResult:
        """审核内容"""
        content = input.get("content", "")
        context = input.get("context", "")
        
        if not content:
            return ToolResult(
                status=ToolStatus.ERROR,
                error="待审核内容不能为空"
            )
        
        if not self.api_key:
            return ToolResult(
                status=ToolStatus.ERROR,
                error="未配置API Key"
            )
        
        try:
            import requests
            
            prompt = f"""# 待审核内容

{content}

{f'# 上下文信息\\n{context}' if context else ''}

请审核以上内容，找出问题并提出改进建议。"""
            
            headers = {
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json"
            }
            
            data = {
                "model": "deepseek-reasoner",
                "messages": [
                    {"role": "system", "content": self.SYSTEM_PROMPT},
                    {"role": "user", "content": prompt}
                ]
            }
            
            response = requests.post(
                f"{self.base_url}/v1/chat/completions",
                headers=headers,
                json=data,
                timeout=180
            )
            response.raise_for_status()
            
            result = response.json()
            review = result["choices"][0]["message"]["content"]
            
            return ToolResult(
                status=ToolStatus.SUCCESS,
                data={
                    "review": review,
                    "model": "deepseek-reasoner"
                }
            )
        except Exception as e:
            return ToolResult(
                status=ToolStatus.ERROR,
                error=f"审核失败: {str(e)}"
            )


# 注册工具
registry.register(LLMGenerateTool())
registry.register(LLMReviewTool())