# app.py - RFP Agent 新版入口
"""
RFP 智能应答助手 v2.0

核心功能：
1. 上传招标文件 → 自动解析 → 生成应答
2. 废标风险检测（核心差异化功能）
3. 置信度评分 + 人工复核清单
4. 审核循环优化（最多3次）
5. 缓存优化，节省 API 成本

架构：
- 多 Agent 分工协作
- 规则优先审核，节省 Token
- 分层缓存，避免重复处理
"""

import os
import sys
from pathlib import Path

import streamlit as st

# 设置环境变量
os.environ["HF_ENDPOINT"] = "https://hf-mirror.com"

# 添加项目路径
sys.path.insert(0, str(Path(__file__).parent))

# 导入 UI 模块
from ui.styles import apply_modern_styles
from ui.sidebar import render_sidebar
from ui.main_panel import render_main_panel, render_welcome_page, render_disqualification_report
from ui.analysis_buttons import render_analysis_buttons, render_confidence_display

# 导入核心模块
from core.confidence import calculate_confidence, ConfidenceScore
from core.cache import parse_document_cached, get_cache_stats, get_token_stats
from core.config import config, get_workflow_config

# 导入 Agent 模块
from agents import (
    AgentOrchestrator,
    create_standard_workflow,
    create_quick_workflow,
)

# ==================== 页面配置 ====================

st.set_page_config(
    page_title="RFP Agent - 智能应答助手",
    page_icon="✦",
    layout="wide",
    initial_sidebar_state="expanded"
)

# 应用样式
apply_modern_styles()

# ==================== Session State 初始化 ====================

def init_session_state():
    """初始化 session state"""
    defaults = {
        "state": None,
        "api_calls": 0,
        "cache_hits": 0,
        "processing": False,
        "token_input": 0,
        "token_output": 0,
        "token_cost": 0.0,
        "orchestrator": None,
    }
    
    for key, value in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = value


def get_orchestrator(enable_review: bool = False) -> AgentOrchestrator:
    """获取或创建编排器"""
    if st.session_state.orchestrator is None:
        st.session_state.orchestrator = create_standard_workflow(
            model="deepseek-chat",
            enable_review=enable_review
        )
    return st.session_state.orchestrator


# ==================== 主函数 ====================

def main():
    """主函数"""
    
    # 初始化
    init_session_state()
    
    # 渲染侧边栏
    sidebar_input = render_sidebar()
    
    # 主内容区
    st.markdown("## 📋 RFP 智能应答助手")
    
    uploaded_file = sidebar_input.get("uploaded_file")
    
    if not uploaded_file:
        # 欢迎页面
        render_welcome_page()
        return
    
    # 有文件，显示分析按钮
    st.markdown("### 🎯 选择分析类型")
    actions = render_analysis_buttons(
        show_all=True,
        show_requirements=True,
        show_timeline=False,
        show_compliance=True,
        show_disqualification=True,
        show_scoring=False
    )
    
    # 处理用户操作
    if actions.get("analyze_disqualification"):
        handle_disqualification_check(uploaded_file, sidebar_input)
    
    elif actions.get("analyze_all"):
        handle_full_analysis(uploaded_file, sidebar_input)
    
    elif actions.get("analyze_req"):
        handle_requirements_analysis(uploaded_file, sidebar_input)
    
    elif actions.get("analyze_compliance"):
        handle_compliance_check(uploaded_file, sidebar_input)
    
    # 显示现有结果
    if st.session_state.state:
        render_main_panel(st.session_state.state)
    
    # 显示统计信息
    if st.session_state.api_calls > 0:
        render_stats_panel()


def render_stats_panel():
    """渲染统计面板"""
    st.markdown("---")
    st.markdown("### 📊 本次会话统计")
    
    col1, col2, col3, col4 = st.columns(4)
    
    with col1:
        st.metric("API 调用", st.session_state.api_calls)
    
    with col2:
        stats = get_cache_stats()
        st.metric("缓存命中率", f"{stats.hit_rate:.0%}")
    
    with col3:
        token_stats = get_token_stats()
        if token_stats.total_input > 0:
            st.metric("Token 使用", f"{token_stats.total_input + token_stats.total_output:,}")
        else:
            st.metric("Token 使用", "估算中...")
    
    with col4:
        if st.session_state.token_cost > 0:
            st.metric("估算成本", f"¥{st.session_state.token_cost:.2f}")
        else:
            st.metric("估算成本", "-")


# ==================== 处理函数 ====================

def handle_disqualification_check(uploaded_file, config_input: dict):
    """处理废标检测（使用 Agent）"""
    
    with st.spinner("🔍 正在检测废标风险..."):
        # 准备状态
        file_content = uploaded_file.getvalue()
        file_type = uploaded_file.name.split(".")[-1].lower()
        
        state = {
            "file_content": file_content,
            "file_type": file_type,
            "file_name": uploaded_file.name,
        }
        
        # 使用快速工作流
        orchestrator = create_quick_workflow()
        
        # 执行废标检测
        result = orchestrator.run_disqualification_check(state)
        
        st.session_state.api_calls += 1
        
        if result.get("error"):
            st.error(f"处理失败: {result['error']}")
            return
        
        # 显示报告
        issues = result.get("disqualification_issues", [])
        critical_count = result.get("critical_count", 0)
        
        if critical_count == 0:
            st.success("✅ 检测通过，未发现废标风险")
        else:
            st.error(f"❌ 发现 {critical_count} 个废标风险！")
        
        # 显示问题列表
        if issues:
            for issue in issues:
                severity_emoji = "🔴" if issue["severity"] == "critical" else "🟡"
                with st.expander(f"{severity_emoji} {issue['title']}"):
                    st.markdown(f"**问题**: {issue['description']}")
                    st.markdown(f"**影响**: {issue['impact']}")
                    st.markdown(f"**解决**: {issue['solution']}")
        
        # 显示人工复核清单
        checklist = result.get("checklist", [])
        if checklist:
            st.markdown("---")
            st.markdown("### 📋 人工复核清单")
            for item in checklist:
                st.markdown(item)
        
        # 更新状态
        st.session_state.state = result


def handle_full_analysis(uploaded_file, config_input: dict):
    """处理全面分析（使用 Agent）"""
    
    progress_bar = st.progress(0)
    status_text = st.empty()
    
    def on_progress(stage: str, current: int, total: int):
        progress_bar.progress(current / total)
        status_text.info(f"⏳ {stage}...")
    
    try:
        # 准备状态
        file_content = uploaded_file.getvalue()
        file_type = uploaded_file.name.split(".")[-1].lower()
        
        state = {
            "file_content": file_content,
            "file_type": file_type,
            "file_name": uploaded_file.name,
        }
        
        # 创建工作流
        enable_review = config_input.get("enable_review", False)
        orchestrator = get_orchestrator(enable_review)
        
        # 执行工作流
        result = orchestrator.run(
            state,
            enable_review=enable_review,
            on_progress=on_progress
        )
        
        st.session_state.api_calls += 1
        
        if result.get("error"):
            st.error(f"处理失败: {result['error']}")
            return
        
        # 计算置信度
        confidence = calculate_confidence(result)
        result["confidence"] = confidence
        
        # 更新状态
        st.session_state.state = result
        
        progress_bar.progress(1.0)
        status_text.success("✅ 处理完成！")
        
    except Exception as e:
        st.error(f"处理失败: {e}")
        progress_bar.empty()
        status_text.empty()


def handle_requirements_analysis(uploaded_file, config_input: dict):
    """处理需求分析"""
    
    with st.spinner("🎯 正在分析需求..."):
        file_content = uploaded_file.getvalue()
        file_type = uploaded_file.name.split(".")[-1].lower()
        
        # 使用缓存的解析
        parse_result = parse_document_cached(
            file_content,
            file_type,
            uploaded_file.name
        )
        
        st.session_state.api_calls += 1
        
        if parse_result.get("error"):
            st.error(f"解析失败: {parse_result['error']}")
            return
        
        st.markdown("### 📋 提取的需求")
        
        criteria = parse_result.get("scoring_criteria", [])
        if criteria:
            for i, item in enumerate(criteria[:10], 1):
                st.markdown(f"**{i}. {item.get('item', '未知项')}**")
                st.caption(f"分类: {item.get('category', '-')} | 分值: {item.get('max_score', 0)}")
        else:
            st.info("未提取到明确的评分标准")


def handle_compliance_check(uploaded_file, config_input: dict):
    """处理合规检查"""
    st.info("✅ 合规检查功能开发中，请使用「废标检测」功能")


# ==================== 入口 ====================

if __name__ == "__main__":
    main()