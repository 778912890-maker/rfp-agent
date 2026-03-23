# smart_mapping.py - 智能字段映射

"""
智能映射 + 手动校正：
1. 用户上传任意格式的 Excel
2. AI 自动识别列名，映射到标准字段
3. 用户可手动调整映射关系
4. 支持保存映射模板，下次复用
"""

import re
import json
from pathlib import Path
from typing import Dict, List, Optional, Tuple
from dataclasses import dataclass


# ==================== 标准字段定义 ====================

STANDARD_FIELDS = {
    # 项目基本信息
    "project_name": {
        "display": "项目名称",
        "required": True,
        "aliases": ["项目名称", "工程名称", "合同名称", "项目名", "project_name", "name"]
    },
    "client": {
        "display": "客户名称",
        "required": True,
        "aliases": ["客户名称", "业主", "甲方", "委托方", "客户", "client", "customer"]
    },
    "contract_amount": {
        "display": "合同金额(万元)",
        "required": True,
        "aliases": ["合同金额", "金额", "中标金额", "项目金额", "金额(万元)", "contract_amount", "amount"]
    },
    "industry": {
        "display": "行业",
        "required": False,
        "aliases": ["行业", "所属行业", "业务领域", "行业类型", "industry"]
    },

    # 时间信息
    "start_date": {
        "display": "开始日期",
        "required": False,
        "aliases": ["开始日期", "开工日期", "合同开始", "起始日期", "start_date", "start"]
    },
    "end_date": {
        "display": "结束日期",
        "required": False,
        "aliases": ["结束日期", "完工日期", "合同结束", "截止日期", "end_date", "end"]
    },

    # 技术信息
    "tech_stack": {
        "display": "技术栈",
        "required": False,
        "aliases": ["技术栈", "技术方案", "技术架构", "关键技术", "tech_stack", "technology"]
    },
    "description": {
        "display": "项目描述",
        "required": False,
        "aliases": ["项目描述", "项目简介", "项目概述", "建设内容", "description", "content"]
    },
    "highlights": {
        "display": "项目亮点",
        "required": False,
        "aliases": ["项目亮点", "创新点", "特色", "优势", "highlights", "features"]
    },

    # 团队信息
    "team_size": {
        "display": "团队规模",
        "required": False,
        "aliases": ["团队规模", "人数", "团队人数", "投入人数", "team_size"]
    },
    "project_manager": {
        "display": "项目经理",
        "required": False,
        "aliases": ["项目经理", "负责人", "PM", "project_manager"]
    },

    # 其他
    "project_type": {
        "display": "项目类型",
        "required": False,
        "aliases": ["项目类型", "项目类别", "工程类型", "project_type"]
    },
    "status": {
        "display": "项目状态",
        "required": False,
        "aliases": ["项目状态", "状态", "完成情况", "status"]
    },
}


# ==================== 智能映射器 ====================

@dataclass
class MappingResult:
    """映射结果"""
    source_column: str       # 原始列名
    target_field: str        # 目标字段
    confidence: float        # 置信度 (0-1)
    is_manual: bool = False  # 是否手动指定


class SmartMapper:
    """智能字段映射器"""

    def __init__(self):
        self.field_aliases = STANDARD_FIELDS
        self.saved_mappings = {}  # 保存的映射模板

    def analyze_columns(self, columns: List[str]) -> Dict[str, MappingResult]:
        """
        分析 Excel 列名，自动映射到标准字段

        Args:
            columns: Excel 列名列表

        Returns:
            {原始列名: MappingResult}
        """
        results = {}
        used_fields = set()

        for col in columns:
            col_clean = self._clean_column_name(col)
            best_match = None
            best_score = 0

            # 遍历所有标准字段
            for field_name, field_info in self.field_aliases.items():
                if field_name in used_fields:
                    continue

                # 计算相似度
                score = self._calculate_similarity(col_clean, field_info["aliases"])

                if score > best_score:
                    best_score = score
                    best_match = field_name

            if best_match and best_score > 0.3:  # 置信度阈值
                results[col] = MappingResult(
                    source_column=col,
                    target_field=best_match,
                    confidence=best_score,
                    is_manual=False
                )
                used_fields.add(best_match)
            else:
                # 未匹配上，标记为忽略
                results[col] = MappingResult(
                    source_column=col,
                    target_field="__ignore__",
                    confidence=0,
                    is_manual=False
                )

        return results

    def _clean_column_name(self, name: str) -> str:
        """清理列名"""
        # 去除空格、特殊字符
        name = name.strip()
        name = re.sub(r'[\s\-_\(\)（）\[\]【】]+', '', name)
        return name.lower()

    def _calculate_similarity(self, source: str, aliases: List[str]) -> float:
        """计算相似度"""
        max_score = 0

        for alias in aliases:
            alias_clean = self._clean_column_name(alias)

            # 完全匹配
            if source == alias_clean:
                return 1.0

            # 包含匹配
            if source in alias_clean or alias_clean in source:
                score = 0.8
                max_score = max(max_score, score)

            # Jaccard 相似度
            score = self._jaccard_similarity(source, alias_clean)
            max_score = max(max_score, score)

        return max_score

    def _jaccard_similarity(self, s1: str, s2: str) -> float:
        """Jaccard 相似度（基于字符）"""
        if not s1 or not s2:
            return 0

        set1 = set(s1)
        set2 = set(s2)

        intersection = len(set1 & set2)
        union = len(set1 | set2)

        return intersection / union if union > 0 else 0

    def manual_override(self, mappings: Dict[str, MappingResult],
                        column: str, target_field: str) -> Dict[str, MappingResult]:
        """
        手动覆盖映射

        Args:
            mappings: 当前映射结果
            column: 要修改的列名
            target_field: 新的目标字段

        Returns:
            更新后的映射结果
        """
        if column in mappings:
            # 如果该字段已被其他列占用，先释放
            old_field = mappings[column].target_field
            for col, result in mappings.items():
                if result.target_field == target_field:
                    # 将原来的列改为忽略
                    mappings[col] = MappingResult(
                        source_column=col,
                        target_field="__ignore__",
                        confidence=0,
                        is_manual=True
                    )

            # 设置新映射
            mappings[column] = MappingResult(
                source_column=column,
                target_field=target_field,
                confidence=1.0,
                is_manual=True
            )

        return mappings

    def save_mapping_template(self, name: str, mappings: Dict[str, MappingResult]):
        """保存映射模板"""
        template = {
            column: result.target_field
            for column, result in mappings.items()
            if result.target_field != "__ignore__"
        }
        self.saved_mappings[name] = template

    def load_mapping_template(self, name: str, columns: List[str]) -> Dict[str, MappingResult]:
        """加载映射模板"""
        if name not in self.saved_mappings:
            return self.analyze_columns(columns)

        template = self.saved_mappings[name]
        results = {}

        for col in columns:
            if col in template:
                results[col] = MappingResult(
                    source_column=col,
                    target_field=template[col],
                    confidence=1.0,
                    is_manual=True
                )
            else:
                results[col] = MappingResult(
                    source_column=col,
                    target_field="__ignore__",
                    confidence=0,
                    is_manual=False
                )

        return results

    def get_missing_required_fields(self, mappings: Dict[str, MappingResult]) -> List[str]:
        """获取缺失的必填字段"""
        mapped_fields = {r.target_field for r in mappings.values()}
        missing = []

        for field_name, field_info in self.field_aliases.items():
            if field_info["required"] and field_name not in mapped_fields:
                missing.append(field_info["display"])

        return missing


# ==================== Excel 解析器 ====================

class ExcelParser:
    """Excel 解析器 - 支持智能映射"""

    def __init__(self):
        self.mapper = SmartMapper()

    def parse_with_mapping(
        self,
        file_path: str,
        mappings: Dict[str, MappingResult]
    ) -> Tuple[List[Dict], List[str]]:
        """
        根据映射解析 Excel

        Returns:
            (解析结果列表, 错误信息列表)
        """
        import pandas as pd

        df = pd.read_excel(file_path)
        results = []
        errors = []

        for idx, row in df.iterrows():
            record = {"_row": idx + 2}  # 行号（从2开始，因为第1行是表头）

            for col, mapping in mappings.items():
                if mapping.target_field == "__ignore__":
                    continue

                value = row.get(col)
                if pd.isna(value):
                    value = None

                # 类型转换
                if mapping.target_field == "contract_amount" and value:
                    try:
                        # 处理各种金额格式
                        if isinstance(value, str):
                            value = re.sub(r'[^\d.]', '', value)
                        record[mapping.target_field] = float(value)
                    except:
                        errors.append(f"第{idx+2}行: 金额格式错误 '{value}'")
                        continue

                elif mapping.target_field == "team_size" and value:
                    try:
                        record[mapping.target_field] = int(float(value))
                    except:
                        pass

                elif mapping.target_field in ["tech_stack", "highlights"] and value:
                    # 分割为数组
                    if isinstance(value, str):
                        record[mapping.target_field] = [v.strip() for v in re.split(r'[,，、;；\n]+', value) if v.strip()]
                    else:
                        record[mapping.target_field] = [str(value)]
                else:
                    record[mapping.target_field] = value

            results.append(record)

        return results, errors


# ==================== 使用示例 ====================

def demo():
    """演示智能映射"""
    mapper = SmartMapper()

    # 模拟用户上传的 Excel 列名
    columns = ["项目名", "客户公司", "中标金额(万)", "所属行业",
               "技术方案", "开工时间", "竣工时间", "项目简介", "投入人数"]

    # 自动分析
    print("=== 自动映射结果 ===")
    mappings = mapper.analyze_columns(columns)

    for col, result in mappings.items():
        status = "✅" if result.confidence > 0.5 else "⚠️" if result.confidence > 0 else "❌"
        print(f"{status} '{col}' → {result.target_field} (置信度: {result.confidence:.2f})")

    # 检查必填字段
    missing = mapper.get_missing_required_fields(mappings)
    if missing:
        print(f"\n⚠️ 缺失必填字段: {missing}")

    # 模拟用户手动调整
    print("\n=== 手动调整后 ===")
    mappings = mapper.manual_override(mappings, "客户公司", "client")
    mappings = mapper.manual_override(mappings, "中标金额(万)", "contract_amount")

    for col, result in mappings.items():
        manual_tag = "[手动]" if result.is_manual else ""
        print(f"'{col}' → {result.target_field} {manual_tag}")

    # 保存映射模板
    mapper.save_mapping_template("my_template", mappings)
    print("\n✅ 映射模板已保存为 'my_template'")


if __name__ == "__main__":
    demo()