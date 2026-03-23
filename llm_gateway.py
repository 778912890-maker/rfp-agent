# llm_gateway.py - 多 LLM 网关

"""
多 LLM 支持：
1. 动态加载 & 热切换 - 不重启即可切换模型
2. 成本监控 & 限流 - 控制API调用成本
3. 本地模型支持 - 支持本地部署的大模型
"""

import os
import time
import json
import threading
from pathlib import Path
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Callable
from dataclasses import dataclass, field
from enum import Enum
import requests


# ==================== LLM 提供商配置 ====================

class LLMProvider(Enum):
    DEEPSEEK = "deepseek"
    OPENAI = "openai"
    AZURE = "azure"
    LOCAL = "local"
    CUSTOM = "custom"


@dataclass
class LLMConfig:
    """LLM 配置"""
    provider: LLMProvider
    model: str
    base_url: str
    api_key: str = ""
    max_tokens: int = 4096
    temperature: float = 0.7

    # 成本配置（元/百万token）
    input_price: float = 1.0
    output_price: float = 2.0

    # 限流配置
    rpm_limit: int = 60  # 每分钟请求数限制
    tpm_limit: int = 100000  # 每分钟token数限制

    # 重试配置
    max_retries: int = 3
    retry_delay: float = 1.0

    # 超时
    timeout: int = 120


# 预设配置
LLM_PRESETS = {
    "deepseek-chat": LLMConfig(
        provider=LLMProvider.DEEPSEEK,
        model="deepseek-chat",
        base_url="https://api.deepseek.com",
        input_price=1.0,
        output_price=2.0,
        rpm_limit=60
    ),
    "deepseek-reasoner": LLMConfig(
        provider=LLMProvider.DEEPSEEK,
        model="deepseek-reasoner",
        base_url="https://api.deepseek.com",
        input_price=4.0,
        output_price=16.0,
        rpm_limit=30
    ),
    "gpt-4o": LLMConfig(
        provider=LLMProvider.OPENAI,
        model="gpt-4o",
        base_url="https://api.openai.com",
        input_price=30.0,
        output_price=60.0,
        rpm_limit=500
    ),
    "gpt-4o-mini": LLMConfig(
        provider=LLMProvider.OPENAI,
        model="gpt-4o-mini",
        base_url="https://api.openai.com",
        input_price=1.5,
        output_price=6.0,
        rpm_limit=500
    ),
    "local-llama3": LLMConfig(
        provider=LLMProvider.LOCAL,
        model="llama3",
        base_url="http://localhost:11434",  # Ollama
        input_price=0,
        output_price=0,
        rpm_limit=1000
    ),
}


# ==================== 成本监控 ====================

@dataclass
class UsageRecord:
    """使用记录"""
    timestamp: str
    model: str
    input_tokens: int
    output_tokens: int
    cost_yuan: float
    latency_ms: float


class CostMonitor:
    """成本监控器"""

    def __init__(self, log_file: str = "./logs/llm_usage.jsonl"):
        self.log_file = Path(log_file)
        self.log_file.parent.mkdir(parents=True, exist_ok=True)

        self._lock = threading.Lock()
        self._hourly_usage: Dict[str, Dict] = {}  # 小时 -> 使用量
        self._daily_usage: Dict[str, Dict] = {}   # 日期 -> 使用量

    def record(self, usage: UsageRecord):
        """记录使用"""
        with self._lock:
            # 写入日志文件
            with open(self.log_file, "a", encoding="utf-8") as f:
                f.write(json.dumps(usage.__dict__, ensure_ascii=False) + "\n")

            # 更新统计
            hour_key = datetime.now().strftime("%Y-%m-%d %H:00")
            day_key = datetime.now().strftime("%Y-%m-%d")

            if hour_key not in self._hourly_usage:
                self._hourly_usage[hour_key] = {"calls": 0, "tokens": 0, "cost": 0}
            self._hourly_usage[hour_key]["calls"] += 1
            self._hourly_usage[hour_key]["tokens"] += usage.input_tokens + usage.output_tokens
            self._hourly_usage[hour_key]["cost"] += usage.cost_yuan

            if day_key not in self._daily_usage:
                self._daily_usage[day_key] = {"calls": 0, "tokens": 0, "cost": 0}
            self._daily_usage[day_key]["calls"] += 1
            self._daily_usage[day_key]["tokens"] += usage.input_tokens + usage.output_tokens
            self._daily_usage[day_key]["cost"] += usage.cost_yuan

    def get_hourly_stats(self) -> Dict:
        """获取小时统计"""
        with self._lock:
            return dict(self._hourly_usage)

    def get_daily_stats(self) -> Dict:
        """获取日统计"""
        with self._lock:
            return dict(self._daily_usage)

    def get_today_cost(self) -> float:
        """获取今日成本"""
        today = datetime.now().strftime("%Y-%m-%d")
        return self._daily_usage.get(today, {}).get("cost", 0)


# ==================== 限流器 ====================

class RateLimiter:
    """限流器 - 滑动窗口算法"""

    def __init__(self, rpm_limit: int = 60, tpm_limit: int = 100000):
        self.rpm_limit = rpm_limit
        self.tpm_limit = tpm_limit

        self._request_times: List[float] = []
        self._token_counts: List[tuple] = []  # (timestamp, tokens)
        self._lock = threading.Lock()

    def check(self, estimated_tokens: int = 1000) -> tuple:
        """
        检查是否可以请求

        Returns:
            (allowed, wait_seconds)
        """
        with self._lock:
            now = time.time()
            window_start = now - 60  # 1分钟窗口

            # 清理过期记录
            self._request_times = [t for t in self._request_times if t > window_start]
            self._token_counts = [(t, c) for t, c in self._token_counts if t > window_start]

            # 检查 RPM
            if len(self._request_times) >= self.rpm_limit:
                oldest = min(self._request_times)
                wait_time = oldest + 60 - now + 0.1
                return False, wait_time

            # 检查 TPM
            current_tokens = sum(c for _, c in self._token_counts)
            if current_tokens + estimated_tokens > self.tpm_limit:
                # 找到最早的记录
                if self._token_counts:
                    oldest = min(t for t, _ in self._token_counts)
                    wait_time = oldest + 60 - now + 0.1
                    return False, max(0, wait_time)

            return True, 0

    def record(self, tokens: int):
        """记录请求"""
        with self._lock:
            now = time.time()
            self._request_times.append(now)
            self._token_counts.append((now, tokens))


# ==================== LLM 网关 ====================

class LLMGateway:
    """
    LLM 网关 - 统一管理多个 LLM

    功能：
    - 动态加载 & 热切换
    - 成本监控
    - 限流
    - 重试机制
    - 本地模型支持
    """

    def __init__(self, default_model: str = "deepseek-chat"):
        self.configs: Dict[str, LLMConfig] = dict(LLM_PRESETS)
        self.current_model = default_model

        self.cost_monitor = CostMonitor()
        self.rate_limiters: Dict[str, RateLimiter] = {}

        self._model_switch_callbacks: List[Callable] = []

    def register_model(self, name: str, config: LLMConfig):
        """注册新模型（热加载）"""
        self.configs[name] = config
        print(f"✅ 已注册模型: {name}")

    def unregister_model(self, name: str):
        """注销模型"""
        if name in self.configs:
            del self.configs[name]
            print(f"✅ 已注销模型: {name}")

    def switch_model(self, name: str):
        """切换模型（热切换）"""
        if name not in self.configs:
            raise ValueError(f"模型不存在: {name}")

        old_model = self.current_model
        self.current_model = name

        # 触发回调
        for callback in self._model_switch_callbacks:
            callback(old_model, name)

        print(f"🔄 模型切换: {old_model} → {name}")

    def on_model_switch(self, callback: Callable):
        """注册模型切换回调"""
        self._model_switch_callbacks.append(callback)

    def _get_rate_limiter(self, model: str) -> RateLimiter:
        """获取限流器"""
        if model not in self.rate_limiters:
            config = self.configs.get(model)
            if config:
                self.rate_limiters[model] = RateLimiter(
                    rpm_limit=config.rpm_limit,
                    tpm_limit=config.tpm_limit
                )
            else:
                self.rate_limiters[model] = RateLimiter()
        return self.rate_limiters[model]

    def chat(
        self,
        messages: List[Dict],
        model: str = None,
        temperature: float = None,
        max_tokens: int = None,
        system_prompt: str = None
    ) -> Dict:
        """
        发送聊天请求

        Returns:
            {
                "content": 回复内容,
                "model": 使用的模型,
                "input_tokens": 输入token数,
                "output_tokens": 输出token数,
                "cost_yuan": 成本(元),
                "latency_ms": 延迟(毫秒)
            }
        """
        model = model or self.current_model
        config = self.configs.get(model)

        if not config:
            raise ValueError(f"模型配置不存在: {model}")

        # 限流检查
        limiter = self._get_rate_limiter(model)
        allowed, wait_time = limiter.check()
        if not allowed:
            print(f"⏳ 触发限流，等待 {wait_time:.1f} 秒...")
            time.sleep(wait_time)

        # 构建请求
        if system_prompt:
            messages = [{"role": "system", "content": system_prompt}] + messages

        start_time = time.time()

        # 发送请求
        try:
            response = self._call_api(config, messages, temperature, max_tokens)
        except Exception as e:
            # 重试
            for i in range(config.max_retries):
                print(f"⚠️ 请求失败，重试 {i+1}/{config.max_retries}...")
                time.sleep(config.retry_delay * (i + 1))
                try:
                    response = self._call_api(config, messages, temperature, max_tokens)
                    break
                except Exception as retry_e:
                    if i == config.max_retries - 1:
                        raise retry_e
            else:
                raise e

        latency_ms = (time.time() - start_time) * 1000

        # 解析响应
        result = self._parse_response(config, response)
        result["latency_ms"] = latency_ms

        # 记录使用
        usage = UsageRecord(
            timestamp=datetime.now().isoformat(),
            model=model,
            input_tokens=result["input_tokens"],
            output_tokens=result["output_tokens"],
            cost_yuan=result["cost_yuan"],
            latency_ms=latency_ms
        )
        self.cost_monitor.record(usage)
        limiter.record(result["input_tokens"] + result["output_tokens"])

        return result

    def _call_api(
        self,
        config: LLMConfig,
        messages: List[Dict],
        temperature: float = None,
        max_tokens: int = None
    ) -> Dict:
        """调用 API"""
        headers = {"Content-Type": "application/json"}

        if config.provider != LLMProvider.LOCAL:
            headers["Authorization"] = f"Bearer {config.api_key}"

        data = {
            "model": config.model,
            "messages": messages,
            "temperature": temperature or config.temperature,
            "max_tokens": max_tokens or config.max_tokens
        }

        # 根据提供商调整端点
        if config.provider == LLMProvider.LOCAL:
            # Ollama 格式
            url = f"{config.base_url}/api/chat"
            data = {
                "model": config.model,
                "messages": messages,
                "stream": False
            }
        else:
            url = f"{config.base_url}/v1/chat/completions"

        response = requests.post(
            url,
            headers=headers,
            json=data,
            timeout=config.timeout
        )
        response.raise_for_status()
        return response.json()

    def _parse_response(self, config: LLMConfig, response: Dict) -> Dict:
        """解析响应"""
        if config.provider == LLMProvider.LOCAL:
            # Ollama 格式
            content = response.get("message", {}).get("content", "")
            input_tokens = response.get("prompt_eval_count", 0)
            output_tokens = response.get("eval_count", 0)
        else:
            # OpenAI 格式
            content = response["choices"][0]["message"]["content"]
            usage = response.get("usage", {})
            input_tokens = usage.get("prompt_tokens", 0)
            output_tokens = usage.get("completion_tokens", 0)

        # 计算成本
        cost_yuan = (
            input_tokens * config.input_price / 1000000 +
            output_tokens * config.output_price / 1000000
        )

        return {
            "content": content,
            "model": config.model,
            "input_tokens": input_tokens,
            "output_tokens": output_tokens,
            "cost_yuan": cost_yuan
        }

    def get_stats(self) -> Dict:
        """获取统计信息"""
        return {
            "current_model": self.current_model,
            "available_models": list(self.configs.keys()),
            "today_cost": self.cost_monitor.get_today_cost(),
            "hourly_stats": self.cost_monitor.get_hourly_stats(),
            "daily_stats": self.cost_monitor.get_daily_stats()
        }


# ==================== 使用示例 ====================

def demo():
    """演示 LLM 网关"""
    gateway = LLMGateway()

    # 注册自定义模型
    gateway.register_model("my-custom", LLMConfig(
        provider=LLMProvider.CUSTOM,
        model="custom-model",
        base_url="https://my-llm-server.com",
        api_key="my-key",
        input_price=0.5,
        output_price=1.0
    ))

    # 查看可用模型
    print("=== 可用模型 ===")
    for name, config in gateway.configs.items():
        current = " ← 当前" if name == gateway.current_model else ""
        print(f"  - {name}: {config.provider.value}{current}")

    # 热切换
    print("\n=== 热切换测试 ===")

    def on_switch(old, new):
        print(f"  回调: 模型从 {old} 切换到 {new}")

    gateway.on_model_switch(on_switch)
    gateway.switch_model("deepseek-reasoner")

    # 查看统计
    print("\n=== 统计信息 ===")
    stats = gateway.get_stats()
    print(f"当前模型: {stats['current_model']}")
    print(f"今日成本: ¥{stats['today_cost']:.4f}")


if __name__ == "__main__":
    demo()