# agent/agents/optimizer/rewrite_engine.py
"""
重写引擎：执行内容改写

支持的优化方向：
1. 内容增强：增加案例、架构、技术细节
2. 结构优化：调整章节顺序、突出评分重点
3. 关键词优化：覆盖 RFP 关键术语
"""

from typing import Dict, List, Optional
from dataclasses import dataclass
import logging

logger = logging.getLogger(__name__)


@dataclass
class RewriteResult:
    """重写结果"""
    original: str
    rewritten: str
    strategy: str
    improvements: List[str]
    tokens_used: int = 0


class RewriteEngine:
    """
    重写引擎
    
    根据策略执行内容改写
    """
    
    def __init__(self, llm_client=None):
        """
        初始化
        
        Args:
            llm_client: LLM 客户端（可选，默认使用 registry）
        """
        self.llm_client = llm_client
    
    def rewrite(
        self,
        content: str,
        strategy,
        context: Dict = None
    ) -> RewriteResult:
        """
        执行重写
        
        Args:
            content: 原始内容
            strategy: 优化策略
            context: 上下文信息
        
        Returns:
            RewriteResult: 重写结果
        """
        from .strategy_selector import OptimizationStrategy
        
        # 根据策略选择重写方法
        strategy_map = {
            OptimizationStrategy.ADD_CASE: self._add_case,
            OptimizationStrategy.ADD_ARCHITECTURE: self._add_architecture,
            OptimizationStrategy.ADD_TECH_DETAIL: self._add_tech_detail,
            OptimizationStrategy.ADD_DATA: self._add_data,
            OptimizationStrategy.INSERT_KEYWORDS: self._insert_keywords,
            OptimizationStrategy.REORDER_SECTIONS: self._reorder_sections,
            OptimizationStrategy.HIGHLIGHT_KEY: self._highlight_key,
            OptimizationStrategy.FULL_REWRITE: self._full_rewrite,
            OptimizationStrategy.ITERATIVE_REFINE: self._iterative_refine,
        }
        
        handler = strategy_map.get(strategy, self._default_rewrite)
        
        return handler(content, context or {})
    
    # ==================== 内容增强策略 ====================
    
    def _add_case(self, content: str, context: Dict) -> RewriteResult:
        """添加案例支撑"""
        relevant_cases = context.get("relevant_cases", [])
        criterion = context.get("criterion", {})
        
        # 构建案例上下文
        case_context = ""
        if relevant_cases:
            case_context = "\n\n参考案例：\n" + "\n".join([
                f"- {c.get('text', '')[:200]}"
                for c in relevant_cases[:2]
            ])
        
        prompt = f"""# 原始内容
{content}

# 任务
在保持原有内容的基础上，添加相关的成功案例支撑。
{case_context}

# 要求
1. 选择与「{criterion.get('item', '')}」相关的案例
2. 案例描述要具体，包含项目名称、客户、成果
3. 自然融入原文，不要生硬插入

# 输出
输出优化后的完整内容。"""
        
        result = self._call_llm(prompt)
        
        return RewriteResult(
            original=content,
            rewritten=result,
            strategy="add_case",
            improvements=["添加成功案例支撑"]
        )
    
    def _add_architecture(self, content: str, context: Dict) -> RewriteResult:
        """添加技术架构说明"""
        criterion = context.get("criterion", {})
        
        prompt = f"""# 原始内容
{content}

# 任务
在原有内容基础上，补充技术架构说明。

# 要求
1. 描述系统整体架构（如：微服务、分层架构等）
2. 说明关键技术选型和理由
3. 可以用文字描述架构图的内容
4. 保持与「{criterion.get('item', '')}」的相关性

# 输出
输出优化后的完整内容。"""
        
        result = self._call_llm(prompt)
        
        return RewriteResult(
            original=content,
            rewritten=result,
            strategy="add_architecture",
            improvements=["添加技术架构说明"]
        )
    
    def _add_tech_detail(self, content: str, context: Dict) -> RewriteResult:
        """添加技术细节"""
        criterion = context.get("criterion", {})
        
        prompt = f"""# 原始内容
{content}

# 任务
在原有内容基础上，补充技术实现细节。

# 要求
1. 添加具体的技术方案描述
2. 包含关键技术参数、指标
3. 说明技术难点和解决方案
4. 与「{criterion.get('item', '')}」评分要求对应

# 输出
输出优化后的完整内容。"""
        
        result = self._call_llm(prompt)
        
        return RewriteResult(
            original=content,
            rewritten=result,
            strategy="add_tech_detail",
            improvements=["补充技术实现细节"]
        )
    
    def _add_data(self, content: str, context: Dict) -> RewriteResult:
        """添加数据支撑"""
        prompt = f"""# 原始内容
{content}

# 任务
在原有内容基础上，添加量化数据支撑。

# 要求
1. 添加具体的数字、指标
2. 可以是性能数据、成功率、覆盖范围等
3. 数据要合理、可信
4. 用数据增强说服力

# 输出
输出优化后的完整内容。"""
        
        result = self._call_llm(prompt)
        
        return RewriteResult(
            original=content,
            rewritten=result,
            strategy="add_data",
            improvements=["添加量化数据支撑"]
        )
    
    # ==================== 结构优化策略 ====================
    
    def _reorder_sections(self, content: str, context: Dict) -> RewriteResult:
        """重排章节顺序"""
        criteria = context.get("criteria", [])
        
        # 获取高分值项
        high_score_items = sorted(
            criteria, 
            key=lambda c: c.get("max_score", 0), 
            reverse=True
        )[:3]
        
        high_score_names = [c.get("item", "") for c in high_score_items]
        
        prompt = f"""# 原始内容
{content}

# 任务
调整内容结构，将高分值评分项的内容放到前面突出位置。

# 重点评分项（高分优先）
{', '.join(high_score_names)}

# 要求
1. 重新组织段落顺序
2. 高分项内容放在前面
3. 保持内容完整性
4. 增加清晰的章节标题

# 输出
输出优化后的完整内容。"""
        
        result = self._call_llm(prompt)
        
        return RewriteResult(
            original=content,
            rewritten=result,
            strategy="reorder_sections",
            improvements=["调整章节顺序，突出重点"]
        )
    
    def _highlight_key(self, content: str, context: Dict) -> RewriteResult:
        """突出评分重点"""
        criterion = context.get("criterion", {})
        
        prompt = f"""# 原始内容
{content}

# 评分标准
{criterion.get('description', '')}

# 任务
突出内容中与评分标准相关的关键点。

# 要求
1. 将与评分标准直接相关的内容加粗或标注
2. 确保评分点清晰可见
3. 不要改变原有内容

# 输出
输出优化后的内容（使用 **文本** 表示加粗）。"""
        
        result = self._call_llm(prompt)
        
        return RewriteResult(
            original=content,
            rewritten=result,
            strategy="highlight_key",
            improvements=["标注评分关键点"]
        )
    
    # ==================== 关键词优化策略 ====================
    
    def _insert_keywords(self, content: str, context: Dict) -> RewriteResult:
        """插入关键词"""
        gap = context.get("gap", {})
        missing_keywords = gap.metadata.get("missing_keywords", [])
        
        if not missing_keywords:
            return RewriteResult(
                original=content,
                rewritten=content,
                strategy="insert_keywords",
                improvements=[]
            )
        
        prompt = f"""# 原始内容
{content}

# 任务
在内容中自然地融入以下关键词。

# 需要融入的关键词
{', '.join(missing_keywords)}

# 要求
1. 关键词要自然融入，不要生硬插入
2. 保持原有语义和流畅度
3. 每个关键词至少出现一次

# 输出
输出优化后的完整内容。"""
        
        result = self._call_llm(prompt)
        
        return RewriteResult(
            original=content,
            rewritten=result,
            strategy="insert_keywords",
            improvements=[f"插入关键词：{', '.join(missing_keywords[:3])}"]
        )
    
    # ==================== 综合策略 ====================
    
    def _full_rewrite(self, content: str, context: Dict) -> RewriteResult:
        """完全重写"""
        criterion = context.get("criterion", {})
        relevant_cases = context.get("relevant_cases", [])
        
        case_context = ""
        if relevant_cases:
            case_context = "\n\n参考案例：\n" + "\n".join([
                c.get("text", "")[:300] for c in relevant_cases[:2]
            ])
        
        prompt = f"""# 评分标准
- 评分项：{criterion.get('item', '')}
- 分值：{criterion.get('max_score', 0)} 分
- 评分依据：{criterion.get('description', '')}
{case_context}

# 任务
根据评分标准，撰写一份完整的应答内容。

# 要求
1. 内容要针对评分标准，突出我方优势
2. 包含技术方案、实施细节
3. 有案例支撑更好
4. 结构清晰，逻辑连贯
5. 字数 500-800 字

# 输出
直接输出应答内容。"""
        
        result = self._call_llm(prompt)
        
        return RewriteResult(
            original=content,
            rewritten=result,
            strategy="full_rewrite",
            improvements=["完全重写内容"]
        )
    
    def _iterative_refine(self, content: str, context: Dict) -> RewriteResult:
        """迭代优化"""
        review = context.get("review", {})
        score_gap = context.get("score_gap", 0)
        
        prompt = f"""# 原始内容
{content}

# 审核意见
{review.get('review', '无')}

# 当前得分差距
{score_gap} 分

# 任务
根据审核意见和得分差距，优化内容。

# 要求
1. 针对审核意见进行改进
2. 补充缺失的内容
3. 增强说服力

# 输出
输出优化后的完整内容。"""
        
        result = self._call_llm(prompt)
        
        return RewriteResult(
            original=content,
            rewritten=result,
            strategy="iterative_refine",
            improvements=["根据审核意见优化"]
        )
    
    def _default_rewrite(self, content: str, context: Dict) -> RewriteResult:
        """默认重写"""
        prompt = f"""# 原始内容
{content}

# 任务
优化以上内容，使其更加专业、有说服力。

# 输出
输出优化后的内容。"""
        
        result = self._call_llm(prompt)
        
        return RewriteResult(
            original=content,
            rewritten=result,
            strategy="default",
            improvements=["内容优化"]
        )
    
    # ==================== LLM 调用 ====================
    
    def _call_llm(self, prompt: str) -> str:
        """调用 LLM"""
        if self.llm_client:
            return self.llm_client.generate(prompt)
        
        # 使用 registry
        from tools import registry
        
        result = registry.execute("llm_generate", {
            "prompt": prompt,
            "model": "deepseek-chat",
            "temperature": 0.5
        })
        
        if result.is_success:
            return result.data.get("content", "")
        else:
            logger.error(f"LLM 调用失败: {result.error}")
            return ""