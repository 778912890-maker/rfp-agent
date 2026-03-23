# test_query.py - 知识库查询测试

import os
os.environ["HF_ENDPOINT"] = "https://hf-mirror.com"

from knowledge_base import KnowledgeBase

def test_query():
    """测试：模拟用户提问，从知识库检索相关段落"""
    
    # 1. 连接已有知识库
    kb = KnowledgeBase(persist_dir="./sample_data/chroma_db")
    kb.create_collection("rfp_test")
    
    # 2. 用户提问
    question = "我们以前做过类似的智慧城市项目吗？"
    print(f"用户提问: {question}\n")
    
    # 3. 检索相关段落
    results = kb.search(question, n_results=3)
    
    # 4. 展示结果
    for i, r in enumerate(results, 1):
        print(f"[{i}] 相关度: {1-r['distance']:.2%}")
        print(f"    来源: {r['metadata']['source_file']}")
        print(f"    章节: {r['metadata']['section']}")
        print(f"    类型: {r['metadata']['content_type']}")
        print(f"    内容: {r['text'][:150]}...\n")

if __name__ == "__main__":
    test_query()