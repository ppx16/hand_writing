# 修改文档1的ModelManagerDialog类
import importlib
import re
from pathlib import Path

import torch
from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import QMessageBox, QInputDialog, QFileDialog, QListWidgetItem, QDialog, QListWidget, QHBoxLayout, \
    QPushButton, QVBoxLayout

from frontend.api.api_client import APIError


class ModelManagerDialog(QDialog):
    def __init__(self, api_client, parent=None):
        super().__init__(parent)
        self.api_client = api_client
        self.models = []
        self.init_ui()
        self.load_models()

    def init_ui(self):
        """初始化界面元素"""
        self.setWindowTitle("模型管理")
        self.setMinimumSize(600, 400)

        # 创建组件
        self.list_widget = QListWidget()
        self.upload_btn = QPushButton("上传模型")
        self.delete_btn = QPushButton("删除模型")

        # 按钮布局
        button_layout = QHBoxLayout()
        button_layout.addWidget(self.upload_btn)
        button_layout.addWidget(self.delete_btn)

        # 主布局
        main_layout = QVBoxLayout()
        main_layout.addWidget(self.list_widget)
        main_layout.addLayout(button_layout)
        self.setLayout(main_layout)

        # 连接信号
        self.upload_btn.clicked.connect(self.upload_model)
        self.delete_btn.clicked.connect(self.delete_model)
    def load_models(self):
        """从API加载模型列表"""
        try:
            response = self.api_client.get_models()
            if response.status_code == 200:
                self.models = response.json()
                self.refresh_list()
        except APIError as e:
            QMessageBox.critical(self, "错误", f"加载失败: {str(e)}")

    def refresh_list(self):
        """刷新列表显示"""
        self.list_widget.clear()
        for model in self.models:
            # 使用module字段替代path
            item_text = f"{model['name']}@{model['version']} - {model['module_path']}"
            item = QListWidgetItem(item_text)
            item.setData(Qt.UserRole, model['id'])
            self.list_widget.addItem(item)

    def upload_model(self):
        try:
            # 第一步：选择模型权重文件
            weight_path, _ = QFileDialog.getOpenFileName(
                self, "选择模型权重文件", "", "PyTorch模型 (*.pth)"
            )
            if not weight_path:
                return

            # 第二步：从API获取可用模块列表
            response = self.api_client.get_available_modules()
            if response.status_code != 200:
                raise APIError(f"获取模块列表失败: HTTP {response.status_code}")

            data = response.json()
            module_files = data.get('modules', [])
            if not module_files:
                raise ValueError("后端未注册任何模型模块")

            # 第三步：让用户选择模块
            module_name, ok = QInputDialog.getItem(
                self, "选择模块", "选择模型类所在的模块:",
                module_files, editable=False
            )
            if not ok or not module_name:
                return

            # 第四步：动态获取模块中的模型类列表
            response = self.api_client.get_module_classes(module_name)
            if response.status_code != 200:
                raise APIError(f"获取模型类失败: HTTP {response.status_code}")

            class_list = response.json().get('classes', [])
            if not class_list:
                raise ValueError(f"模块 {module_name} 中没有可用的模型类")

            # 第五步：让用户选择模型类
            class_name, ok = QInputDialog.getItem(
                self, "选择模型类", "选择模型类:",
                class_list, editable=False
            )
            if not ok or not class_name:
                return

            # 第六步：获取版本号（尝试从文件名提取）
            base_name = Path(weight_path).stem
            version_match = re.search(r'v(\d+\.\d+\.\d+)', base_name)
            default_version = version_match.group(1) if version_match else "1.0.0"

            version, ok = QInputDialog.getText(
                self, "版本号", "输入版本号（格式：1.0.0）：",
                text=default_version
            )
            if not ok or not re.match(r'^\d+\.\d+\.\d+$', version):
                raise ValueError("版本号格式应为X.X.X")

            # 第七步：上传模型
            response = self.api_client.upload_model(
                name=class_name,
                version=version,
                file_path=weight_path,
                module_path=module_name
            )

            if response.status_code == 201:
                QMessageBox.information(self, "成功", "模型上传成功")
                self.load_models()  # 刷新模型列表
            else:
                raise APIError(f"上传失败: HTTP {response.status_code}")

        except ValueError as e:
            QMessageBox.critical(self, "错误", str(e))
        except APIError as e:
            self._handle_error(e, "上传失败")
    def delete_model(self):
        """删除模型"""
        selected = self.list_widget.currentItem()
        if not selected: return

        model_id = selected.data(Qt.UserRole)
        confirm = QMessageBox.question(
            self, "确认删除", "确定要删除该模型吗？")
        if confirm != QMessageBox.Yes: return

        try:
            response = self.api_client.delete_model(model_id)
            if response.status_code == 200:
                self.models = [m for m in self.models if m['id'] != model_id]
                self.refresh_list()
                QMessageBox.information(self, "成功", "删除成功")
        except APIError as e:
            self._handle_error(e, "删除失败")

    def _handle_error(self, error, context=""):
        """统一错误处理"""
        # 处理没有response对象的情况
        if not hasattr(error, 'response') or error.response is None:
            # 直接使用异常消息
            error_msg = str(error)
            if "登录会话已过期" in error_msg:
                error_msg = "登录会话已过期，请重新登录"
            QMessageBox.critical(self, "错误", f"{context}\n{error_msg}")
            return

        # 处理有response对象的情况
        try:
            error_msg = error.response.json().get('message', '未知错误')
        except:
            error_msg = error.response.text or '未知错误'

        if error.response.status_code == 403:
            error_msg = "权限不足，请联系管理员"

        QMessageBox.critical(self, "错误", f"{context}\n{error_msg}")