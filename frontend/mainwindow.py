from PyQt5 import QtWidgets
from PyQt5.QtWidgets import QWidget, QHBoxLayout, QLabel, QMessageBox
from PyQt5.QtCore import Qt
from frontend.styles import style
from frontend.api.api_client import APIClient
from frontend.dialogs.auth_dialog import AuthDialog
from frontend.components.controlpanel import ControlPanel
from frontend.components.drawing_board import DrawingBoard
from frontend.components.title_bar import CustomTitleBar


class MainWindow(QtWidgets.QMainWindow):

    def __init__(self):
        super().__init__()
        self.api_client = APIClient(base_url="http://192.168.43.31:5000/api")  # 明确设置基础 URL
        self.setup_auth()
        self.setWindowFlags(Qt.FramelessWindowHint)
        self.drag_pos = None
        self.init_ui()

    def setup_auth(self):
        self.auth_dialog = AuthDialog(parent=self, api_client=self.api_client)  # 显式指定参数名，避免顺序错误
        self.auth_dialog.login_success.connect(self.handle_login_success)
        self.auth_dialog.register_success.connect(self.handle_register_success)

    def show_auth_dialog(self):
        self.auth_dialog.clear_form()
        self.auth_dialog.exec_()

    def handle_login_success(self, user_data):
        self.current_user = user_data  # user_data 包含 'username' 和 'user_id'
        self.control_panel.current_user = user_data['username']
        self.update_ui_for_login()

    def handle_register_success(self, user_data):
        self.current_user = user_data
        self.update_ui_for_login()
        QMessageBox.information(self, "成功", "注册成功，已自动登录")

    def update_ui_for_login(self):
        username = self.control_panel.current_user  # 从控制面板获取同步后的用户名
        self.control_panel.user_btn.setText(f"👤 {username}")  # 更新按钮显示用户名
    def init_ui(self):
        """
        初始化主窗口界面
        """
        main_widget = QWidget()
        main_layout = QHBoxLayout(main_widget)
        main_layout.setSpacing(40)

        # 结果显示标签
        self.result_label = QLabel("预测结果")
        self.result_label.setAlignment(Qt.AlignCenter)
        self.result_label.setMinimumSize(300, 200)
        self.result_label.setObjectName("result_label")

        # 绘图板和控制面板
        self.drawing_board = DrawingBoard()
        self.control_panel = ControlPanel(self.drawing_board, self.result_label, self.api_client)

        main_layout.addWidget(self.drawing_board, 3)
        main_layout.addWidget(self.control_panel, 1)

        self.setStyleSheet(style.MAIN_STYLE)
        self.setCentralWidget(main_widget)
        self.setMinimumSize(1200, 1000)

        # 自定义标题栏
        self.title_bar = CustomTitleBar(self)
        self.setMenuWidget(self.title_bar)

        title_bar_height = self.title_bar.sizeHint().height()
        margin_compensation = title_bar_height // 2
        main_layout.setContentsMargins(60, 40 - margin_compensation, 60, 40 + margin_compensation)
    def mousePressEvent(self, event):
        """
        鼠标按下事件处理
        :param event: 鼠标事件
        """
        title_bar_height = self.title_bar.height()
        if event.button() == Qt.LeftButton and event.y() < title_bar_height:
            self.drag_pos = event.globalPos()

    def mouseMoveEvent(self, event):
        """
        鼠标移动事件处理
        :param event: 鼠标事件
        """
        if self.drag_pos and event.buttons() == Qt.LeftButton:
            delta = event.globalPos() - self.drag_pos
            self.move(self.pos() + delta)
            self.drag_pos = event.globalPos()

    def mouseReleaseEvent(self, event):
        """
        鼠标释放事件处理
        :param event: 鼠标事件
        """
        self.drag_pos = None
