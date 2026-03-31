from PyQt5.QtWidgets import QWidget, QHBoxLayout, QPushButton
from frontend.styles import style


class CustomTitleBar(QWidget):
    def __init__(self, parent):
        super().__init__(parent)
        self.parent = parent  # 主窗口引用
        self.initUI()

    def initUI(self):
        # 创建水平布局
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)

        # 最小化按钮
        self.min_btn = QPushButton("—")
        self.min_btn.clicked.connect(self.parent.showMinimized)

        # 全屏/还原按钮
        self.max_btn = QPushButton("□")
        self.max_btn.clicked.connect(self.toggle_maximize)

        # 关闭按钮
        self.close_btn = QPushButton("×")
        self.close_btn.clicked.connect(self.parent.close)

        self.min_btn.setStyleSheet(style.get_titlebar_style())
        self.max_btn.setStyleSheet(style.get_titlebar_style())
        self.close_btn.setStyleSheet(style.get_titlebar_style("close"))  # 单独应用关闭样式

        # 将按钮添加到布局（右对齐）
        layout.addStretch()
        layout.addWidget(self.min_btn)
        layout.addWidget(self.max_btn)
        layout.addWidget(self.close_btn)

    def toggle_maximize(self):
        if self.parent.isMaximized():
            self.parent.showNormal()
        else:
            self.parent.showMaximized()