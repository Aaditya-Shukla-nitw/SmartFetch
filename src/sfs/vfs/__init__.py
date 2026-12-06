"""Read-only virtual semantic drive powered by WinFsp (S:\\)."""

from sfs.vfs.drive import mount_semantic_drive
from sfs.vfs.resolver import SemanticTreeResolver, VirtualEntry

__all__ = ["SemanticTreeResolver", "VirtualEntry", "mount_semantic_drive"]
