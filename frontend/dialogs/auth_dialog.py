from datetime import datetime, timezone

from PyQt5.QtCore import pyqtSignal
from PyQt5 import QtWidgets
import requests
import re
from frontend.api.api_client import APIClient, APIError
import logging

logger = logging.getLogger(__name__)

class AuthDialog(QtWidgets.QDialog):
    login_success = pyqtSignal(dict)
    register_success = pyqtSignal(dict)
    Accepted = QtWidgets.QDialog.Accepted

    def __init__(self, parent: QtWidgets.QWidget = None, api_client: APIClient = None):
        super().__init__(parent)
        self.api_client = api_client
        self.is_register_mode = False
        self.login_user_data = None       # 新增：保存登录成功数据
        self.register_user_data = None    # 新增：保存注册成功数据
        self.init_ui()
        self.setWindowTitle("用户登录")
        self.setFixedSize(400, 350)

    def init_ui(self):
        self.main_layout = QtWidgets.QVBoxLayout()

        # 用户名输入
        self.username_label = QtWidgets.QLabel("用户名:")
        self.username_input = QtWidgets.QLineEdit()

        # 密码输入
        self.password_label = QtWidgets.QLabel("密码:")
        self.password_input = QtWidgets.QLineEdit()
        self.password_input.setEchoMode(QtWidgets.QLineEdit.Password)

        # 邮箱输入（注册专用）
        self.email_label = QtWidgets.QLabel("邮箱:")
        self.email_input = QtWidgets.QLineEdit()
        self.email_input.setVisible(False)
        self.email_label.setVisible(False)

        self.status_label = QtWidgets.QLabel()
        self.status_label.setStyleSheet("color: red;")

        # 按钮
        self.submit_button = QtWidgets.QPushButton("登录")
        self.mode_toggle_button = QtWidgets.QPushButton("切换到注册")

        button_layout = QtWidgets.QHBoxLayout()
        button_layout.addWidget(self.submit_button)
        button_layout.addWidget(self.mode_toggle_button)

        # 添加到布局
        self.main_layout.addWidget(self.username_label)
        self.main_layout.addWidget(self.username_input)
        self.main_layout.addWidget(self.password_label)
        self.main_layout.addWidget(self.password_input)
        self.main_layout.addWidget(self.email_label)
        self.main_layout.addWidget(self.email_input)
        self.main_layout.addWidget(self.status_label)
        self.main_layout.addLayout(button_layout)

        self.setLayout(self.main_layout)
        self.connect_signals()

    def connect_signals(self):
        self.submit_button.clicked.connect(self.handle_submit)
        self.mode_toggle_button.clicked.connect(self.toggle_mode)

    def toggle_mode(self):
        self.is_register_mode = not self.is_register_mode
        if self.is_register_mode:
            self.setWindowTitle("用户注册")
            self.submit_button.setText("注册")
            self.mode_toggle_button.setText("切换到登录")
            self.email_input.setVisible(True)
            self.email_label.setVisible(True)
            self.setFixedSize(400, 450)
        else:
            self.setWindowTitle("用户登录")
            self.submit_button.setText("登录")
            self.mode_toggle_button.setText("切换到注册")
            self.email_input.setVisible(False)
            self.email_label.setVisible(False)
            self.setFixedSize(400, 350)
        self.clear_form()

    def clear_form(self):
        self.username_input.clear()
        self.password_input.clear()
        self.email_input.clear()

    def validate_login_inputs(self):
        username = self.username_input.text().strip()
        password = self.password_input.text()
        if len(username) < 3 or len(username) > 50:
            return False, "用户名需3-50个字符"
        if not re.match(r'^\w+$', username):
            return False, "用户名只能包含字母、数字和下划线"
        if len(password) < 6:
            return False, "密码至少需要6位"
        return True, ""

    def validate_register_inputs(self):
        valid, msg = self.validate_login_inputs()
        if not valid:
            return valid, msg
        email = self.email_input.text().strip().lower()
        if not re.match(r'^[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+$', email):
            return False, "邮箱格式不正确"
        return True, ""

    def handle_submit(self):
        if self.is_register_mode:
            self.handle_register()
        else:
            self.handle_login()

    def handle_login(self):
        valid, msg = self.validate_login_inputs()
        if not valid:
            self.status_label.setText(msg)
            return

        username = self.username_input.text()
        password = self.password_input.text()
        try:
            response = self.api_client.login(username, password)

            if response.status_code != 200:
                try:
                    error_data = response.json()
                    error_msg = error_data.get('message', '登录失败')
                except:
                    error_msg = response.text or '登录失败'
                self.status_label.setText(f"错误：{error_msg}")
                return

            data = response.json()
            # 保存令牌到API客户端
            self.api_client.save_tokens(
                data['access_token'],
                data['refresh_token'],
                datetime.fromisoformat(data['refresh_token_expires'])
            )

            self.login_user_data = data
            self.login_success.emit(data)
            self.accept()
        except APIError as e:
            self.status_label.setText(f"错误：{str(e)}")
        except requests.exceptions.ConnectionError:
            self.status_label.setText("无法连接服务器，请检查网络")
        except Exception as e:
            logger.error(f"登录异常：{str(e)}", exc_info=True)
            self.status_label.setText("登录失败，请重试")

    def handle_register(self):
        valid, msg = self.validate_register_inputs()
        if not valid:
            self.status_label.setText(msg)
            return

        username = self.username_input.text()
        password = self.password_input.text()
        email = self.email_input.text()

        try:
            self.api_client.clear_tokens()
            response = self.api_client.register(username, password, email)
            # 放宽成功状态码检查
            if response.status_code not in (200, 201):
                try:
                    error_data = response.json()
                    error_msg = error_data.get('message', '注册失败')
                except:
                    error_msg = response.text or f'注册失败 (HTTP {response.status_code})'
                self.status_label.setText(f"注册失败：{error_msg}")
                return

            # 解析响应数据
            data = response.json()

            # 保存令牌和用户数据
            refresh_expires = datetime.fromisoformat(data.get('refresh_token_expires'))
            self.api_client.save_tokens(
                data.get('access_token'),
                data.get('refresh_token'),
                refresh_expires
            )
            self.register_user_data = data

            # 直接触发登录流程（关键修复）
            self.login_user_data = data
            self.login_success.emit(data)  # 触发登录成功信号
            self.accept()  # 关闭对话框
            return  # 直接返回，不再执行后续UI切换
        except APIError as e:
            self.status_label.setText(f"错误：{str(e)}")
        except requests.exceptions.ConnectionError:
            self.status_label.setText("无法连接服务器，请检查网络")
        except Exception as e:
            logger.error(f"注册异常：{str(e)}", exc_info=True)
            self.status_label.setText("注册失败，请重试")

    def get_user_data(self):
        """获取用户数据（登录或注册成功后的数据）"""
        return self.login_user_data or self.register_user_data
if __name__ == "__main__":
    import sys
    app = QtWidgets.QApplication(sys.argv)
    dialog = AuthDialog()
    dialog.exec_()