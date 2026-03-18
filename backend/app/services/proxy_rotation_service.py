"""代理轮换服务 — 支持多代理随机轮换，最大化避免IP封禁。

配置方式：
    settings.json 中配置 proxy_list 数组：
    {
        "proxy_list": [
            "http://proxy1.example.com:8080",
            "socks5://127.0.0.1:1080",
            "http://user:pass@proxy2.example.com:8080"
        ],
        "proxy_enabled": true
    }

使用方式：
    from app.services.proxy_rotation_service import proxy_manager
    proxy = proxy_manager.get_proxy()
"""

import logging
import random
from typing import Optional, List

logger = logging.getLogger(__name__)


class ProxyRotationManager:
    """代理轮换管理器（单例）。"""

    def __init__(self):
        self._proxy_list: List[str] = []
        self._enabled: bool = False
        self._current_index: int = 0

    def load_config(self, proxy_list: List[str], enabled: bool = True) -> None:
        """加载代理配置。

        Args:
            proxy_list: 代理地址列表
            enabled: 是否启用代理
        """
        self._proxy_list = [p for p in proxy_list if p and p.strip()]
        self._enabled = enabled and len(self._proxy_list) > 0

        if self._enabled:
            logger.info(f"[ProxyRotation] 已加载 {len(self._proxy_list)} 个代理")
        else:
            logger.info("[ProxyRotation] 代理未启用或列表为空")

    def get_proxy(self, strategy: str = "random") -> Optional[str]:
        """获取一个代理地址。

        Args:
            strategy: 轮换策略
                - "random": 随机选择（默认，最大化分散请求）
                - "round_robin": 轮询选择
                - "first": 总是用第一个

        Returns:
            代理地址，如果未启用或无可用代理返回None
        """
        if not self._enabled or not self._proxy_list:
            return None

        if strategy == "random":
            return random.choice(self._proxy_list)
        elif strategy == "round_robin":
            proxy = self._proxy_list[self._current_index]
            self._current_index = (self._current_index + 1) % len(self._proxy_list)
            return proxy
        elif strategy == "first":
            return self._proxy_list[0]
        else:
            return random.choice(self._proxy_list)

    def is_enabled(self) -> bool:
        """检查代理是否启用。"""
        return self._enabled

    def get_proxy_count(self) -> int:
        """获取代理数量。"""
        return len(self._proxy_list)


# 全局单例
proxy_manager = ProxyRotationManager()


def init_proxy_from_settings() -> None:
    """从settings加载代理配置（启动时调用）。"""
    try:
        from app.config import settings

        # 兼容旧配置：如果有proxy_url，转换为proxy_list
        proxy_list = []
        if hasattr(settings, "proxy_list") and settings.proxy_list:
            proxy_list = settings.proxy_list
        elif hasattr(settings, "proxy_url") and settings.proxy_url:
            proxy_list = [settings.proxy_url]

        enabled = getattr(settings, "proxy_enabled", False)
        proxy_manager.load_config(proxy_list, enabled)

    except Exception as e:
        logger.error(f"[ProxyRotation] 加载配置失败: {e}")
