# agent/hallucination_guard.py
"""
幻觉防护模块

核心问题：AI 生成标书可能产生幻觉
- 编造不存在的案例
- 虚假资质证书
- 编造数据
- 过时信息

后果：废标、法律责任、天价赔偿

方案：分层治理
1. 强制知识库引用（高风险内容）
2. 置信度标记（区分来源）
3. 风险分级（不同内容不同策略）
4. 人工审核（最后防线）
"""

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple
from enum import Enum
import re
import logging

logger = logging.getLogger(__name__)


class ContentTypeRisk(str, Enum):
    """内容类型风险等级"""
    # 致命风险：必须引用知识库，否则拒绝生成
    QUALIFICATION = "qualification"    # 资质证书
    CASE_REFERENCE = "case_reference"  # 案例引用
    LEGAL_STATEMENT = "legal_statement"  # 法律声明
    
    # 高风险：必须有来源标注
    DATA_CLAIM = "data_claim"          # 数据声明
    PRICE_QUOTE = "price_quote"        # 报价信息
    
    # 中风险：建议有来源
    TECHNICAL_CLAIM = "technical_claim"  # 技术声明
    SERVICE_PROMISE = "service_promise"  # 服务承诺
    
    # 低风险：可以自由发挥
    DESCRIPTION = "description"        # 方案描述
    METHODOLOGY = "methodology"        # 方法论
    CREATIVE = "creative"              # 创意内容


class SourceType(str, Enum):
    """内容来源类型"""
    KNOWLEDGE_BASE = "kb"           # 知识库引用
    RFP_RESPONSE = "rfp"            # RFP 要求响应
    LLM_GENERATED = "llm"           # LLM 生成
    VERIFIED_EXTERNAL = "verified"  # 已验证外部来源
    UNKNOWN = "unknown"             # 未知来源


class ReviewPriority(Enum):
    """审核优先级"""
    CRITICAL = 1    # 必须立即审核（影响废标）
    HIGH = 2        # 尽快审核（影响得分）
    MEDIUM = 3      # 建议审核
    LOW = 4         # 可选审核
    AUTO_APPROVED = 5  # 自动通过（无需审核）


@dataclass
class ContentClaim:
    """内容声明"""
    text: str                       # 内容文本
    content_type: ContentTypeRisk   # 内容类型
    source_type: SourceType        # 来源类型
    source_reference: str = ""      # 来源引用
    confidence: float = 1.0         # 置信度
    is_verified: bool = False       # 是否已验证
    requires_human_review: bool = False  # 需要人工审核
    warning: str = ""               # 警告信息
    review_priority: ReviewPriority = ReviewPriority.MEDIUM  # 审核优先级


class AutoReviewer:
    """
    自动预审器
    
    自动判断哪些内容需要人工审核
    """
    
    # 自动通过条件
    AUTO_APPROVE_CONDITIONS = {
        # 来源是知识库 + 置信度高 = 自动通过
        "kb_high_confidence": {
            "source_type": SourceType.KNOWLEDGE_BASE,
            "min_confidence": 0.9
        },
        # 已验证的内容 = 自动通过
        "verified": {
            "is_verified": True
        },
        # 低风险 + 有来源 = 自动通过
        "low_risk_with_source": {
            "content_type": [ContentTypeRisk.DESCRIPTION, ContentTypeRisk.METHODOLOGY],
            "source_type": [SourceType.KNOWLEDGE_BASE, SourceType.LLM_GENERATED]
        }
    }
    
    def auto_review(self, claims: List[ContentClaim]) -> List[ContentClaim]:
        """
        自动预审，设置审核优先级
        
        Returns:
            带优先级的声明列表
        """
        for claim in claims:
            claim.review_priority = self._determine_priority(claim)
        
        return claims
    
    def _determine_priority(self, claim: ContentClaim) -> ReviewPriority:
        """确定审核优先级"""
        # 检查是否可以自动通过
        if self._can_auto_approve(claim):
            return ReviewPriority.AUTO_APPROVED
        
        # 致命风险 + 无来源 = CRITICAL
        if claim.content_type in [
            ContentTypeRisk.QUALIFICATION,
            ContentTypeRisk.CASE_REFERENCE,
            ContentTypeRisk.LEGAL_STATEMENT
        ]:
            if claim.source_type == SourceType.UNKNOWN:
                return ReviewPriority.CRITICAL
            return ReviewPriority.HIGH
        
        # 高风险
        if claim.content_type in [
            ContentTypeRisk.DATA_CLAIM,
            ContentTypeRisk.PRICE_QUOTE
        ]:
            if claim.source_type == SourceType.UNKNOWN:
                return ReviewPriority.HIGH
            return ReviewPriority.MEDIUM
        
        # 中风险
        if claim.content_type in [
            ContentTypeRisk.TECHNICAL_CLAIM,
            ContentTypeRisk.SERVICE_PROMISE
        ]:
            return ReviewPriority.MEDIUM
        
        # 低风险
        return ReviewPriority.LOW
    
    def _can_auto_approve(self, claim: ContentClaim) -> bool:
        """判断是否可以自动通过"""
        # 条件1: 已验证
        if claim.is_verified:
            return True
        
        # 条件2: 知识库来源 + 高置信度
        if (claim.source_type == SourceType.KNOWLEDGE_BASE and 
            claim.confidence >= 0.9):
            return True
        
        # 条件3: 低风险内容
        if claim.content_type in [
            ContentTypeRisk.DESCRIPTION,
            ContentTypeRisk.METHODOLOGY,
            ContentTypeRisk.CREATIVE
        ]:
            return True
        
        return False
    
    def get_review_queue(
        self, 
        claims: List[ContentClaim]
    ) -> Dict[ReviewPriority, List[ContentClaim]]:
        """
        获取审核队列（按优先级分组）
        
        自动跳过 AUTO_APPROVED 的内容
        """
        queue = {p: [] for p in ReviewPriority}
        
        for claim in claims:
            queue[claim.review_priority].append(claim)
        
        # 移除自动通过的
        del queue[ReviewPriority.AUTO_APPROVED]
        
        return queue
    
    def get_review_summary(self, claims: List[ContentClaim]) -> Dict:
        """获取审核摘要"""
        total = len(claims)
        auto_approved = sum(1 for c in claims if c.review_priority == ReviewPriority.AUTO_APPROVED)
        needs_review = total - auto_approved
        
        return {
            "total": total,
            "auto_approved": auto_approved,
            "needs_review": needs_review,
            "efficiency": f"{auto_approved/total*100:.0f}%" if total > 0 else "N/A",
            "priority_breakdown": {
                "critical": sum(1 for c in claims if c.review_priority == ReviewPriority.CRITICAL),
                "high": sum(1 for c in claims if c.review_priority == ReviewPriority.HIGH),
                "medium": sum(1 for c in claims if c.review_priority == ReviewPriority.MEDIUM),
                "low": sum(1 for c in claims if c.review_priority == ReviewPriority.LOW),
            }
        }


@dataclass
class HallucinationReport:
    """幻觉检测报告"""
    total_claims: int
    high_risk_claims: List[ContentClaim]
    unverified_claims: List[ContentClaim]
    warnings: List[str]
    is_safe: bool
    
    def to_summary(self) -> str:
        if self.is_safe:
            return f"✅ 内容安全：{self.total_claims} 项声明已验证"
        else:
            return f"⚠️ 发现风险：{len(self.high_risk_claims)} 项高风险未验证"


class HallucinationDetector:
    """
    幻觉检测器
    
    检测内容中的风险声明
    """
    
    # 资质关键词（必须引用）
    QUALIFICATION_KEYWORDS = [
        "ISO9001", "ISO27001", "CMMI", "高新技术企业",
        "资质证书", "认证证书", "安全生产许可证",
        "一级资质", "甲级资质", "乙级资质"
    ]
    
    # 案例关键词（必须引用）
    CASE_KEYWORDS = [
        "成功案例", "项目案例", "典型案例",
        "成功实施", "已完成", "承接过",
        "中标", "签约", "交付"
    ]
    
    # 数据声明关键词
    DATA_KEYWORDS = [
        "达到", "超过", "提升", "降低",
        "%", "万元", "亿", "人次", "用户数"
    ]
    
    # 服务承诺关键词
    SERVICE_KEYWORDS = [
        "承诺", "保证", "确保", "一定",
        "7×24", "小时内响应", "到场时间"
    ]
    
    def detect(self, content: str) -> List[ContentClaim]:
        """
        检测内容中的风险声明
        
        Args:
            content: 要检测的内容
        
        Returns:
            风险声明列表
        """
        claims = []
        
        # 检测资质声明
        for keyword in self.QUALIFICATION_KEYWORDS:
            if keyword in content:
                claims.append(ContentClaim(
                    text=keyword,
                    content_type=ContentTypeRisk.QUALIFICATION,
                    source_type=SourceType.UNKNOWN,
                    requires_human_review=True,
                    warning=f"资质声明必须提供证明文件"
                ))
        
        # 检测案例声明
        for keyword in self.CASE_KEYWORDS:
            pattern = f'{keyword}.*?[\u4e00-\u9fff]+'
            for match in re.finditer(pattern, content):
                claims.append(ContentClaim(
                    text=match.group(),
                    content_type=ContentTypeRisk.CASE_REFERENCE,
                    source_type=SourceType.UNKNOWN,
                    requires_human_review=True,
                    warning="案例引用必须提供证明材料"
                ))
        
        # 检测数据声明
        for keyword in self.DATA_KEYWORDS:
            if keyword in content:
                # 查找包含数据的句子
                sentences = content.split('。')
                for sentence in sentences:
                    if keyword in sentence and any(c.isdigit() for c in sentence):
                        claims.append(ContentClaim(
                            text=sentence.strip()[:100],
                            content_type=ContentTypeRisk.DATA_CLAIM,
                            source_type=SourceType.UNKNOWN,
                            requires_human_review=False,
                            warning="数据声明建议标注来源"
                        ))
                break
        
        return claims


class SourceEnforcer:
    """
    来源强制器
    
    确保高风险内容有可靠来源
    """
    
    def __init__(self, knowledge_base=None):
        self.knowledge_base = knowledge_base
    
    def enforce_source(
        self, 
        claim: ContentClaim,
        allow_generation: bool = False
    ) -> Tuple[bool, str]:
        """
        强制来源验证
        
        Args:
            claim: 内容声明
            allow_generation: 是否允许生成（低风险场景）
        
        Returns:
            (是否允许, 原因)
        """
        # 致命风险：必须引用
        if claim.content_type in [
            ContentTypeRisk.QUALIFICATION,
            ContentTypeRisk.CASE_REFERENCE,
            ContentTypeRisk.LEGAL_STATEMENT
        ]:
            if claim.source_type != SourceType.KNOWLEDGE_BASE:
                return False, f"【禁止】{claim.content_type.value} 必须引用知识库或证明文件"
        
        # 高风险：必须有来源
        if claim.content_type in [
            ContentTypeRisk.DATA_CLAIM,
            ContentTypeRisk.PRICE_QUOTE
        ]:
            if claim.source_type == SourceType.UNKNOWN:
                return False, f"【警告】{claim.content_type.value} 必须标注来源"
        
        # 中风险：建议有来源
        if claim.content_type in [
            ContentTypeRisk.TECHNICAL_CLAIM,
            ContentTypeRisk.SERVICE_PROMISE
        ]:
            if claim.source_type == SourceType.UNKNOWN:
                return allow_generation, f"【建议】{claim.content_type.value} 建议引用知识库"
        
        # 低风险：可以生成
        return True, "允许生成"
    
    def find_source_in_kb(self, claim: ContentClaim, query: str = None) -> Optional[str]:
        """
        在知识库中查找来源
        
        Returns:
            来源引用，如果找到
        """
        if not self.knowledge_base:
            return None
        
        query = query or claim.text
        
        # 搜索知识库
        results = self.knowledge_base.search(query, n_results=1)
        
        if results and results[0].get('relevance', 0) > 0.7:
            return f"知识库: {results[0].get('source', '未知来源')}"
        
        return None


class ContentAnnotator:
    """
    内容标注器
    
    为生成内容添加来源标注（可配置显示策略）
    """
    
    # 标注策略
    ANNOTATE_ONLY_HIGH_RISK = "high_risk_only"    # 只标注高风险
    ANNOTATE_ALL = "all"                           # 标注所有
    ANNOTATE_NONE = "none"                         # 不标注（去标签）
    
    def __init__(self, strategy: str = "high_risk_only"):
        self.strategy = strategy
    
    def annotate(self, content: str, claims: List[ContentClaim]) -> str:
        """
        标注内容来源
        
        Args:
            content: 原始内容
            claims: 声明列表
            strategy: 标注策略
        """
        if self.strategy == self.ANNOTATE_NONE:
            return content  # 去标签模式
        
        annotated = content
        
        for claim in claims:
            # 根据策略决定是否标注
            should_annotate = (
                self.strategy == self.ANNOTATE_ALL or
                (self.strategy == self.ANNOTATE_ONLY_HIGH_RISK and 
                 claim.content_type in [
                     ContentTypeRisk.QUALIFICATION,
                     ContentTypeRisk.CASE_REFERENCE,
                     ContentTypeRisk.LEGAL_STATEMENT
                 ])
            )
            
            if should_annotate and claim.source_reference:
                marker = f" [来源:{claim.source_reference}]"
                annotated = annotated.replace(claim.text, claim.text + marker, 1)
        
        return annotated
    
    def remove_annotations(self, content: str) -> str:
        """
        去除所有标注（生成正式版本）
        """
        import re
        # 移除 [来源:xxx] 标记
        clean = re.sub(r'\s*\[来源:[^\]]+\]', '', content)
        # 移除其他标记
        clean = re.sub(r'\s*\[(知识库|LLM生成|RFP要求|待核实)\]', '', clean)
        return clean.strip()
    
    def generate_disclaimer(self, claims: List[ContentClaim]) -> str:
        """生成免责声明"""
        high_risk = [c for c in claims if c.content_type in [
            ContentTypeRisk.QUALIFICATION,
            ContentTypeRisk.CASE_REFERENCE
        ]]
        
        if high_risk:
            disclaimer = """
---
⚠️ **重要声明**

以下内容需要您核实并提供证明文件：
"""
            for claim in high_risk:
                disclaimer += f"\n- {claim.text}: {claim.warning}"
            
            disclaimer += """

请确保所有资质证书、案例证明在投标时已准备齐全。
未经核实的声明可能导致废标或法律责任。
"""
            return disclaimer
        
        return ""


# ==================== 生成时强制引用 ====================

class KBEnforcedGenerator:
    """
    知识库强制引用生成器
    
    策略：
    1. 资质/案例：只从知识库检索，禁止编造
    2. 数据：优先知识库，允许合理推断（标注）
    3. 方案：知识库参考 + 创意生成
    """
    
    # 必须引用的内容类型
    MUST_REFERENCE_TYPES = [
        ContentTypeRisk.QUALIFICATION,
        ContentTypeRisk.CASE_REFERENCE,
    ]
    
    def __init__(self, knowledge_base=None, llm_client=None):
        self.knowledge_base = knowledge_base
        self.llm_client = llm_client
    
    def generate_with_kb(
        self,
        prompt: str,
        content_type: ContentTypeRisk,
        kb_query: str = None
    ) -> Tuple[str, List[ContentClaim]]:
        """
        带知识库引用的生成
        
        Returns:
            (生成内容, 声明列表)
        """
        claims = []
        
        # 如果是必须引用的类型
        if content_type in self.MUST_REFERENCE_TYPES:
            if not self.knowledge_base:
                return self._refuse_generate(content_type), []
            
            # 强制从知识库检索
            kb_result = self._search_kb(kb_query or prompt)
            
            if not kb_result:
                return self._refuse_generate(content_type), []
            
            # 使用知识库内容
            content = f"[引用知识库] {kb_result['text']}"
            
            claims.append(ContentClaim(
                text=kb_result['text'][:100],
                content_type=content_type,
                source_type=SourceType.KNOWLEDGE_BASE,
                source_reference=kb_result.get('source', ''),
                is_verified=True
            ))
            
            return content, claims
        
        # 其他类型：允许生成
        generated = self._generate(prompt)
        
        # 检测生成内容中的风险声明
        detector = HallucinationDetector()
        claims = detector.detect(generated)
        
        return generated, claims
    
    def _search_kb(self, query: str) -> Optional[Dict]:
        """搜索知识库"""
        if not self.knowledge_base:
            return None
        
        results = self.knowledge_base.search(query, n_results=1)
        
        if results and results[0].get('relevance', 0) > 0.6:
            return results[0]
        
        return None
    
    def _generate(self, prompt: str) -> str:
        """LLM 生成"""
        if self.llm_client:
            return self.llm_client.generate(prompt)
        return f"[生成内容]: {prompt[:100]}..."
    
    def _refuse_generate(self, content_type: ContentTypeRisk) -> str:
        """拒绝生成"""
        return f"""
⚠️ 无法生成该内容

内容类型: {content_type.value}
原因: 该类型内容必须引用知识库或证明文件，禁止 AI 编造。

请在知识库中添加相关内容，或手动提供真实材料。
"""


@dataclass
class GenerationContext:
    """
    生成上下文（Context Metadata）
    
    注入到 prompt 中，实现上下文感知
    """
    # 项目信息
    project_name: str = ""
    project_type: str = ""          # 服务/货物/工程
    industry: str = ""              # 行业
    budget: float = 0               # 预算
    deadline: str = ""              # 截止时间
    
    # 公司信息
    company_name: str = ""
    company_qualifications: List[str] = field(default_factory=list)  # 已有资质
    
    # 竞争信息
    competitor_count: int = 0       # 竞争对手数量
    
    # 特殊要求
    special_requirements: List[str] = field(default_factory=list)
    
    # 知识库限制
    kb_only_for: List[str] = field(default_factory=list)  # 必须引用知识库的内容类型
    
    def to_prompt_context(self) -> str:
        """转换为 prompt 上下文"""
        lines = ["# 上下文信息\n"]
        
        if self.project_name:
            lines.append(f"- 项目名称: {self.project_name}")
        if self.project_type:
            lines.append(f"- 项目类型: {self.project_type}")
        if self.industry:
            lines.append(f"- 行业: {self.industry}")
        if self.budget:
            lines.append(f"- 预算: {self.budget}万元")
        if self.deadline:
            lines.append(f"- 截止时间: {self.deadline}")
        
        if self.company_qualifications:
            lines.append(f"\n# 已有资质（可引用）")
            for qual in self.company_qualifications:
                lines.append(f"- {qual}")
        
        if self.kb_only_for:
            lines.append(f"\n# 必须引用知识库的内容")
            for item in self.kb_only_for:
                lines.append(f"- {item}")
        
        return "\n".join(lines)


class ContextAwareGenerator:
    """
    上下文感知生成器
    
    在 prompt 中注入 Context Metadata
    """
    
    SYSTEM_PROMPT = """你是专业的投标应答生成助手。

## 生成规则

1. **资质证书**: 只能引用以下已确认的资质，禁止编造任何其他资质：
{qualifications}

2. **项目案例**: 只能引用知识库中的真实案例，禁止编造案例。

3. **数据声明**: 所有数据必须有来源，格式：数据 [来源:xxx]

4. **服务承诺**: 承诺要具体可执行，避免模糊表述。

5. **上下文感知**: 根据项目特点定制内容：
{project_context}

## 输出要求

- 内容专业、有针对性
- 不编造不存在的资质或案例
- 数据准确，来源明确
"""
    
    def __init__(self, llm_client=None, knowledge_base=None):
        self.llm_client = llm_client
        self.knowledge_base = knowledge_base
    
    def generate(
        self,
        prompt: str,
        context: GenerationContext,
        content_type: ContentTypeRisk = ContentTypeRisk.DESCRIPTION
    ) -> Tuple[str, List[ContentClaim]]:
        """
        带上下文的生成
        
        Args:
            prompt: 用户提示
            context: 生成上下文
            content_type: 内容类型
        
        Returns:
            (生成内容, 声明列表)
        """
        # 1. 构建带上下文的 prompt
        full_prompt = self._build_prompt(prompt, context)
        
        # 2. 检查是否需要强制知识库引用
        if content_type in [
            ContentTypeRisk.QUALIFICATION,
            ContentTypeRisk.CASE_REFERENCE
        ]:
            # 尝试从知识库获取
            kb_result = self._get_from_knowledge_base(prompt, context)
            
            if kb_result:
                claim = ContentClaim(
                    text=kb_result['text'],
                    content_type=content_type,
                    source_type=SourceType.KNOWLEDGE_BASE,
                    source_reference=kb_result.get('source', ''),
                    is_verified=True,
                    confidence=0.95,
                    review_priority=ReviewPriority.AUTO_APPROVED
                )
                return kb_result['text'], [claim]
            else:
                # 知识库没有，拒绝生成
                return self._refuse_generate(content_type, context), []
        
        # 3. 正常生成
        generated = self._call_llm(full_prompt)
        
        # 4. 检测声明
        detector = HallucinationDetector()
        claims = detector.detect(generated)
        
        # 5. 自动预审
        reviewer = AutoReviewer()
        claims = reviewer.auto_review(claims)
        
        return generated, claims
    
    def _build_prompt(self, user_prompt: str, context: GenerationContext) -> str:
        """构建带上下文的完整 prompt"""
        # 资质列表
        quals = "\n".join([f"  - {q}" for q in context.company_qualifications]) if context.company_qualifications else "  无（请补充公司资质）"
        
        # 项目上下文
        project_ctx = context.to_prompt_context()
        
        # 组装
        system = self.SYSTEM_PROMPT.format(
            qualifications=quals,
            project_context=project_ctx
        )
        
        return f"{system}\n\n## 任务\n{user_prompt}"
    
    def _get_from_knowledge_base(
        self, 
        query: str, 
        context: GenerationContext
    ) -> Optional[Dict]:
        """从知识库获取内容"""
        if not self.knowledge_base:
            return None
        
        # 构建查询
        search_query = f"{context.industry} {query}" if context.industry else query
        
        results = self.knowledge_base.search(search_query, n_results=1)
        
        if results and results[0].get('relevance', 0) > 0.6:
            return results[0]
        
        return None
    
    def _call_llm(self, prompt: str) -> str:
        """调用 LLM"""
        if self.llm_client:
            return self.llm_client.generate(prompt)
        return f"[LLM生成]: 基于上下文的应答内容..."
    
    def _refuse_generate(
        self, 
        content_type: ContentTypeRisk,
        context: GenerationContext
    ) -> str:
        """拒绝生成并给出建议"""
        if content_type == ContentTypeRisk.QUALIFICATION:
            return f"""
⚠️ 无法生成资质内容

请在知识库中添加公司的真实资质证书：
{chr(10).join([f'- {q}' for q in context.company_qualifications]) if context.company_qualifications else '（暂无资质信息）'}

添加方式：上传资质证书PDF到知识库，系统将自动识别并可在应答中引用。
"""
        
        elif content_type == ContentTypeRisk.CASE_REFERENCE:
            return f"""
⚠️ 无法生成案例内容

请在知识库中添加真实项目案例：
- 案例名称
- 合同金额
- 项目周期
- 证明材料（合同首页、验收证明）

添加方式：上传案例材料到知识库，系统将自动识别并可在应答中引用。
"""
        
        return "⚠️ 该内容类型需要引用知识库"


# ==================== 便捷函数 ====================

def create_context_from_rfp(rfp_info: Dict, company_info: Dict = None) -> GenerationContext:
    """
    从 RFP 信息创建生成上下文
    
    Args:
        rfp_info: 招标文件解析结果
        company_info: 公司信息
    
    Returns:
        GenerationContext
    """
    company_info = company_info or {}
    
    return GenerationContext(
        project_name=rfp_info.get('project_name', ''),
        project_type=rfp_info.get('project_type', ''),
        industry=rfp_info.get('industry', ''),
        budget=rfp_info.get('budget', 0),
        deadline=rfp_info.get('deadline', ''),
        company_name=company_info.get('name', ''),
        company_qualifications=company_info.get('qualifications', []),
        kb_only_for=['资质证书', '项目案例']
    )

def safe_generate_check(
    content: str,
    content_type: ContentTypeRisk,
    knowledge_base=None
) -> Tuple[bool, str, HallucinationReport]:
    """
    安全生成检查
    
    用法:
        is_safe, message, report = safe_generate_check(
            content="我方拥有ISO9001认证",
            content_type=ContentTypeRisk.QUALIFICATION
        )
        
        if not is_safe:
            print(f"风险: {message}")
            print(f"详情: {report.to_summary()}")
    """
    detector = HallucinationDetector()
    enforcer = SourceEnforcer(knowledge_base)
    
    claims = detector.detect(content)
    
    high_risk = []
    unverified = []
    warnings = []
    
    for claim in claims:
        if claim.content_type in [
            ContentTypeRisk.QUALIFICATION,
            ContentTypeRisk.CASE_REFERENCE
        ]:
            if claim.source_type == SourceType.UNKNOWN:
                high_risk.append(claim)
                warnings.append(claim.warning)
        
        if claim.requires_human_review:
            unverified.append(claim)
    
    report = HallucinationReport(
        total_claims=len(claims),
        high_risk_claims=high_risk,
        unverified_claims=unverified,
        warnings=warnings,
        is_safe=len(high_risk) == 0
    )
    
    if high_risk:
        return False, f"发现 {len(high_risk)} 项高风险声明未验证", report
    
    return True, "内容安全", report


# ==================== Streamlit 界面 ====================

def st_hallucination_guard(st_module, content: str):
    """
    幻觉防护界面
    
    显示：
    1. 风险检测结果
    2. 需要核实的内容
    3. 免责声明
    """
    st_module.header("🛡️ 幻觉防护检测")
    
    st_module.warning("""
    ⚠️ **重要提示**
    
    AI 生成的内容可能包含幻觉（虚假信息）。
    资质、案例等关键内容必须引用知识库或提供证明文件。
    虚假声明可能导致废标或法律责任。
    """)
    
    # 执行检测
    is_safe, message, report = safe_generate_check(content, ContentTypeRisk.DESCRIPTION)
    
    # 显示结果
    if is_safe:
        st_module.success(report.to_summary())
    else:
        st_module.error(report.to_summary())
    
    # 显示高风险内容
    if report.high_risk_claims:
        st_module.subheader("🚨 必须核实的内容")
        
        for i, claim in enumerate(report.high_risk_claims):
            with st_module.container():
                st_module.write(f"**类型**: {claim.content_type.value}")
                st_module.write(f"**内容**: {claim.text}")
                st_module.write(f"**警告**: {claim.warning}")
                
                # 提供行动按钮
                col1, col2 = st_module.columns(2)
                
                with col1:
                    if st_module.button("📋 我有证明文件", key=f"have_proof_{i}"):
                        st_module.success("请在投标时附上证明文件")
                
                with col2:
                    if st_module.button("✏️ 删除此内容", key=f"remove_{i}"):
                        st_module.warning("已标记删除，请手动编辑")
                
                st_module.divider()
    
    # 显示需要审核的内容
    if report.unverified_claims:
        st_module.subheader("⚠️ 建议核实的内容")
        
        for claim in report.unverified_claims:
            st_module.write(f"- {claim.text} ({claim.warning})")
    
    return report