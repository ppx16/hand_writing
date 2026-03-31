from datetime import datetime
from PyQt5.QtWidgets import (
    QGroupBox, QVBoxLayout, QPushButton, QComboBox,
    QMessageBox, QListWidget, QListWidgetItem
)
from PyQt5.QtCore import Qt
from frontend.dialogs.HistoryDetailDialog import HistoryDetailDialog, HistoryItemDetailDialog
from frontend.api.api_client import APIError
from backend.api_server import logger
from frontend.dialogs.ModelManagerDialog import ModelManagerDialog
from frontend.dialogs.auth_dialog import AuthDialog


class ControlPanel(QGroupBox):
    def __init__(self, drawing_board, result_display, api_client):
        super().__init__("操作面板")
        self.drawing_board = drawing_board
        self.result_display = result_display
        self.api_client = api_client
        self.current_user_id = None
        self.current_username = "未登录"
        self.is_admin = False  # 新增初始化
        self.init_ui_elements()
        self.connect_signals()
        self.setup_layout()
        if self.try_auto_login():
            QMessageBox.information(self, "欢迎回来", "您的会话已自动恢复")

    def init_ui_elements(self):
        self.recognize_btn = QPushButton("立即识别")
        self.clear_btn = QPushButton("清空画布")
        self.history_list = QListWidget()  # 历史记录列表
        self.import_btn = QPushButton("导入图片")
        self.settings_btn = QPushButton("设置")  # 设置图标按钮
        self.manage_models_btn = QPushButton("管理模型")
        self.manage_models_btn.setVisible(False)  # 初始隐藏
        self.user_status_btn = QPushButton(self.current_username)
        self.model_selector = QComboBox()
        self.model_selector.addItems(self.load_available_models())
    def setup_layout(self):
        layout = QVBoxLayout()
        # 一次性添加所有组件
        layout.addWidget(self.user_status_btn)
        layout.addWidget(self.settings_btn)  # 确保添加设置按钮
        layout.addWidget(self.model_selector)
        layout.addWidget(self.import_btn)
        layout.addWidget(self.manage_models_btn)  # 添加管理模型按钮
        layout.addWidget(self.recognize_btn)
        layout.addWidget(self.clear_btn)
        layout.addWidget(self.result_display)
        layout.addWidget(self.history_list)
        self.setLayout(layout)  # 仅设置一次布局


    def connect_signals(self):
        self.import_btn.clicked.connect(self.handle_import_image)
        self.settings_btn.clicked.connect(self.show_settings_menu)
        self.user_status_btn.clicked.connect(self.show_authentication_dialog)
        self.recognize_btn.clicked.connect(self.trigger_recognition)
        self.clear_btn.clicked.connect(self.drawing_board.clear_canvas)
        self.history_list.itemDoubleClicked.connect(self.show_history_detail)
        self.manage_models_btn.clicked.connect(self.handle_manage_models)

    def try_auto_login(self):
        """尝试自动登录（使用刷新令牌）"""
        if not self.api_client.try_auto_login():
            logger.info("自动登录失败，清除无效令牌")
            self.api_client.clear_tokens()  # 确保清除无效令牌
            return False

        # 修复：添加令牌验证后的用户信息更新
        return self.update_user_info()

    def update_user_info(self):
        """获取当前用户信息并更新UI"""
        try:
            response = self.api_client.get("user/current")
            if response.status_code == 200:
                user_data = response.json()
                self.update_ui_after_login(user_data)
                return True
            return False
        except APIError as e:
            logger.error(f"获取用户信息失败: {str(e)}")
            return False

    def update_ui_after_login(self, user_data):
        """登录后更新UI状态 - 确保保存所有令牌"""
        # 修复：确保从数据中获取用户ID
        user_id = user_data.get('user_id')
        if not user_id:
            logger.error("用户数据缺少user_id字段")
            return
        self.current_user_id = user_data.get('user_id')
        self.current_username = user_data.get('username', '用户')
        self.is_admin = user_data.get('is_admin', False)

        self.user_status_btn.setText(f"用户: {self.current_username}")
        self.manage_models_btn.setVisible(self.is_admin)
        self.refresh_model_list()

    def show_authentication_dialog(self):
        dialog = AuthDialog(parent=self, api_client=self.api_client)
        if dialog.exec_() == AuthDialog.Accepted:
            user_data = dialog.get_user_data()
            if user_data:
                # 保存令牌和过期时间
                self.api_client.save_tokens(
                    user_data.get('access_token'),
                    user_data.get('refresh_token'),
                    datetime.fromisoformat(user_data.get('refresh_token_expires'))
                )
                # 调用处理手动登录的方法
                self.update_ui_after_login(user_data)


    def logout(self):
        """登出处理 - 确保清除所有令牌"""
        try:
            # 调用登出API
            response = self.api_client.request('POST', 'logout')
            if response.status_code == 200:
                logger.info("登出API调用成功")
        except APIError as e:
            logger.warning(f"登出API调用失败: {str(e)}")
        except Exception as e:
            logger.error(f"登出处理异常: {str(e)}")        # 清除本地状态
        self.api_client.clear_tokens()
        self.current_user_id = None
        self.current_username = "未登录"
        self.is_admin = False

        # 更新UI
        self.model_selector.clear()
        self.history_list.clear()
        self.user_status_btn.setText("未登录")
        self.manage_models_btn.setVisible(False)

        QMessageBox.information(self, "提示", "已成功退出登录")
    def load_available_models(self):
        """获取可用模型（带错误处理）"""
        model_strings = []  # 初始化 model_strings 变量
        try:
            response = self.api_client.get("models")
            if response.status_code == 200:
                # 将字典列表转换为字符串列表
                models = response.json()
                model_strings = [
                    f"{model['name']}@{model['version']}"
                    for model in models
                ]

            if not model_strings:
                self.model_selector.addItem("暂无可用模型")
            else:
                # 清空并添加新的模型列表
                self.model_selector.clear()
                self.model_selector.addItems(model_strings)
            return model_strings
        except APIError as e:
            if e.response.status_code == 401:
                QMessageBox.warning(self, "需要登录", "请先登录以加载模型列表")
                return []
            else:
                self.handle_error(e)
                return []

    def load_model_preference(self):
        """加载用户保存的模型偏好"""
        if not self.current_user_id:
            return
        """加载模型偏好（处理空值）"""
        try:
            pref = self.api_client.get_user_preferences()
            if pref:
                index = self.model_selector.findText(pref)
                if index >= 0:
                    self.model_selector.setCurrentIndex(index)
            else:
                self.model_selector.setCurrentIndex(-1)
                QMessageBox.information(self, "提示", "请先选择默认模型")
        except Exception as e:
            logger.error(f"加载偏好失败: {str(e)}")

    def trigger_recognition(self):
        if not self.check_login():
            return

        # 获取画布图像数据
        image_data = self.drawing_board.get_image_base64()

        # 构建请求数据
        data = {
            "image": image_data,
            "model": self.model_selector.currentText()
        }
        try:
            response = self.api_client.predict(data)  # 明确传递字典变量
            # 添加状态码检查
            if response.status_code != 200:
                try:
                    error_data = response.json()
                    error_msg = error_data.get('message', '未知错误')
                except:
                    error_msg = response.text or '未知错误'
                QMessageBox.warning(self, "识别失败", f"错误代码: {response.status_code}\n{error_msg}")
                return

            # 添加字段存在性检查
            if "prediction" not in response.json():
                QMessageBox.warning(self, "识别失败", "后端返回的数据格式不正确")
                return
            prediction_result = response.json()["prediction"]
            confidence = response.json().get("confidence", 0)  # 直接使用后端返回的百分比值

            self.result_display.setText(
                f"识别结果: {prediction_result}\n置信度: {confidence:.1f}%"
            )

            item = QListWidgetItem(
                f"结果:{prediction_result} 置信度:{confidence:.1f}%"
            )
            history_id = response.json().get("history_id")  # 获取返回的history_id
            item.setData(Qt.UserRole, history_id)  # 设置UserRole数据
            self.history_list.insertItem(0, item)  # 插入顶部而非追加
        except APIError as e:
            if e.response.status_code == 401:
                # 尝试刷新令牌
                if self.api_client.refresh_access_token():
                    # 重试识别
                    response = self.api_client.predict(data)
                else:
                    QMessageBox.warning(self, "会话过期", "请重新登录")
                    self.logout()
            else:
                self.handle_error(e)

    def handle_error(self, e):
        """统一错误处理"""
        error_msg = ""
        context = "识别请求失败"

        if isinstance(e, APIError):
            if e.response is not None:
                # 处理服务端返回的已知错误
                error_msg = e.response.json().get('message', '未知服务端错误')
            else:
                error_msg = '网络请求失败，请检查连接'
        else:
            error_msg = f'系统错误: {str(e)}'

        QMessageBox.warning(self, "识别失败", f"{context}\n错误原因：{error_msg}")
        logger.error(f"{context}: {error_msg}")

    def handle_import_image(self):
        from PyQt5.QtWidgets import QFileDialog
        file_path, _ = QFileDialog.getOpenFileName(
            self, "选择图片", "", "Image Files (*.png *.jpg *.jpeg)")

        if file_path:
            # 加载图片到画板而不是直接预测
            success = self.drawing_board.load_image(file_path)
            if not success:
                QMessageBox.warning(self, "错误", "无法加载图片，请检查文件格式。")

    def show_settings_menu(self):
        from PyQt5.QtWidgets import QMenu
        menu = QMenu(self)

        # 菜单项
        logout_action = menu.addAction("退出登录")
        pref_action = menu.addAction("更改模型偏好")
        history_action = menu.addAction("查看详细历史")

        # 连接动作
        logout_action.triggered.connect(self.logout)
        pref_action.triggered.connect(self.handle_change_preference)
        history_action.triggered.connect(self.handle_show_history)

        # 显示菜单
        menu.exec_(self.settings_btn.mapToGlobal(self.settings_btn.rect().bottomLeft()))

    def handle_change_preference(self):
        if not self.check_login():  # 新增登录检查
            return

        try:
            # 从API获取可用模型
            response = self.api_client.get_models()
            # 将字典列表转换为字符串列表
            models = response.json()
            model_strings = [
                f"{model['name']}@{model['version']}"
                for model in models
            ]

            # 创建选择对话框
            from PyQt5.QtWidgets import QInputDialog
            # 使用转换后的字符串列表
            model, ok = QInputDialog.getItem(
                self,
                "修改默认模型",
                "选择模型:",
                model_strings,
                current=self.model_selector.currentIndex()
            )

            if ok and model:
                # 调用更新接口
                response = self.api_client.update_preference(
                    key='default_model',
                    value=model
                )
                if response.status_code == 200:
                    self.model_selector.setCurrentText(model)
                    QMessageBox.information(self, "成功", "默认模型已更新")
        except APIError as e:
            self.handle_error(e)

    def handle_show_history(self):
        if not self.check_login():
            return
        dialog = HistoryDetailDialog(parent=self, api_client=self.api_client)
        dialog.exec_()

    def show_history_detail(self, item):
        history_id = item.data(Qt.UserRole)
        if not history_id:
            QMessageBox.warning(self, "错误", "无效的历史记录ID")
            return

        try:
            response = self.api_client.get(f"history/{history_id}")
            if response.status_code == 200:
                detail_data = response.json()
                dialog = HistoryItemDetailDialog(detail_data, self)  # 使用新对话框
                dialog.exec_()
        except APIError as e:
            self.handle_error(e)

    def handle_manage_models(self):
        try:
            response = self.api_client.get_models()
            models = response.json()
            dialog = ModelManagerDialog(self.api_client, self)
            dialog.exec_()
            self.refresh_model_list()  # 更新模型选择下拉框
        except APIError as e:
            self.handle_error(e)

    def refresh_model_list(self):
        """主动刷新模型列表"""
        try:
            response = self.api_client.get("/models")
            if response.status_code == 200:
                # 将字典列表转换为字符串列表
                models = response.json()
                model_strings = [
                    f"{model['name']}@{model['version']}"
                    for model in models
                ]

                self.model_selector.clear()
                if model_strings:
                    self.model_selector.addItems(model_strings)
                else:
                    self.model_selector.addItem("暂无可用模型")
                    self.recognize_btn.setEnabled(False)
                    self.import_btn.setEnabled(False)

                self.load_model_preference()  # 加载用户偏好
        except APIError as e:
            logger.error(f"刷新模型列表异常: {str(e)}")
            QMessageBox.warning(self, "错误", f"刷新模型列表失败: {str(e)}")

    def check_login(self):
        if not self.current_user_id:
            QMessageBox.warning(self, "提示", "请先登录后再进行操作")
            return False
        return True



