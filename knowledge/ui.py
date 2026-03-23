# knowledge/ui.py
"""
知识库管理界面（Streamlit）

功能：
1. 文档上传与自动分类
2. 元数据编辑
3. 知识检索
4. 统计面板
"""

import streamlit as st
from typing import Dict, List, Optional
from pathlib import Path
import os


def st_knowledge_manager(st_module, kb):
    """
    知识库管理主界面
    
    用法:
        from knowledge import create_layered_kb
        kb = create_layered_kb()
        st_knowledge_manager(st, kb)
    """
    st_module.title("📚 知识库管理")
    
    # 侧边栏导航
    tab = st_module.sidebar.radio(
        "功能导航",
        ["📄 文档上传", "📝 元数据编辑", "🔍 知识检索", "📊 统计面板"]
    )
    
    if tab == "📄 文档上传":
        st_upload_page(st_module, kb)
    elif tab == "📝 元数据编辑":
        st_metadata_editor(st_module, kb)
    elif tab == "🔍 知识检索":
        st_search_page(st_module, kb)
    elif tab == "📊 统计面板":
        st_stats_page(st_module, kb)


def st_upload_page(st_module, kb):
    """文档上传页面"""
    st_module.header("📄 文档上传")
    
    # 上传区域
    uploaded_files = st_module.file_uploader(
        "上传文档",
        type=["pdf", "docx", "doc", "html", "md"],
        accept_multiple_files=True
    )
    
    if not uploaded_files:
        st_module.info("请上传 PDF、Word、HTML 或 Markdown 文件")
        return
    
    # 分类设置
    st_module.subheader("分类设置")
    
    col1, col2 = st_module.columns(2)
    
    with col1:
        layer = st_module.selectbox(
            "知识层级",
            ["company", "template", "historical"],
            format_func=lambda x: {
                "company": "🏢 公司知识",
                "template": "📋 行业模板",
                "historical": "📜 历史标书"
            }[x]
        )
        
        content_type = st_module.selectbox(
            "内容类型",
            get_content_types_for_layer(layer),
            format_func=format_content_type
        )
    
    with col2:
        company_id = st_module.text_input("公司ID", value="default")
        
        # 历史标书特有字段
        if layer == "historical":
            bid_result = st_module.selectbox(
                "投标结果",
                ["success", "failed", "pending"],
                format_func=lambda x: {
                    "success": "✅ 中标",
                    "failed": "❌ 未中标",
                    "pending": "⏳ 待定"
                }[x]
            )
            
            bid_score = st_module.number_input(
                "投标得分",
                min_value=0.0,
                max_value=100.0,
                value=0.0,
                step=0.5
            )
            
            bid_rank = st_module.number_input(
                "投标排名",
                min_value=1,
                max_value=99,
                value=1
            )
        else:
            bid_result = None
            bid_score = None
            bid_rank = None
    
    # 预览
    st_module.subheader("上传预览")
    
    for file in uploaded_files:
        with st_module.expander(f"📎 {file.name}", expanded=False):
            st_module.write(f"大小: {file.size / 1024:.1f} KB")
            st_module.write(f"层级: {layer}")
            st_module.write(f"类型: {content_type}")
            if bid_result:
                st_module.write(f"结果: {bid_result}")
    
    # 上传按钮
    if st_module.button("📤 开始导入", type="primary"):
        progress_bar = st_module.progress(0)
        status_text = st_module.empty()
        
        success_count = 0
        failed_count = 0
        
        for i, file in enumerate(uploaded_files):
            status_text.text(f"正在处理: {file.name}...")
            
            try:
                # 保存临时文件
                temp_path = Path("./temp_uploads") / file.name
                temp_path.parent.mkdir(exist_ok=True)
                
                with open(temp_path, "wb") as f:
                    f.write(file.getbuffer())
                
                # 导入知识库
                metadata_override = {
                    "company_id": company_id
                }
                
                if bid_result:
                    metadata_override["bid_result"] = bid_result
                if bid_score:
                    metadata_override["bid_score"] = bid_score
                if bid_rank:
                    metadata_override["bid_rank"] = bid_rank
                
                kb.add_document(
                    str(temp_path),
                    layer=layer,
                    content_type=content_type,
                    metadata_override=metadata_override
                )
                
                success_count += 1
                
            except Exception as e:
                st_module.error(f"导入失败: {file.name} - {e}")
                failed_count += 1
            
            progress_bar.progress((i + 1) / len(uploaded_files))
        
        status_text.empty()
        progress_bar.empty()
        
        st_module.success(f"导入完成: {success_count} 成功, {failed_count} 失败")


def st_metadata_editor(st_module, kb):
    """元数据编辑页面"""
    st_module.header("📝 元数据编辑")
    
    # 搜索文档
    search_query = st_module.text_input("搜索文档", placeholder="输入关键词或文档ID")
    
    if not search_query:
        st_module.info("请输入搜索词查找文档")
        return
    
    # 检索
    results = kb.search(search_query, n_results=10)
    
    if not results:
        st_module.warning("未找到相关文档")
        return
    
    # 选择文档
    doc_options = [f"{r['chunk_id']} - {r['text'][:50]}..." for r in results]
    selected_idx = st_module.selectbox(
        "选择要编辑的文档",
        range(len(doc_options)),
        format_func=lambda i: doc_options[i]
    )
    
    selected = results[selected_idx]
    
    # 显示元数据
    st_module.subheader("当前元数据")
    
    col1, col2 = st_module.columns(2)
    
    with col1:
        new_title = st_module.text_input("标题", value=selected.get('metadata', {}).get('title', ''))
        new_layer = st_module.selectbox(
            "层级",
            ["company", "template", "historical"],
            index=["company", "template", "historical"].index(
                selected.get('layer', 'company')
            )
        )
    
    with col2:
        new_content_type = st_module.selectbox(
            "内容类型",
            ["product", "qualification", "case", "team", "template", "bid_success", "bid_failed"]
        )
        
        new_tags = st_module.text_input("标签（逗号分隔）", value=",".join(
            selected.get('metadata', {}).get('tags', [])
        ))
    
    # 历史标书特有
    if new_layer == "historical":
        st_module.subheader("投标信息")
        
        col1, col2, col3 = st_module.columns(3)
        
        with col1:
            new_bid_result = st_module.selectbox(
                "投标结果",
                ["success", "failed", "pending"]
            )
        
        with col2:
            new_bid_score = st_module.number_input("得分", 0.0, 100.0, 0.0)
        
        with col3:
            new_bid_rank = st_module.number_input("排名", 1, 99, 1)
    
    # 保存按钮
    if st_module.button("💾 保存修改", type="primary"):
        updates = {
            "title": new_title,
            "layer": new_layer,
            "content_type": new_content_type,
            "tags": [t.strip() for t in new_tags.split(",") if t.strip()]
        }
        
        if new_layer == "historical":
            updates["bid_result"] = new_bid_result
            updates["bid_score"] = new_bid_score
            updates["bid_rank"] = new_bid_rank
        
        doc_id = selected.get('metadata', {}).get('doc_id', '')
        if kb.update_metadata(doc_id, updates):
            st_module.success("元数据已更新")
        else:
            st_module.error("更新失败")


def st_search_page(st_module, kb):
    """知识检索页面"""
    st_module.header("🔍 知识检索")
    
    # 搜索框
    query = st_module.text_input("搜索关键词", placeholder="例如：智慧城市案例")
    
    # 过滤条件
    col1, col2, col3 = st_module.columns(3)
    
    with col1:
        filter_layer = st_module.multiselect(
            "知识层级",
            ["company", "template", "historical"],
            default=["company", "template", "historical"]
        )
    
    with col2:
        filter_content_type = st_module.multiselect(
            "内容类型",
            ["product", "qualification", "case", "team", "template", "bid_success", "bid_failed"],
            default=[]
        )
    
    with col3:
        n_results = st_module.slider("返回数量", 5, 50, 10)
    
    # 历史标书特有过滤
    if "historical" in filter_layer:
        col1, col2 = st_module.columns(2)
        
        with col1:
            success_only = st_module.checkbox("只看中标案例")
        
        with col2:
            min_score = st_module.slider("最低得分", 0, 100, 0)
    else:
        success_only = False
        min_score = 0
    
    # 搜索
    if query:
        from knowledge.layered_kb import KnowledgeLayer
        
        layers = [KnowledgeLayer(l) for l in filter_layer]
        
        results = kb.search(
            query,
            layers=layers,
            n_results=n_results
        )
        
        # 显示结果
        st_module.subheader(f"找到 {len(results)} 条结果")
        
        for i, result in enumerate(results):
            with st_module.expander(
                f"[{result['layer']}] {result['text'][:80]}...",
                expanded=(i < 3)
            ):
                st_module.write(f"**相关性**: {result['relevance']:.2%}")
                st_module.write(f"**层级**: {result['layer']}")
                st_module.write(f"**内容**: {result['text']}")
                
                # 显示元数据
                metadata = result.get('metadata', {})
                if metadata.get('bid_result'):
                    st_module.write(f"**投标结果**: {metadata['bid_result']}")
                if metadata.get('bid_score'):
                    st_module.write(f"**投标得分**: {metadata['bid_score']}")


def st_stats_page(st_module, kb):
    """统计面板"""
    st_module.header("📊 知识库统计")
    
    # 总体统计
    stats = kb.get_stats()
    
    col1, col2, col3 = st_module.columns(3)
    
    with col1:
        company_count = stats.get('company', {}).get('count', 0)
        st_module.metric("🏢 公司知识", company_count)
    
    with col2:
        template_count = stats.get('template', {}).get('count', 0)
        st_module.metric("📋 行业模板", template_count)
    
    with col3:
        historical_count = stats.get('historical', {}).get('count', 0)
        st_module.metric("📜 历史标书", historical_count)
    
    # 详细统计
    st_module.subheader("详细分布")
    
    # 按内容类型分布（模拟）
    import pandas as pd
    
    content_dist = pd.DataFrame({
        '类型': ['产品介绍', '资质证书', '项目案例', '团队简历', '模板', '中标案例', '未中标案例'],
        '数量': [12, 8, 25, 6, 15, 18, 7]
    })
    
    st_module.bar_chart(content_dist.set_index('类型'))
    
    # 最近更新
    st_module.subheader("最近更新")
    
    recent_docs = [
        {"title": "智慧城市项目案例", "layer": "company", "time": "2小时前"},
        {"title": "技术方案模板v2.0", "layer": "template", "time": "昨天"},
        {"title": "某市交通项目（中标）", "layer": "historical", "time": "3天前"},
    ]
    
    for doc in recent_docs:
        st_module.write(f"- [{doc['layer']}] {doc['title']} - {doc['time']}")


def get_content_types_for_layer(layer: str) -> List[str]:
    """获取层级对应的内容类型"""
    type_map = {
        "company": ["product", "qualification", "case", "team"],
        "template": ["template"],
        "historical": ["bid_success", "bid_failed"]
    }
    return type_map.get(layer, [])


def format_content_type(ct: str) -> str:
    """格式化内容类型"""
    name_map = {
        "product": "📦 产品介绍",
        "qualification": "📜 资质证书",
        "case": "💼 项目案例",
        "team": "👥 团队简历",
        "template": "📋 模板",
        "bid_success": "✅ 中标案例",
        "bid_failed": "❌ 未中标案例"
    }
    return name_map.get(ct, ct)


# ==================== 启动命令 ====================

def run_ui():
    """启动 Streamlit 界面"""
    import os
    os.system("streamlit run knowledge/ui.py --server.port 8503")


if __name__ == "__main__":
    # 创建知识库
    from knowledge import create_layered_kb
    kb = create_layered_kb()
    
    # 运行界面
    st_knowledge_manager(st, kb)