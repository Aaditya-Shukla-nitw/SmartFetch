"""Platform abstraction layer (Windows-first, cross-platform ready)."""

from sfs.platform.base import FileIdentity, PlatformAdapter
from sfs.platform.windows import get_platform_adapter

__all__ = ["FileIdentity", "PlatformAdapter", "get_platform_adapter"]
