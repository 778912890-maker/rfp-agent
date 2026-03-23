# knowledge/schema.py
"""
JSON Schema 元数据定义

优势：
1. 标准化：业界通用格式
2. 校验：自动验证元数据完整性
3. 文档：Schema 即文档
4. 扩展：易于添加新字段
"""

# JSON Schema 定义
KNOWLEDGE_METADATA_SCHEMA = {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "title": "KnowledgeMetadata",
    "description": "三层知识库元数据规范",
    "type": "object",
    "required": ["doc_id", "title", "layer", "content_type", "format"],
    "properties": {
        # === 基础字段 ===
        "doc_id": {
            "type": "string",
            "description": "文档唯一ID",
            "pattern": "^[a-zA-Z0-9_]{8,32}$"
        },
        "title": {
            "type": "string",
            "description": "文档标题",
            "minLength": 1,
            "maxLength": 200
        },
        "layer": {
            "type": "string",
            "enum": ["company", "template", "historical"],
            "description": "知识层级"
        },
        "content_type": {
            "type": "string",
            "enum": ["product", "qualification", "case", "team", "template", "bid_success", "bid_failed"],
            "description": "内容类型"
        },
        "format": {
            "type": "string",
            "enum": ["pdf", "word", "html", "markdown", "image"],
            "description": "文档格式"
        },
        
        # === 来源信息 ===
        "source_file": {"type": "string"},
        "source_path": {"type": "string"},
        "created_at": {"type": "string", "format": "date-time"},
        "updated_at": {"type": "string", "format": "date-time"},
        
        # === 第1层：公司知识 ===
        "company_id": {"type": "string"},
        "department": {"type": "string"},
        "owner": {"type": "string", "description": "责任人"},
        
        # === 第2层：行业模板 ===
        "industry": {"type": "string", "description": "行业"},
        "template_category": {
            "type": "string",
            "enum": ["technical", "implementation", "operation", "service"],
            "description": "模板类型"
        },
        "version": {"type": "string"},
        
        # === 第3层：历史标书 ===
        "bid_result": {
            "type": "string",
            "enum": ["success", "failed", "pending"],
            "description": "投标结果"
        },
        "bid_score": {
            "type": "number",
            "minimum": 0,
            "maximum": 100,
            "description": "投标得分"
        },
        "bid_rank": {
            "type": "integer",
            "minimum": 1,
            "description": "投标排名"
        },
        "bid_budget": {
            "type": "number",
            "minimum": 0,
            "description": "项目预算"
        },
        "competitor_count": {
            "type": "integer",
            "minimum": 0,
            "description": "竞争对手数量"
        },
        "win_analysis": {
            "type": "string",
            "description": "中标原因分析（成功案例）"
        },
        "lose_analysis": {
            "type": "string",
            "description": "失标原因分析（失败案例）"
        },
        
        # === 质量标签 ===
        "quality_score": {
            "type": "number",
            "minimum": 0,
            "maximum": 100,
            "default": 0
        },
        "verified": {
            "type": "boolean",
            "default": False,
            "description": "是否已审核"
        },
        "tags": {
            "type": "array",
            "items": {"type": "string"},
            "description": "标签列表"
        },
        
        # === 扩展字段 ===
        "extra": {
            "type": "object",
            "description": "自定义扩展字段"
        }
    },
    
    # 条件校验：历史标书必须有 bid_result
    "if": {"properties": {"layer": {"const": "historical"}}},
    "then": {"required": ["bid_result"]}
}


def validate_metadata(metadata: dict) -> tuple:
    """
    校验元数据
    
    Returns:
        (is_valid, errors)
    """
    try:
        import jsonschema
        jsonschema.validate(metadata, KNOWLEDGE_METADATA_SCHEMA)
        return True, []
    except jsonschema.ValidationError as e:
        return False, [str(e)]
    except ImportError:
        # jsonschema 未安装，跳过校验
        return True, []


def get_schema_documentation() -> str:
    """生成 Schema 文档"""
    doc = ["# 知识库元数据规范", ""]
    
    props = KNOWLEDGE_METADATA_SCHEMA["properties"]
    required = KNOWLEDGE_METADATA_SCHEMA["required"]
    
    doc.append("## 必填字段")
    for field in required:
        if field in props:
            doc.append(f"- **{field}**: {props[field].get('description', '')}")
    
    doc.append("")
    doc.append("## 可选字段")
    
    for field, schema in props.items():
        if field not in required:
            desc = schema.get('description', '')
            enum = schema.get('enum', [])
            enum_str = f" ({'/'.join(enum)})" if enum else ""
            doc.append(f"- **{field}**: {desc}{enum_str}")
    
    return "\n".join(doc)


# 各层级的 Schema 变体
COMPANY_METADATA_SCHEMA = {
    **KNOWLEDGE_METADATA_SCHEMA,
    "required": KNOWLEDGE_METADATA_SCHEMA["required"] + ["company_id"]
}

TEMPLATE_METADATA_SCHEMA = {
    **KNOWLEDGE_METADATA_SCHEMA,
    "required": KNOWLEDGE_METADATA_SCHEMA["required"] + ["industry", "template_category"]
}

HISTORICAL_METADATA_SCHEMA = {
    **KNOWLEDGE_METADATA_SCHEMA,
    "required": KNOWLEDGE_METADATA_SCHEMA["required"] + ["bid_result"]
}


if __name__ == "__main__":
    print(get_schema_documentation())