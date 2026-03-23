# orchestrator/state.py
"""
工作流状态定义

定义 RFP 应答工作流的状态结构
"""

from typing import TypedDict, List, Dict, Any, Optional
from enum import Enum


class WorkflowStage(Enum):
    """工作流阶段"""
    INIT = "init"
    PARSE = "parse"
    RETRIEVE = "retrieve"
    GENERATE = "generate"
    REVIEW = "review"
    POLISH = "polish"
    FINALIZE = "finalize"
    ERROR = "error"


class ScoringCriteriaItem(TypedDict):
    """评分标准项"""
    category: str
    item: str
    max_score: int
    description: str
    page: int


class SearchResultItem(TypedDict):
    """检索结果项"""
    text: str
    source_file: str
    distance: float


class DraftSectionItem(TypedDict):
    """应答草稿章节"""
    title: str
    content: str
    source_refs: List[str]
    risk_flags: List[str]


class RFPState(TypedDict):
    """
    RFP 应答工作流状态
    
    这是 LangGraph 工作流的核心状态对象，
    在各个节点之间传递和更新
    """
    # 输入
    file_path: str                    # 招标文件路径
    company_id: str                   # 公司ID
    
    # 配置
    use_cache: bool                   # 是否使用缓存
    enable_review: bool               # 是否启用审核
    max_items: int                    # 最大处理项数
    model: str                        # LLM模型
    
    # 解析结果
    project_name: str                 # 项目名称
    budget: str                       # 预算金额
    total_pages: int                  # 总页数
    scoring_criteria: List[ScoringCriteriaItem]  # 评分标准
    
    # 检索结果
    search_results: Dict[str, List[SearchResultItem]]  # 每个评分项的检索结果
    
    # 生成结果
    drafts: List[DraftSectionItem]    # 应答草稿列表
    current_draft_index: int          # 当前处理的草稿索引
    
    # 审核结果
    reviews: List[Dict[str, Any]]     # 审核结果列表
    
    # 润色结果
    polished_content: str             # 润色后的完整内容
    polished_path: str                # 润色版文件路径
    
    # 输出
    output_path: str                  # 输出文件路径
    review_path: Optional[str]        # 审核报告路径
    
    # 元数据
    stage: str                        # 当前阶段
    error: Optional[str]              # 错误信息
    api_calls: int                    # API调用次数
    cache_hit: bool                   # 是否命中缓存
    
    # 日志
    logs: List[str]                   # 执行日志


def create_initial_state(
    file_path: str,
    company_id: str = "default",
    use_cache: bool = True,
    enable_review: bool = False,
    max_items: int = 10,
    model: str = "deepseek-chat"
) -> RFPState:
    """
    创建初始状态
    
    Args:
        file_path: 招标文件路径
        company_id: 公司ID
        use_cache: 是否使用缓存
        enable_review: 是否启用审核
        max_items: 最大处理项数
        model: LLM模型
    
    Returns:
        初始化的状态对象
    """
    return RFPState(
        # 输入
        file_path=file_path,
        company_id=company_id,
        
        # 配置
        use_cache=use_cache,
        enable_review=enable_review,
        max_items=max_items,
        model=model,
        
        # 解析结果
        project_name="",
        budget="",
        total_pages=0,
        scoring_criteria=[],
        
        # 检索结果
        search_results={},
        
        # 生成结果
        drafts=[],
        current_draft_index=0,
        
        # 审核结果
        reviews=[],
        
        # 润色结果
        polished_content="",
        polished_path="",
        
        # 输出
        output_path="",
        review_path=None,
        
        # 元数据
        stage=WorkflowStage.INIT.value,
        error=None,
        api_calls=0,
        cache_hit=False,
        
        # 日志
        logs=[]
    )