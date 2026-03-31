import base64
from PyQt5.QtCore import Qt
from PyQt5.QtGui import QPixmap
from PyQt5.QtWidgets import QDialog, QVBoxLayout, QScrollArea, QWidget, QFrame, QHBoxLayout, QLabel, QFormLayout, \
     QPushButton, QMessageBox
from dateutil.parser import parse
from frontend.api.api_client import APIError


class HistoryDetailDialog(QDialog):
    def __init__(self, parent=None, api_client=None):  # 调整参数顺序
        super().__init__(parent)
        self.api_client = api_client
        self.current_page = 1
        self.setWindowTitle("完整识别历史")
        self.setMinimumSize(800, 600)

        # 主布局
        layout = QVBoxLayout()
        self.setLayout(layout)

        # 分页控件
        pagination_layout = QHBoxLayout()
        self.prev_btn = QPushButton("上一页")
        self.next_btn = QPushButton("下一页")
        self.page_label = QLabel("第1页")
        pagination_layout.addWidget(self.prev_btn)
        pagination_layout.addWidget(self.page_label)
        pagination_layout.addWidget(self.next_btn)

        # 滚动区域
        scroll_area = QScrollArea()
        self.content_widget = QWidget()
        self.content_layout = QVBoxLayout(self.content_widget)

        # 组装布局
        layout.addLayout(pagination_layout)
        layout.addWidget(scroll_area)
        scroll_area.setWidgetResizable(True)
        scroll_area.setWidget(self.content_widget)

        # 信号连接
        self.prev_btn.clicked.connect(lambda: self.load_page(self.current_page - 1))
        self.next_btn.clicked.connect(lambda: self.load_page(self.current_page + 1))

        # 初始加载
        self.load_page(1)

    def load_page(self, page):
        try:
            # 调用分页API
            response = self.api_client.get("history", params={
                "page": page,
                "per_page": 5  # 每页5条
            })

            # 检查响应状态
            if response.status_code != 200:
                QMessageBox.warning(self, "错误", f"加载失败: HTTP {response.status_code}")
                return

            try:
                data = response.json()
            except ValueError:
                QMessageBox.warning(self, "错误", "无效的响应格式")
                return

            # 清空现有内容
            while self.content_layout.count():
                child = self.content_layout.takeAt(0)
                if child.widget():
                    child.widget().deleteLater()

            # 添加历史条目
            for item in data['data']:
                self.add_history_item(item)

            # 更新分页状态
            self.current_page = page
            self.page_label.setText(f"第{page}页/共{data['pagination']['total_pages']}页")
            self.prev_btn.setEnabled(page > 1)
            self.next_btn.setEnabled(page < data['pagination']['total_pages'])

        except APIError as e:
            QMessageBox.warning(self, "错误", f"加载失败: {str(e)}")
        except Exception as e:
            QMessageBox.warning(self, "错误", f"未知错误: {str(e)}")

    def add_history_item(self, item):
        """添加单个历史记录项"""
        try:
            # 自动解析各种时间格式
            dt_obj = parse(item['recognition_time'])
            dt_obj = dt_obj.astimezone()
            formatted_time = dt_obj.strftime('%Y-%m-%d %H:%M:%S')
        except Exception as e:
            formatted_time = "时间格式错误"
        # 创建组件
        item_frame = QFrame()
        item_frame.setFrameShape(QFrame.StyledPanel)
        item_layout = QHBoxLayout(item_frame)

        # 图片预览（带点击放大功能）
        img_label = QLabel()
        img_data = base64.b64decode(item['image_data'].split(",")[-1])  # 处理数据前缀
        pixmap = QPixmap()
        pixmap.loadFromData(img_data)
        img_label.setPixmap(pixmap.scaled(120, 120, Qt.KeepAspectRatio))
        img_label.mousePressEvent = lambda e, p=pixmap: self.show_full_image(p)

        # 文字信息
        text_layout = QVBoxLayout()
        text_layout.addWidget(QLabel(f"🕒 识别时间: {formatted_time}"))
        model_info = f"{item['model_name']}@{item['model_version']}"
        text_layout.addWidget(QLabel(f"🤖 使用模型: {model_info}"))
        text_layout.addWidget(QLabel(f"🔍 识别结果: {item['result']}"))
        text_layout.addWidget(QLabel(f"📊 置信度: {item.get('confidence', 0) :.1f}%"))

        # 布局组合
        item_layout.addWidget(img_label)
        item_layout.addLayout(text_layout)
        self.content_layout.addWidget(item_frame)

        # 添加分隔线
        separator = QFrame()
        separator.setFrameShape(QFrame.HLine)
        self.content_layout.addWidget(separator)

    def show_full_image(self, pixmap):
        """显示完整尺寸图片"""
        full_image_window = QDialog(self)
        layout = QVBoxLayout(full_image_window)
        label = QLabel()
        label.setPixmap(pixmap.scaled(600, 600, Qt.KeepAspectRatio))
        layout.addWidget(label)
        full_image_window.exec_()



class HistoryItemDetailDialog(QDialog):
    def __init__(self, detail_data, parent=None):
        super().__init__(parent)
        self.detail_data = detail_data
        self.setWindowTitle("识别详情")
        self.init_ui()

    def init_ui(self):
        layout = QVBoxLayout()
        scroll_area = QScrollArea()
        content_widget = QWidget()
        content_layout = QVBoxLayout(content_widget)
        scroll_area.setWidgetResizable(True)
        scroll_area.setWidget(content_widget)

        # 解析时间
        try:
            dt = parse(self.detail_data['recognition_time'])
            formatted_time = dt.strftime('%Y-%m-%d %H:%M:%S')
        except:
            formatted_time = "未知时间"

        # 添加详情信息
        form_layout = QFormLayout()
        form_layout.addRow("识别时间：", QLabel(formatted_time))
        form_layout.addRow("识别结果：", QLabel(self.detail_data['result']))
        form_layout.addRow("置信度：", QLabel(f"{self.detail_data['confidence']}%"))
        form_layout.addRow("使用模型：", QLabel(f"{self.detail_data['model_name']}@{self.detail_data['model_version']}"))

        # 图片显示
        img_label = QLabel()
        img_data = self.detail_data.get('image_data', '')
        if img_data:
            img_data = base64.b64decode(img_data.split(",")[-1])
            pixmap = QPixmap()
            pixmap.loadFromData(img_data)
            img_label.setPixmap(pixmap.scaled(300, 300, Qt.KeepAspectRatio))
        else:
            img_label.setText("无图片数据")

        content_layout.addLayout(form_layout)
        content_layout.addWidget(img_label)
        layout.addWidget(scroll_area)
        self.setLayout(layout)