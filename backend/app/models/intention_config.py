"""
意向配置模型
用于存储不同行业的意向关键词配置
"""
from sqlalchemy import Column, Integer, String, Boolean, Text, DateTime
from sqlalchemy.sql import func
from app.database import Base
import json


class IntentionConfig(Base):
    """意向配置模型"""
    __tablename__ = "intention_configs"

    id = Column(Integer, primary_key=True, index=True)
    industry = Column(String(100), unique=True, nullable=False, comment="行业名称")
    intention_keywords = Column(Text, nullable=False, comment="意向关键词JSON数组")
    is_active = Column(Boolean, default=True, comment="是否启用")
    description = Column(String(500), comment="配置描述")
    created_at = Column(DateTime(timezone=True), server_default=func.now(), comment="创建时间")
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), comment="更新时间")

    def get_keywords_list(self):
        """获取关键词列表"""
        try:
            return json.loads(self.intention_keywords)
        except:
            return []

    def set_keywords_list(self, keywords):
        """设置关键词列表"""
        self.intention_keywords = json.dumps(keywords, ensure_ascii=False)

    def __repr__(self):
        return f"<IntentionConfig(id={self.id}, industry='{self.industry}', is_active={self.is_active})>"
