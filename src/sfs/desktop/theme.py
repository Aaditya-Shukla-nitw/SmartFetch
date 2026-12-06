"""Windows File Explorer light color palette, QSS stylesheet, and crisp vector icons."""

from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPen, QPixmap

# Windows File Explorer Light Palette
COLOR_BG = "#FFFFFF"
COLOR_SIDEBAR = "#F3F5F8"
COLOR_SURFACE = "#F8FAFC"
COLOR_HOVER = "#EEF2F7"
COLOR_BORDER = "#E5E7EB"
COLOR_BORDER_STRONG = "#D1D5DB"
COLOR_TEXT = "#111827"
COLOR_TEXT_SECONDARY = "#4B5563"
COLOR_TEXT_MUTED = "#6B7280"
COLOR_ACCENT = "#1A73E8"
COLOR_ACCENT_HOVER = "#1557B0"
COLOR_ACCENT_SOFT = "#E8F0FE"
COLOR_ACCENT_BORDER = "#BFDBFE"

MAIN_WINDOW_QSS = f"""
QMainWindow, QWidget#MainCentral {{
    background-color: {COLOR_BG};
    color: {COLOR_TEXT};
    font-family: "Segoe UI", sans-serif;
    font-size: 13px;
}}

/* --- Left Sidebar --- */
QFrame#Sidebar {{
    background-color: {COLOR_SIDEBAR};
    border-right: 1px solid {COLOR_BORDER};
}}
QLabel#BrandTitle {{
    color: {COLOR_TEXT};
    font-size: 15px;
    font-weight: 700;
}}
QPushButton.navBtn {{
    background-color: transparent;
    border: none;
    border-radius: 8px;
    color: {COLOR_TEXT_SECONDARY};
    font-size: 13px;
    font-weight: 500;
    padding: 8px 12px;
    text-align: left;
}}
QPushButton.navBtn:hover {{
    background-color: {COLOR_HOVER};
    color: {COLOR_TEXT};
}}
QPushButton.navBtn[active="true"] {{
    background-color: {COLOR_ACCENT_SOFT};
    color: {COLOR_ACCENT};
    font-weight: 600;
}}
QFrame#SidebarDivider {{
    background-color: {COLOR_BORDER};
    max-height: 1px;
    min-height: 1px;
}}
QFrame#SidebarMeter {{
    background-color: {COLOR_BG};
    border: 1px solid {COLOR_BORDER};
    border-radius: 10px;
}}
QLabel#MeterTitle {{
    color: {COLOR_TEXT_MUTED};
    font-size: 11px;
    font-weight: 600;
}}
QLabel#MeterCounts {{
    color: {COLOR_TEXT};
    font-size: 12.5px;
    font-weight: 600;
}}

/* --- Top Bar --- */
QFrame#TopBar {{
    background-color: {COLOR_BG};
    border-bottom: 1px solid {COLOR_BORDER};
}}
QPushButton.topIconBtn {{
    background-color: transparent;
    border: 1px solid transparent;
    border-radius: 6px;
    color: {COLOR_TEXT_SECONDARY};
    font-size: 14px;
    font-weight: 600;
    min-width: 28px;
    min-height: 28px;
    max-width: 28px;
    max-height: 28px;
}}
QPushButton.topIconBtn:hover:enabled {{
    background-color: {COLOR_HOVER};
    color: {COLOR_TEXT};
}}
QPushButton.topIconBtn:disabled {{
    color: #CBD5E1;
}}
QFrame#BreadcrumbBox {{
    background-color: {COLOR_SURFACE};
    border: 1px solid {COLOR_BORDER};
    border-radius: 7px;
}}
QLabel#BreadcrumbText {{
    color: {COLOR_TEXT};
    font-size: 12.5px;
    font-weight: 500;
}}
QLineEdit#TopSearchInput {{
    background-color: {COLOR_SURFACE};
    border: 1px solid {COLOR_BORDER};
    border-radius: 7px;
    color: {COLOR_TEXT};
    font-size: 12.5px;
    padding: 5px 10px;
}}
QLineEdit#TopSearchInput:focus {{
    background-color: {COLOR_BG};
    border-color: {COLOR_ACCENT};
}}
QLabel#StatusPill {{
    border-radius: 10px;
    font-size: 11.5px;
    font-weight: 600;
    padding: 4px 10px;
}}
QLabel#StatusPill[state="loading"] {{
    background-color: #FEF3C7;
    border: 1px solid #FDE68A;
    color: #92400E;
}}
QLabel#StatusPill[state="ready"] {{
    background-color: #DCFCE7;
    border: 1px solid #BBF7D0;
    color: #166534;
}}
QLabel#StatusPill[state="busy"] {{
    background-color: {COLOR_ACCENT_SOFT};
    border: 1px solid {COLOR_ACCENT_BORDER};
    color: {COLOR_ACCENT};
}}
QLabel#StatusPill[state="error"] {{
    background-color: #FEE2E2;
    border: 1px solid #FCA5A5;
    color: #991B1B;
}}

/* --- Page Headings & Cards --- */
QLabel#PageTitle {{
    color: {COLOR_TEXT};
    font-size: 24px;
    font-weight: 700;
}}
QLabel#PageSubtitle {{
    color: {COLOR_TEXT_MUTED};
    font-size: 13.5px;
}}
QLabel#SectionHeading {{
    color: {COLOR_TEXT};
    font-size: 14.5px;
    font-weight: 700;
}}
QLabel#MutedNote {{
    color: {COLOR_TEXT_MUTED};
    font-size: 12px;
}}
QFrame.actionCard {{
    background-color: {COLOR_BG};
    border: 1px solid {COLOR_BORDER};
    border-radius: 12px;
}}
QFrame.actionCard:hover {{
    background-color: {COLOR_SURFACE};
    border-color: {COLOR_ACCENT_BORDER};
}}
QLabel.cardTitle {{
    color: {COLOR_TEXT};
    font-size: 14px;
    font-weight: 700;
}}
QLabel.cardDesc {{
    color: {COLOR_TEXT_MUTED};
    font-size: 12px;
}}
QPushButton.chipBtn {{
    background-color: {COLOR_SURFACE};
    border: 1px solid {COLOR_BORDER};
    border-radius: 14px;
    color: {COLOR_TEXT_SECONDARY};
    font-size: 12px;
    font-weight: 500;
    padding: 5px 12px;
}}
QPushButton.chipBtn:hover {{
    background-color: {COLOR_ACCENT_SOFT};
    border-color: {COLOR_ACCENT_BORDER};
    color: {COLOR_ACCENT};
}}

/* --- Standard Buttons --- */
QPushButton.primaryBtn {{
    background-color: {COLOR_ACCENT};
    border: 1px solid {COLOR_ACCENT};
    border-radius: 7px;
    color: #FFFFFF;
    font-size: 12.5px;
    font-weight: 600;
    padding: 6px 14px;
}}
QPushButton.primaryBtn:hover {{
    background-color: {COLOR_ACCENT_HOVER};
    border-color: {COLOR_ACCENT_HOVER};
}}
QPushButton.primaryBtn:disabled {{
    background-color: #93C5FD;
    border-color: #93C5FD;
}}
QPushButton.secondaryBtn {{
    background-color: {COLOR_BG};
    border: 1px solid {COLOR_BORDER_STRONG};
    border-radius: 7px;
    color: {COLOR_TEXT};
    font-size: 12.5px;
    font-weight: 500;
    padding: 6px 12px;
}}
QPushButton.secondaryBtn:hover {{
    background-color: {COLOR_HOVER};
}}
QPushButton.dangerBtn {{
    background-color: {COLOR_BG};
    border: 1px solid #FECACA;
    border-radius: 7px;
    color: #B91C1C;
    font-size: 12.5px;
    font-weight: 500;
    padding: 6px 12px;
}}
QPushButton.dangerBtn:hover {{
    background-color: #FEF2F2;
    border-color: #FCA5A5;
}}

/* --- Folders Panels & Lists --- */
QFrame.panelCard {{
    background-color: {COLOR_BG};
    border: 1px solid {COLOR_BORDER};
    border-radius: 12px;
}}
QListWidget.folderList {{
    background-color: {COLOR_SURFACE};
    border: 1px solid {COLOR_BORDER};
    border-radius: 8px;
    color: {COLOR_TEXT};
    font-size: 12.5px;
    outline: none;
    padding: 4px;
}}
QListWidget.folderList::item {{
    border-radius: 6px;
    padding: 7px 10px;
}}
QListWidget.folderList::item:selected {{
    background-color: {COLOR_ACCENT_SOFT};
    color: {COLOR_ACCENT};
}}
QListWidget.folderList::item:hover:!selected {{
    background-color: {COLOR_HOVER};
}}

/* --- Drag & Drop Zones --- */
QFrame#FolderDropZone {{
    background-color: {COLOR_SURFACE};
    border: 1.5px dashed {COLOR_BORDER_STRONG};
    border-radius: 10px;
}}
QFrame#FolderDropZone[dragActive="true"] {{
    background-color: #EFF6FF;
    border: 2px dashed {COLOR_ACCENT};
}}
QLabel#DropTitle {{
    color: {COLOR_TEXT};
    font-size: 13px;
    font-weight: 600;
}}
QLabel#DropHint {{
    color: {COLOR_TEXT_MUTED};
    font-size: 11.5px;
}}

/* --- Status Banner --- */
QFrame#InfoBanner {{
    background-color: {COLOR_ACCENT_SOFT};
    border: 1px solid {COLOR_ACCENT_BORDER};
    border-radius: 9px;
}}
QFrame#InfoBanner[error="true"] {{
    background-color: #FEF2F2;
    border: 1px solid #FCA5A5;
}}
QLabel#InfoBannerText {{
    color: {COLOR_ACCENT};
    font-size: 12.5px;
    font-weight: 600;
}}
QLabel#InfoBannerText[error="true"] {{
    color: #B91C1C;
}}
QLabel.panelProgressText {{
    color: {COLOR_ACCENT};
    font-size: 11.5px;
    font-weight: 600;
}}
QProgressBar.panelProgressBar {{
    background-color: {COLOR_ACCENT_SOFT};
    border: none;
    border-radius: 3px;
    max-height: 6px;
    min-height: 6px;
}}
QProgressBar.panelProgressBar::chunk {{
    background-color: {COLOR_ACCENT};
    border-radius: 3px;
}}

/* --- Phase 2: Find / Search Results, Filter Pills, List Rows & Image Cards --- */
QLineEdit#FindSearchInput {{
    background-color: {COLOR_BG};
    border: 1px solid {COLOR_BORDER_STRONG};
    border-radius: 9px;
    color: {COLOR_TEXT};
    font-size: 14px;
    padding: 8px 14px;
}}
QLineEdit#FindSearchInput:focus {{
    border: 1.5px solid {COLOR_ACCENT};
}}
QPushButton.filterPill {{
    background-color: {COLOR_SURFACE};
    border: 1px solid {COLOR_BORDER};
    border-radius: 15px;
    color: {COLOR_TEXT_SECONDARY};
    font-size: 12.5px;
    font-weight: 500;
    padding: 5px 13px;
}}
QPushButton.filterPill:hover {{
    background-color: {COLOR_HOVER};
    color: {COLOR_TEXT};
}}
QPushButton.filterPill[active="true"] {{
    background-color: {COLOR_ACCENT_SOFT};
    border-color: {COLOR_ACCENT_BORDER};
    color: {COLOR_ACCENT};
    font-weight: 600;
}}
QPushButton.viewToggleBtn {{
    background-color: {COLOR_BG};
    border: 1px solid {COLOR_BORDER};
    border-radius: 6px;
    color: {COLOR_TEXT_SECONDARY};
    font-size: 12px;
    font-weight: 600;
    padding: 4px 10px;
}}
QPushButton.viewToggleBtn[active="true"] {{
    background-color: {COLOR_ACCENT_SOFT};
    border-color: {COLOR_ACCENT_BORDER};
    color: {COLOR_ACCENT};
}}
QFrame.resultRow {{
    background-color: {COLOR_BG};
    border: 1px solid {COLOR_BORDER};
    border-radius: 9px;
}}
QFrame.resultRow:hover {{
    background-color: #F8FAFF;
    border-color: {COLOR_ACCENT_BORDER};
}}
QFrame.resultRow[selected="true"] {{
    background-color: {COLOR_ACCENT_SOFT};
    border-color: {COLOR_ACCENT};
}}
QFrame.imageCard {{
    background-color: {COLOR_BG};
    border: 1px solid {COLOR_BORDER};
    border-radius: 10px;
}}
QFrame.imageCard:hover {{
    background-color: #F8FAFF;
    border-color: {COLOR_ACCENT_BORDER};
}}
QFrame.imageCard[selected="true"] {{
    background-color: {COLOR_ACCENT_SOFT};
    border-color: {COLOR_ACCENT};
}}
QLabel.resultTitle {{
    color: {COLOR_TEXT};
    font-size: 13px;
    font-weight: 600;
}}
QLabel.resultMeta {{
    color: {COLOR_TEXT_MUTED};
    font-size: 11.5px;
}}
QLabel.resultSnippet {{
    color: {COLOR_TEXT_SECONDARY};
    font-size: 12px;
}}
QLabel.typeBadge {{
    background-color: {COLOR_SURFACE};
    border: 1px solid {COLOR_BORDER};
    border-radius: 5px;
    color: {COLOR_TEXT_SECONDARY};
    font-size: 10.5px;
    font-weight: 700;
    padding: 2px 6px;
}}
QLabel.typeBadge[kind="pdf"] {{
    background-color: #FEF2F2;
    border-color: #FECACA;
    color: #DC2626;
}}
QLabel.typeBadge[kind="docx"] {{
    background-color: #EFF6FF;
    border-color: #BFDBFE;
    color: #1D4ED8;
}}
QLabel.typeBadge[kind="ocr"] {{
    background-color: #F0FDF4;
    border-color: #BBF7D0;
    color: #15803D;
}}
QLabel.typeBadge[kind="image"] {{
    background-color: #FFFBEB;
    border-color: #FDE68A;
    color: #B45309;
}}
QPushButton.rowActionBtn {{
    background-color: {COLOR_BG};
    border: 1px solid {COLOR_BORDER};
    border-radius: 6px;
    color: {COLOR_TEXT_SECONDARY};
    font-size: 11.5px;
    font-weight: 500;
    padding: 4px 9px;
}}
QPushButton.rowActionBtn:hover {{
    background-color: {COLOR_ACCENT_SOFT};
    border-color: {COLOR_ACCENT_BORDER};
    color: {COLOR_ACCENT};
}}

/* --- Phase 3: Embedded Visual Preview Pane --- */
QFrame#PreviewPane {{
    background-color: {COLOR_BG};
    border: 1px solid {COLOR_BORDER};
    border-radius: 12px;
}}
QFrame#PreviewHeader {{
    background-color: {COLOR_SURFACE};
    border-bottom: 1px solid {COLOR_BORDER};
    border-top-left-radius: 12px;
    border-top-right-radius: 12px;
}}
QFrame#PreviewToolbar {{
    background-color: {COLOR_BG};
    border-bottom: 1px solid {COLOR_BORDER};
}}
QScrollArea#PreviewCanvasScroll {{
    background-color: #F3F5F8;
    border: 1px solid {COLOR_BORDER};
    border-radius: 8px;
}}
QPlainTextEdit#PreviewTextView {{
    background-color: {COLOR_BG};
    border: 1px solid {COLOR_BORDER};
    border-radius: 8px;
    color: {COLOR_TEXT};
    font-family: "Segoe UI", Consolas, sans-serif;
    font-size: 12.5px;
    padding: 10px;
}}
QLabel#PreviewErrorBox {{
    background-color: #FEF2F2;
    border: 1px solid #FECACA;
    border-radius: 8px;
    color: #B91C1C;
    font-size: 12.5px;
    font-weight: 600;
    padding: 12px;
}}
QPushButton.previewTabBtn {{
    background-color: transparent;
    border: none;
    border-bottom: 2px solid transparent;
    color: {COLOR_TEXT_SECONDARY};
    font-size: 12.5px;
    font-weight: 600;
    padding: 6px 12px;
}}
QPushButton.previewTabBtn:hover {{
    color: {COLOR_TEXT};
}}
QPushButton.previewTabBtn[active="true"] {{
    border-bottom: 2px solid {COLOR_ACCENT};
    color: {COLOR_ACCENT};
}}
QLabel.detailKey {{
    color: {COLOR_TEXT_MUTED};
    font-size: 12px;
    font-weight: 500;
}}
QLabel.detailVal {{
    color: {COLOR_TEXT};
    font-size: 12.5px;
    font-weight: 600;
}}
QSpinBox#PageSpinBox {{
    background-color: {COLOR_BG};
    border: 1px solid {COLOR_BORDER_STRONG};
    border-radius: 6px;
    color: {COLOR_TEXT};
    font-size: 12px;
    font-weight: 600;
    padding: 2px 4px;
}}
QSpinBox#PageSpinBox:focus {{
    border-color: {COLOR_ACCENT};
}}
QSplitter::handle {{
    background-color: transparent;
    width: 14px;
}}
QSplitter::handle:hover {{
    background-color: {COLOR_ACCENT_SOFT};
    border-radius: 5px;
}}
QScrollArea {{
    background: transparent;
    border: none;
}}
"""


def make_app_icon() -> QIcon:
    """Crisp Windows-blue rounded folder app icon."""
    pix = QPixmap(64, 64)
    pix.fill(Qt.GlobalColor.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    p.setBrush(QColor(COLOR_ACCENT))
    p.setPen(Qt.PenStyle.NoPen)
    p.drawRoundedRect(4, 4, 56, 56, 14, 14)
    p.setBrush(QColor("#FFFFFF"))
    p.drawRoundedRect(14, 24, 36, 24, 5, 5)
    p.drawRoundedRect(14, 18, 16, 9, 4, 4)
    p.end()
    return QIcon(pix)


def make_folder_icon(size: int = 36) -> QIcon:
    """Crisp Windows 11-style golden folder icon for graphical indexed folder lists."""
    pix = QPixmap(size, size)
    pix.fill(Qt.GlobalColor.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    p.setPen(Qt.PenStyle.NoPen)

    s = float(size)
    # Back tab (darker amber)
    p.setBrush(QColor("#EAB308"))
    p.drawRoundedRect(QRectF(s * 0.08, s * 0.18, s * 0.40, s * 0.20), 3.0, 3.0)
    p.drawRoundedRect(QRectF(s * 0.08, s * 0.26, s * 0.84, s * 0.56), 4.0, 4.0)
    # Front flap (warm golden yellow)
    p.setBrush(QColor("#FACC15"))
    p.drawRoundedRect(QRectF(s * 0.08, s * 0.34, s * 0.84, s * 0.48), 4.0, 4.0)
    # Subtle top highlight on front flap
    p.setBrush(QColor("#FEF08A"))
    p.drawRoundedRect(QRectF(s * 0.12, s * 0.36, s * 0.76, s * 0.06), 2.0, 2.0)
    p.end()
    return QIcon(pix)


def make_glyph_icon(kind: str, color: str = COLOR_TEXT_SECONDARY, size: int = 18) -> QIcon:
    """Draw simple, sharp vector icons for sidebar navigation and Home action cards."""
    pix = QPixmap(size, size)
    pix.fill(Qt.GlobalColor.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    pen = QPen(QColor(color), 1.7)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    p.setPen(pen)
    p.setBrush(Qt.BrushStyle.NoBrush)

    s = float(size)
    if kind == "home":
        p.drawLine(QPointF(s * 0.16, s * 0.48), QPointF(s * 0.50, s * 0.18))
        p.drawLine(QPointF(s * 0.50, s * 0.18), QPointF(s * 0.84, s * 0.48))
        p.drawRect(QRectF(s * 0.25, s * 0.48, s * 0.50, s * 0.36))
    elif kind == "find":
        p.drawEllipse(QRectF(s * 0.17, s * 0.17, s * 0.46, s * 0.46))
        p.drawLine(QPointF(s * 0.57, s * 0.57), QPointF(s * 0.84, s * 0.84))
    elif kind == "docs":
        p.drawRoundedRect(QRectF(s * 0.22, s * 0.14, s * 0.56, s * 0.72), 2.5, 2.5)
        p.drawLine(QPointF(s * 0.34, s * 0.36), QPointF(s * 0.66, s * 0.36))
        p.drawLine(QPointF(s * 0.34, s * 0.52), QPointF(s * 0.66, s * 0.52))
        p.drawLine(QPointF(s * 0.34, s * 0.68), QPointF(s * 0.54, s * 0.68))
    elif kind == "images":
        p.drawRoundedRect(QRectF(s * 0.16, s * 0.20, s * 0.68, s * 0.60), 2.5, 2.5)
        p.drawEllipse(QRectF(s * 0.28, s * 0.32, s * 0.12, s * 0.12))
        p.drawLine(QPointF(s * 0.22, s * 0.72), QPointF(s * 0.46, s * 0.48))
        p.drawLine(QPointF(s * 0.46, s * 0.48), QPointF(s * 0.62, s * 0.64))
        p.drawLine(QPointF(s * 0.56, s * 0.58), QPointF(s * 0.70, s * 0.46))
        p.drawLine(QPointF(s * 0.70, s * 0.46), QPointF(s * 0.80, s * 0.64))
    elif kind == "ocr":
        # Four scan corners + center text lines
        p.drawLine(QPointF(s * 0.18, s * 0.34), QPointF(s * 0.18, s * 0.18))
        p.drawLine(QPointF(s * 0.18, s * 0.18), QPointF(s * 0.34, s * 0.18))
        p.drawLine(QPointF(s * 0.66, s * 0.18), QPointF(s * 0.82, s * 0.18))
        p.drawLine(QPointF(s * 0.82, s * 0.18), QPointF(s * 0.82, s * 0.34))
        p.drawLine(QPointF(s * 0.18, s * 0.66), QPointF(s * 0.18, s * 0.82))
        p.drawLine(QPointF(s * 0.18, s * 0.82), QPointF(s * 0.34, s * 0.82))
        p.drawLine(QPointF(s * 0.66, s * 0.82), QPointF(s * 0.82, s * 0.82))
        p.drawLine(QPointF(s * 0.82, s * 0.82), QPointF(s * 0.82, s * 0.66))
        p.drawLine(QPointF(s * 0.32, s * 0.44), QPointF(s * 0.68, s * 0.44))
        p.drawLine(QPointF(s * 0.32, s * 0.58), QPointF(s * 0.58, s * 0.58))
    elif kind == "collections":
        p.drawRoundedRect(QRectF(s * 0.16, s * 0.30, s * 0.68, s * 0.50), 2.5, 2.5)
        p.drawLine(QPointF(s * 0.16, s * 0.30), QPointF(s * 0.24, s * 0.20))
        p.drawLine(QPointF(s * 0.24, s * 0.20), QPointF(s * 0.46, s * 0.20))
        p.drawLine(QPointF(s * 0.46, s * 0.20), QPointF(s * 0.52, s * 0.30))
    elif kind == "folders":
        p.drawRoundedRect(QRectF(s * 0.14, s * 0.28, s * 0.72, s * 0.54), 2.5, 2.5)
        p.drawLine(QPointF(s * 0.14, s * 0.38), QPointF(s * 0.86, s * 0.38))
    elif kind == "organize":
        p.drawLine(QPointF(s * 0.22, s * 0.28), QPointF(s * 0.78, s * 0.28))
        p.drawLine(QPointF(s * 0.22, s * 0.50), QPointF(s * 0.78, s * 0.50))
        p.drawLine(QPointF(s * 0.22, s * 0.72), QPointF(s * 0.78, s * 0.72))
        p.drawEllipse(QRectF(s * 0.30, s * 0.22, s * 0.12, s * 0.12))
        p.drawEllipse(QRectF(s * 0.56, s * 0.44, s * 0.12, s * 0.12))
        p.drawEllipse(QRectF(s * 0.38, s * 0.66, s * 0.12, s * 0.12))
    else:
        p.drawRoundedRect(QRectF(s * 0.20, s * 0.20, s * 0.60, s * 0.60), 3, 3)

    p.end()
    return QIcon(pix)
