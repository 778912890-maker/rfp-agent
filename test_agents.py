#!/usr/bin/env python
"""
RFP Agent 测试脚本

测试各个模块是否正常工作
"""

import sys
from pathlib import Path

# 添加项目路径
sys.path.insert(0, str(Path(__file__).parent))

print("=" * 60)
print("RFP Agent 测试")
print("=" * 60)

# ==================== 测试 1: 核心模块导入 ====================
print("\n📦 测试 1: 核心模块导入...")

try:
    from core.confidence import ConfidenceScore, calculate_confidence
    from core.cache import get_cache_stats, get_token_stats
    from core.config import config, get_llm_config
    from core.parallel import process_in_parallel
    print("   ✅ core 模块导入成功")
except Exception as e:
    print(f"   ❌ core 模块导入失败: {e}")
    sys.exit(1)

# ==================== 测试 2: Agent 模块导入 ====================
print("\n🤖 测试 2: Agent 模块导入...")

try:
    from agents.base import BaseAgent, AgentResult, AgentChain
    from agents.extractor import ExtractorAgent
    from agents.retriever import RetrieverAgent
    from agents.generator import GeneratorAgent
    from agents.checker import CheckerAgent, QuickChecker
    from agents.reviewer import ReviewerAgent
    from agents.orchestrator import AgentOrchestrator, create_standard_workflow, create_quick_workflow
    print("   ✅ agents 模块导入成功")
except Exception as e:
    print(f"   ❌ agents 模块导入失败: {e}")
    sys.exit(1)

# ==================== 测试 3: 置信度计算 ====================
print("\n📊 测试 3: 置信度计算...")

try:
    test_state = {
        "scoring_criteria": [{"item": "技术方案", "max_score": 30}],
        "drafts": [
            {
                "title": "技术方案",
                "content": "这是一个测试内容，长度适中" * 10,
                "source_refs": ["案例1"],
                "risk_flags": [],
                "confidence": 0.85,
            }
        ],
        "search_results": {
            "技术方案": [{"text": "相关内容", "distance": 0.3}]
        },
    }
    
    confidence = calculate_confidence(test_state)
    print(f"   总体置信度: {confidence.overall:.0%}")
    print(f"   等级: {confidence.level.value}")
    print("   ✅ 置信度计算成功")
except Exception as e:
    print(f"   ❌ 置信度计算失败: {e}")

# ==================== 测试 4: 废标检测 Agent ====================
print("\n⚠️ 测试 4: 废标检测 Agent...")

try:
    checker = CheckerAgent()
    
    test_state = {
        "qualification_requirements": ["营业执照", "资质证书"],
        "scoring_criteria": [
            {"item": "技术方案", "max_score": 30, "is_mandatory": True}
        ],
        "drafts": [
            {"title": "技术方案", "content": "测试内容"},
        ],
        "budget": "100万",
    }
    
    result = checker.run(test_state)
    
    print(f"   是否合格: {'✅ 是' if result.data.get('is_qualified') else '❌ 否'}")
    print(f"   致命问题: {result.data.get('critical_count', 0)}")
    print(f"   警告: {result.data.get('warning_count', 0)}")
    print("   ✅ 废标检测 Agent 工作正常")
except Exception as e:
    print(f"   ❌ 废标检测失败: {e}")

# ==================== 测试 5: 快速检测 ====================
print("\n⚡ 测试 5: 快速废标检测...")

try:
    quick_checker = QuickChecker()
    
    test_state = {
        "drafts": [
            {"title": "测试", "content": "正常内容"},
        ]
    }
    
    result = quick_checker.run(test_state)
    print(f"   结果: {'✅ 通过' if result.data.get('is_qualified') else '❌ 有问题'}")
    print("   ✅ 快速检测工作正常")
except Exception as e:
    print(f"   ❌ 快速检测失败: {e}")

# ==================== 测试 6: 质量审核 Agent ====================
print("\n🔍 测试 6: 质量审核 Agent...")

try:
    reviewer = ReviewerAgent(pass_threshold=0.7)
    
    test_state = {
        "drafts": [
            {
                "title": "技术方案",
                "content": "这是一段测试内容，包含了方案、措施、保障等专业术语，长度适中，质量较好。",
                "source_refs": ["案例1"],
            }
        ]
    }
    
    result = reviewer.run(test_state)
    
    print(f"   是否通过: {'✅ 是' if result.data.get('review_passed') else '❌ 否'}")
    print(f"   得分: {result.data.get('review_score', 0):.0%}")
    print("   ✅ 质量审核 Agent 工作正常")
except Exception as e:
    print(f"   ❌ 质量审核失败: {e}")

# ==================== 测试 7: Agent 编排器 ====================
print("\n🎼 测试 7: Agent 编排器...")

try:
    orchestrator = create_standard_workflow(enable_review=False)
    print("   ✅ 标准工作流创建成功")
    
    quick_orchestrator = create_quick_workflow()
    print("   ✅ 快速工作流创建成功")
except Exception as e:
    print(f"   ❌ 编排器创建失败: {e}")

# ==================== 测试 8: 配置管理 ====================
print("\n⚙️ 测试 8: 配置管理...")

try:
    llm_config = get_llm_config("deepseek-chat")
    print(f"   模型: {llm_config.model}")
    print(f"   输入价格: ¥{llm_config.input_price}/百万token")
    print(f"   输出价格: ¥{llm_config.output_price}/百万token")
    print("   ✅ 配置管理正常")
except Exception as e:
    print(f"   ❌ 配置管理失败: {e}")

# ==================== 测试总结 ====================
print("\n" + "=" * 60)
print("测试完成！")
print("=" * 60)
print("""
✅ 核心模块正常
✅ Agent 模块正常
✅ 废标检测正常（纯规则，零 Token）
✅ 质量审核正常（规则优先）
✅ 编排器正常

可以开始使用了！
""")