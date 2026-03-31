# 全量样式定义
STYLE_SCHEME = {
    # 颜色定义保持不变
    "bg_primary": "white",
    "bg_secondary": "#E0E0E0",
    "bg_tertiary": "#FFFFFF",
    "text_primary": "#333333",
    "text_secondary": "#666666",
    "accent_blue": "#1565C0",
    "accent_green": "#2E7D32",
    "danger": "#C62828",
    "border": "#BDBDBD",
    "hover": "#EEEEEE"
}

# 用户状态样式
USER_STATUS_STYLE = """
#user_status {
    font-size: 16px;
    color: {STYLE_SCHEME['accent_blue']};
    padding: 8px;
    border-bottom: 1px solid %(border)s;
}
"""

# 通用组件样式
BUTTON_BASE = f"""
    QPushButton {{
        background: {STYLE_SCHEME['bg_tertiary']} !important;
        color: {STYLE_SCHEME['text_primary']};
        border: 2px solid {STYLE_SCHEME['border']};
        font-size: 18px; /* 增大按钮字体大小 */
        padding: 12px 20px; /* 增大按钮内边距 */
        border-radius: 10px; /* 增大按钮圆角 */
    }}
    QPushButton:hover {{
        background: {STYLE_SCHEME['hover']} !important;
    }}
"""

# 标题栏专属样式
TITLEBAR_BUTTON = f"""
    QPushButton {{
        width: 40px;
        height: 40px;
        border-radius: 20px;
        background: {STYLE_SCHEME['bg_secondary']};
        color: {STYLE_SCHEME['text_primary']};
        font: bold 20px 'Arial';
         margin: 0 2px;
    }}
"""

CLOSE_BUTTON_HOVER = """
    QPushButton:hover {
        background: #C62828 !important;
        color: white !important;
    }
"""

OTHER_BUTTON_HOVER = """
    QPushButton:hover {
        background: {STYLE_SCHEME['hover']} !important;
        color: white !important;
    }
"""

# 主窗口样式
MAIN_STYLE = f'''
    /* 主窗口样式 */
    QWidget#mainwindow {{
        color: {STYLE_SCHEME['text_primary']};
        font-family: 'Segoe UI';
        font-size: 16px;
        background: {STYLE_SCHEME['bg_primary']};
    }}

    /* 结果标签样式 */
    QLabel#result_label {{
        font: bold 42px 'Microsoft YaHei';
        color: {STYLE_SCHEME['accent_blue']};
        background: {STYLE_SCHEME['bg_tertiary']};
        border: 2px solid {STYLE_SCHEME['border']};
        border-radius: 15px;
        padding: 20px;
        min-width: 300px;
        min-height: 200px;
        qproperty-alignment: AlignCenter;
    }}

    /* 绘图板 */
    QWidget#drawingboard {{
        background: {STYLE_SCHEME['bg_secondary']} !important;
        border: 3px solid {STYLE_SCHEME['border']} !important;
        border-radius: 15px;
        margin: 25px;
        min-width: 550px;
        min-height: 450px;
        box-shadow: 0 4px 8px rgba(0,0,0,0.1);
    }}

    /* 操作面板 */
    QGroupBox.ControlPanel {{
        font-size: 18px;
        background: {STYLE_SCHEME['bg_tertiary']} !important;
        border: 2px solid {STYLE_SCHEME['border']};
        border-radius: 10px;
        padding-top: 30px;
    }}

    /* 历史记录项样式 */
    QLabel.history-item {{
        font-size: 14px;
        color: {STYLE_SCHEME['text_secondary']};
        padding: 4px 0;
        border-bottom: 1px solid {STYLE_SCHEME['hover']};
    }}

    /* 历史记录滚动区域 */
    QScrollArea > QWidget > QWidget {{
        background: #FFFFFF !important; 
        border-radius: 8px;
    }}
'''
COMBOBOX_STYLE = f"""
    /* 主下拉框样式 */
    QComboBox {{
        font-size: 16px;
        background: {STYLE_SCHEME['bg_tertiary']};
        color: {STYLE_SCHEME['text_primary']};
        border: 2px solid {STYLE_SCHEME['border']};
        border-radius: 8px;
        padding: 8px 16px;
        min-height: 36px;
        min-width: 200px;
    }}

    QComboBox:hover {{
        background: {STYLE_SCHEME['hover']};
    }}

    /* 下拉列表样式 */
    QComboBox QListView {{
        font-size: 15px;
        background: {STYLE_SCHEME['bg_tertiary']};
        border: 2px solid {STYLE_SCHEME['border']};
        border-radius: 8px;
        outline: none;
        min-width: 220px;
    }}

    /* 普通项样式 */
    QComboBox QListView::item {{
        height: 32px;
        padding: 4px 16px;
        border-bottom: 1px solid {STYLE_SCHEME['border']};
    }}

    /* 分类标题样式 */
    QComboBox QListView::item:first-child {{
        font-weight: bold;
        background: {STYLE_SCHEME['bg_secondary']};
    }}

    /* 子项缩进样式 */
    QComboBox QListView::item[text^="    "] {{
        padding-left: 28px;
        color: {STYLE_SCHEME['text_secondary']};
    }}

    /* 选中项样式 */
    QComboBox QListView::item:selected {{
        background: {STYLE_SCHEME['accent_blue']};
        color: white;
    }}

    /* 禁用状态样式 */
    QComboBox:disabled {{
        background: {STYLE_SCHEME['bg_secondary']};
        color: {STYLE_SCHEME['text_secondary']};
    }}
        /* 统一字体设置 */
    * {{
        font-family: 'Microsoft YaHei';
        font-size: 14px;
    }}
"""
# 在文档15的STYLE_SCHEME后添加
SETTINGS_BUTTON_STYLE = f"""
/* 设置按钮 */
QPushButton#settings_btn {{
    background: {STYLE_SCHEME['bg_secondary']};
    border-radius: 20px;
    min-width: 40px;
    max-width: 40px;
    min-height: 40px;
    max-height: 40px;
    icon-size: 24px;
    qproperty-icon: url(icons/settings.svg);
}}

QPushButton#settings_btn:hover {{
    background: {STYLE_SCHEME['hover']};
}}
"""
IMPORT_BUTTON_STYLE = f"""
/* 导入按钮 */
QPushButton#import_btn {{
    background: {STYLE_SCHEME['accent_green']};
    color: white;
    border: 2px solid {STYLE_SCHEME['accent_green']};
    padding: 12px 24px;
}}

QPushButton#import_btn:hover {{
    background: {STYLE_SCHEME['accent_green']}90;
}}
"""
HISTORY_DIALOG_STYLE = f"""
/* 历史项容器 */
QFrame {{
    background: {STYLE_SCHEME['bg_tertiary']};
    border-radius: 10px;
    padding: 12px;
    margin: 8px;
}}

/* 图片缩略图 */
QLabel {{
    border: 2px solid {STYLE_SCHEME['border']};
    border-radius: 8px;
    padding: 4px;
}}

/* 文字信息 */
QLabel[accessibleName="history_text"] {{
    font-size: 14px;
    color: {STYLE_SCHEME['text_primary']};
    line-height: 1.6;
}}

/* 分隔线 */
QFrame[frameShape="4"] {{
    color: {STYLE_SCHEME['border']};
    margin: 8px 0;
}}
"""
# 动态组合样式
def get_titlebar_style(button_type="default"):
    """获取标题栏按钮样式"""
    base_style = TITLEBAR_BUTTON
    if button_type == "close":
        return base_style + CLOSE_BUTTON_HOVER
    return base_style + OTHER_BUTTON_HOVER