# scoring/rule_loader.py
"""
规则加载器 - 热加载规则配置

特性:
- 懒加载 + 文件变更自动重载
- 支持运行时新增规则
- 配置校验
"""

import yaml
import logging
from pathlib import Path
from typing import Dict, List, Optional, Any
from datetime import datetime

from .models import (
    RuleConfig,
    DeductionRule,
    ScoringRule,
    CategoryWeight,
    Severity,
    RuleType
)

logger = logging.getLogger(__name__)


class RuleLoader:
    """规则配置加载器"""
    
    DEFAULT_CONFIG_PATH = "scoring/rules.yaml"
    
    def __init__(self, config_path: Optional[str] = None):
        """
        初始化加载器
        
        Args:
            config_path: 配置文件路径，默认为 scoring/rules.yaml
        """
        self.config_path = Path(config_path or self.DEFAULT_CONFIG_PATH)
        self._config: Optional[RuleConfig] = None
        self._last_modified: float = 0
        self._load_errors: List[str] = []
    
    @property
    def config(self) -> RuleConfig:
        """获取配置（自动热加载）"""
        if self._should_reload():
            self._load()
        return self._config
    
    @property
    def deduction_rules(self) -> List[DeductionRule]:
        """获取扣分规则"""
        return [r for r in self.config.deduction_rules if r.enabled]
    
    @property
    def scoring_rules(self) -> List[ScoringRule]:
        """获取评分规则"""
        return [r for r in self.config.scoring_rules if r.enabled]
    
    @property
    def category_weights(self) -> CategoryWeight:
        """获取分类权重"""
        return self.config.category_weights
    
    def _should_reload(self) -> bool:
        """检查是否需要重新加载"""
        if not self._config:
            return True
        
        if not self.config_path.exists():
            return False
        
        try:
            mtime = self.config_path.stat().st_mtime
            return mtime > self._last_modified
        except Exception as e:
            logger.warning(f"检查文件变更失败: {e}")
            return False
    
    def _load(self) -> None:
        """加载配置文件"""
        self._load_errors = []
        
        if not self.config_path.exists():
            logger.warning(f"配置文件不存在: {self.config_path}，使用默认配置")
            self._config = self._get_default_config()
            self._last_modified = 0
            return
        
        try:
            with open(self.config_path, 'r', encoding='utf-8') as f:
                data = yaml.safe_load(f)
            
            # 解析为 Pydantic 模型
            self._config = self._parse_config(data)
            self._last_modified = self.config_path.stat().st_mtime
            
            logger.info(f"配置加载成功: {self.config_path}")
            logger.info(f"  - 扣分规则: {len(self.deduction_rules)} 条")
            logger.info(f"  - 评分规则: {len(self.scoring_rules)} 条")
            
        except Exception as e:
            logger.error(f"配置加载失败: {e}")
            self._load_errors.append(str(e))
            self._config = self._get_default_config()
    
    def _parse_config(self, data: Dict[str, Any]) -> RuleConfig:
        """解析配置数据"""
        # 解析分类权重
        weights_data = data.get('category_weights', {})
        category_weights = CategoryWeight(
            technical=weights_data.get('technical', 0.5),
            commercial=weights_data.get('commercial', 0.3),
            qualification=weights_data.get('qualification', 0.2)
        )
        
        # 验证权重总和
        if not category_weights.validate_total():
            logger.warning("分类权重总和不为1，将自动归一化")
            total = category_weights.technical + category_weights.commercial + category_weights.qualification
            if total > 0:
                category_weights.technical /= total
                category_weights.commercial /= total
                category_weights.qualification /= total
        
        # 解析扣分规则
        deduction_rules = []
        for rule_data in data.get('deduction_rules', []):
            try:
                rule = DeductionRule(
                    id=rule_data['id'],
                    name=rule_data['name'],
                    severity=Severity(rule_data.get('severity', 'medium')),
                    patterns=rule_data.get('patterns', []),
                    condition=rule_data.get('condition'),
                    deduction=rule_data.get('deduction'),
                    action=rule_data.get('action', ''),
                    enabled=rule_data.get('enabled', True)
                )
                deduction_rules.append(rule)
            except Exception as e:
                logger.warning(f"解析扣分规则失败: {rule_data.get('id', 'unknown')} - {e}")
        
        # 解析评分规则
        scoring_rules = []
        for rule_data in data.get('scoring_rules', []):
            try:
                criteria = []
                for item_data in rule_data.get('criteria', []):
                    from .models import ChecklistItem
                    criteria.append(ChecklistItem(
                        item=item_data['item'],
                        weight=item_data.get('weight', 1.0),
                        required=item_data.get('required', False),
                        keywords=item_data.get('keywords', [])
                    ))
                
                rule = ScoringRule(
                    id=rule_data['id'],
                    name=rule_data['name'],
                    type=RuleType(rule_data.get('type', 'llm')),
                    max_score=rule_data.get('max_score'),
                    criteria=criteria,
                    formula=rule_data.get('formula'),
                    fallback=rule_data.get('fallback', 'llm'),
                    enabled=rule_data.get('enabled', True)
                )
                scoring_rules.append(rule)
            except Exception as e:
                logger.warning(f"解析评分规则失败: {rule_data.get('id', 'unknown')} - {e}")
        
        return RuleConfig(
            version=data.get('version', '1.0'),
            category_weights=category_weights,
            deduction_rules=deduction_rules,
            scoring_rules=scoring_rules
        )
    
    def _get_default_config(self) -> RuleConfig:
        """获取默认配置"""
        return RuleConfig(
            version="1.0-default",
            category_weights=CategoryWeight(),
            deduction_rules=[],
            scoring_rules=[]
        )
    
    # ==================== 运行时修改 ====================
    
    def add_deduction_rule(self, rule: Dict[str, Any]) -> bool:
        """
        新增扣分规则
        
        Args:
            rule: 规则字典
        
        Returns:
            是否成功
        """
        try:
            # 读取现有配置
            with open(self.config_path, 'r', encoding='utf-8') as f:
                data = yaml.safe_load(f) or {}
            
            # 确保有 deduction_rules 列表
            if 'deduction_rules' not in data:
                data['deduction_rules'] = []
            
            # 检查 ID 是否重复
            existing_ids = [r['id'] for r in data['deduction_rules']]
            if rule['id'] in existing_ids:
                logger.warning(f"规则ID已存在: {rule['id']}")
                return False
            
            # 设置默认值
            rule.setdefault('severity', 'medium')
            rule.setdefault('patterns', [])
            rule.setdefault('enabled', True)
            
            # 添加规则
            data['deduction_rules'].append(rule)
            
            # 写回文件
            with open(self.config_path, 'w', encoding='utf-8') as f:
                yaml.safe_dump(data, f, allow_unicode=True, default_flow_style=False)
            
            logger.info(f"新增扣分规则: {rule['id']}")
            return True
            
        except Exception as e:
            logger.error(f"新增规则失败: {e}")
            return False
    
    def add_scoring_rule(self, rule: Dict[str, Any]) -> bool:
        """
        新增评分规则
        
        Args:
            rule: 规则字典
        
        Returns:
            是否成功
        """
        try:
            with open(self.config_path, 'r', encoding='utf-8') as f:
                data = yaml.safe_load(f) or {}
            
            if 'scoring_rules' not in data:
                data['scoring_rules'] = []
            
            existing_ids = [r['id'] for r in data['scoring_rules']]
            if rule['id'] in existing_ids:
                logger.warning(f"规则ID已存在: {rule['id']}")
                return False
            
            rule.setdefault('type', 'llm')
            rule.setdefault('enabled', True)
            rule.setdefault('criteria', [])
            
            data['scoring_rules'].append(rule)
            
            with open(self.config_path, 'w', encoding='utf-8') as f:
                yaml.safe_dump(data, f, allow_unicode=True, default_flow_style=False)
            
            logger.info(f"新增评分规则: {rule['id']}")
            return True
            
        except Exception as e:
            logger.error(f"新增规则失败: {e}")
            return False
    
    def update_category_weights(self, weights: Dict[str, float]) -> bool:
        """
        更新分类权重
        
        Args:
            weights: 新权重字典
        
        Returns:
            是否成功
        """
        try:
            with open(self.config_path, 'r', encoding='utf-8') as f:
                data = yaml.safe_load(f) or {}
            
            data.setdefault('category_weights', {})
            data['category_weights'].update(weights)
            
            with open(self.config_path, 'w', encoding='utf-8') as f:
                yaml.safe_dump(data, f, allow_unicode=True, default_flow_style=False)
            
            logger.info(f"更新分类权重: {weights}")
            return True
            
        except Exception as e:
            logger.error(f"更新权重失败: {e}")
            return False
    
    def disable_rule(self, rule_id: str) -> bool:
        """禁用规则"""
        return self._set_rule_enabled(rule_id, False)
    
    def enable_rule(self, rule_id: str) -> bool:
        """启用规则"""
        return self._set_rule_enabled(rule_id, True)
    
    def _set_rule_enabled(self, rule_id: str, enabled: bool) -> bool:
        """设置规则启用状态"""
        try:
            with open(self.config_path, 'r', encoding='utf-8') as f:
                data = yaml.safe_load(f) or {}
            
            # 检查扣分规则
            for rule in data.get('deduction_rules', []):
                if rule['id'] == rule_id:
                    rule['enabled'] = enabled
                    break
            else:
                # 检查评分规则
                for rule in data.get('scoring_rules', []):
                    if rule['id'] == rule_id:
                        rule['enabled'] = enabled
                        break
                else:
                    logger.warning(f"规则不存在: {rule_id}")
                    return False
            
            with open(self.config_path, 'w', encoding='utf-8') as f:
                yaml.safe_dump(data, f, allow_unicode=True, default_flow_style=False)
            
            logger.info(f"{'启用' if enabled else '禁用'}规则: {rule_id}")
            return True
            
        except Exception as e:
            logger.error(f"修改规则状态失败: {e}")
            return False
    
    def get_rule(self, rule_id: str) -> Optional[Any]:
        """获取指定规则"""
        for rule in self.deduction_rules:
            if rule.id == rule_id:
                return rule
        for rule in self.scoring_rules:
            if rule.id == rule_id:
                return rule
        return None
    
    def get_rules_summary(self) -> Dict[str, Any]:
        """获取规则摘要"""
        return {
            "version": self.config.version,
            "config_path": str(self.config_path),
            "last_modified": datetime.fromtimestamp(self._last_modified).isoformat() if self._last_modified else None,
            "category_weights": {
                "technical": self.category_weights.technical,
                "commercial": self.category_weights.commercial,
                "qualification": self.category_weights.qualification
            },
            "deduction_rules_count": len(self.deduction_rules),
            "scoring_rules_count": len(self.scoring_rules),
            "deduction_rules_by_severity": {
                severity: len([r for r in self.deduction_rules if r.severity == severity])
                for severity in Severity
            },
            "scoring_rules_by_type": {
                rule_type: len([r for r in self.scoring_rules if r.type == rule_type])
                for rule_type in RuleType
            },
            "load_errors": self._load_errors
        }