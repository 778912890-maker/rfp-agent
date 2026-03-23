#!/usr/bin/env python3
"""
评分模块测试脚本

测试内容：
1. 规则加载
2. 扣分检测
3. 评分计算
4. 报告生成
"""

import sys
from pathlib import Path

# 添加项目根目录
sys.path.insert(0, str(Path(__file__).parent.parent))

from scoring import ScoringEngine, ScoringContext, RuleLoader


def test_rule_loader():
    """测试规则加载"""
    print("=" * 60)
    print("测试规则加载")
    print("=" * 60)
    
    loader = RuleLoader()
    summary = loader.get_rules_summary()
    
    print(f"配置版本: {summary['version']}")
    print(f"扣分规则: {summary['deduction_rules_count']} 条")
    print(f"评分规则: {summary['scoring_rules_count']} 条")
    print(f"分类权重: {summary['category_weights']}")
    
    print("\n扣分规则按严重程度:")
    for severity, count in summary['deduction_rules_by_severity'].items():
        if count > 0:
            print(f"  - {severity.value}: {count} 条")
    
    print("\n评分规则按类型:")
    for rule_type, count in summary['scoring_rules_by_type'].items():
        if count > 0:
            print(f"  - {rule_type.value}: {count} 条")
    
    return True


def test_deduction_detection():
    """测试扣分检测"""
    print("\n" + "=" * 60)
    print("测试扣分检测")
    print("=" * 60)
    
    engine = ScoringEngine()
    
    # 测试用例
    test_cases = [
        {
            "name": "缺少资质证书",
            "content": "我方未提供ISO27001资质证书，但承诺中标后补齐。",
            "expected_severity": "critical"
        },
        {
            "name": "案例证明缺失",
            "content": "我方拥有丰富的项目经验，案例缺少合同证明文件。",
            "expected_severity": "high"
        },
        {
            "name": "团队配置不完整",
            "content": "项目团队成员已确定，但缺少人员配置详细说明。",
            "expected_severity": "medium"
        }
    ]
    
    for case in test_cases:
        print(f"\n测试: {case['name']}")
        print(f"内容: {case['content'][:50]}...")
        
        risks = engine.detect_deductions(case['content'])
        
        if risks:
            for risk in risks:
                print(f"  ⚠️  {risk.name} [{risk.severity.value}]")
                print(f"     扣分: {risk.deduction if risk.deduction else '废标'}")
                print(f"     建议: {risk.action}")
        else:
            print("  ✅ 未检测到风险")
    
    return True


def test_scoring():
    """测试评分计算"""
    print("\n" + "=" * 60)
    print("测试评分计算")
    print("=" * 60)
    
    engine = ScoringEngine()
    
    # 模拟评分标准
    criteria = [
        {
            "id": "tech_completeness",
            "item": "技术方案完整性",
            "max_score": 20,
            "description": "包含系统架构图、功能模块说明、实施方案等"
        },
        {
            "id": "price_competitiveness",
            "item": "报价竞争力",
            "max_score": 30,
            "description": "根据报价排名计算得分"
        },
        {
            "id": "qualification_completeness",
            "item": "资质完整性",
            "max_score": 15,
            "description": "企业资质、团队资质、业绩案例等"
        }
    ]
    
    # 模拟应答内容
    response_content = """
    一、技术方案
    
    1. 系统架构图
    本项目采用微服务架构，整体系统架构图如下：
    （架构图展示了前端层、应用层、服务层、数据层的完整设计）
    
    2. 功能模块说明
    系统包含以下核心功能模块：
    - 用户管理模块
    - 业务处理模块
    - 数据分析模块
    - 系统管理模块
    
    3. 实施方案
    项目实施分为四个阶段：
    第一阶段：需求调研与方案设计（2周）
    第二阶段：系统开发与测试（8周）
    第三阶段：系统部署与试运行（2周）
    第四阶段：验收与交付（1周）
    
    二、资质证明
    
    我方已获得以下资质证书：
    - ISO9001 质量管理体系认证
    - ISO27001 信息安全管理体系认证
    - CMMI3 级认证
    
    三、成功案例
    
    我方在智慧城市领域有丰富经验，已完成多个类似项目。
    """
    
    # 评分上下文
    context = ScoringContext(
        quote_price=980000,
        budget_limit=1000000,
        lowest_price=950000
    )
    
    # 执行评分
    result = engine.score(response_content, criteria, context)
    
    print(f"\n总体得分: {result.total_score} / {result.max_score}")
    print(f"得分率: {result.percentage}%")
    print(f"置信度: {result.confidence}")
    print(f"得分区间: {result.score_range[0]:.1f} ~ {result.score_range[1]:.1f}")
    
    print("\n各项得分:")
    for cs in result.criteria_scores:
        status = "✅" if cs.percentage >= 80 else "⚠️" if cs.percentage >= 60 else "❌"
        print(f"  {status} {cs.criterion_name}: {cs.score:.1f}/{cs.max_score} ({cs.percentage:.1f}%)")
        print(f"     规则类型: {cs.rule_type.value}, 置信度: {cs.confidence}")
    
    if result.deduction_risks:
        print("\n扣分风险:")
        for risk in result.deduction_risks:
            print(f"  ⚠️  {risk.name} [{risk.severity.value}]")
    
    if result.priority_actions:
        print("\n优先行动项:")
        for action in result.priority_actions[:5]:
            print(f"  - {action}")
    
    return True


def test_report_generation():
    """测试报告生成"""
    print("\n" + "=" * 60)
    print("测试报告生成")
    print("=" * 60)
    
    engine = ScoringEngine()
    
    # 简单测试
    criteria = [{"id": "test", "item": "测试项", "max_score": 10}]
    content = "测试内容"
    
    result = engine.score(content, criteria)
    report = engine.generate_report(result, project_name="测试项目")
    
    print(report.to_markdown())
    
    return True


def test_rule_modification():
    """测试规则修改（不修改代码）"""
    print("\n" + "=" * 60)
    print("测试规则修改")
    print("=" * 60)
    
    loader = RuleLoader()
    
    # 查看当前规则数
    before_count = len(loader.deduction_rules)
    print(f"当前扣分规则数: {before_count}")
    
    # 新增一个测试规则
    new_rule = {
        "id": "test_rule_demo",
        "name": "测试规则（演示用）",
        "severity": "low",
        "patterns": ["测试模式匹配"],
        "deduction": 1,
        "action": "这是测试规则，实际使用时可删除"
    }
    
    # 注意：这里会实际修改 rules.yaml
    # success = loader.add_deduction_rule(new_rule)
    # print(f"新增规则: {'成功' if success else '失败'}")
    print("（跳过实际修改，仅演示 API）")
    
    # 演示禁用规则
    # loader.disable_rule("test_rule_demo")
    print("（跳过禁用操作，仅演示 API）")
    
    # 演示修改权重
    # loader.update_category_weights({"technical": 0.6, "commercial": 0.25, "qualification": 0.15})
    print("（跳过权重修改，仅演示 API）")
    
    print("\n可用的运行时修改 API:")
    print("  - loader.add_deduction_rule(rule_dict)")
    print("  - loader.add_scoring_rule(rule_dict)")
    print("  - loader.disable_rule(rule_id)")
    print("  - loader.enable_rule(rule_id)")
    print("  - loader.update_category_weights(weights_dict)")
    
    return True


def main():
    """运行所有测试"""
    print("RFP 评分模块测试")
    print("=" * 60)
    
    tests = [
        ("规则加载", test_rule_loader),
        ("扣分检测", test_deduction_detection),
        ("评分计算", test_scoring),
        ("报告生成", test_report_generation),
        ("规则修改", test_rule_modification),
    ]
    
    results = []
    for name, test_func in tests:
        try:
            success = test_func()
            results.append((name, "✅ 通过" if success else "❌ 失败"))
        except Exception as e:
            results.append((name, f"❌ 错误: {e}"))
    
    print("\n" + "=" * 60)
    print("测试结果汇总")
    print("=" * 60)
    for name, status in results:
        print(f"  {name}: {status}")


if __name__ == "__main__":
    main()