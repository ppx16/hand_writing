import base64
import os
from tkinter import filedialog, messagebox

from PyQt5.QtGui import QPainter, QPainterPath, QPen, QImage, QColor
from PyQt5.QtCore import Qt, QBuffer
from PyQt5.QtWidgets import QWidget
from frontend.styles import style


class DrawingBoard(QWidget):
    def __init__(self):
        super(DrawingBoard,self).__init__()
        self.setMinimumSize(400, 400)
        self.path = QPainterPath()
        self.pen = QPen(Qt.black, 14, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
        self.grid_color = QColor(style.STYLE_SCHEME['border'])
        self.loaded_image = None  # 存储加载的图片
        self.imported_image = None  # 存储导入的图片（作为图像对象）

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.path.moveTo(event.pos())

    def mouseMoveEvent(self, event):
        if event.buttons() & Qt.LeftButton:
            self.path.lineTo(event.pos())
            #调用paintEvent
            self.update()

    def is_image_valid(self):
        return not self.path.isEmpty()  # 检查路径是否非空

    def get_image_base64(self):
        """将画布内容转换为Base64编码的PNG图像数据（合并手绘和导入的图片）"""
        # 创建与画布大小一致的QImage（RGB格式）
        image = QImage(self.size(), QImage.Format_RGB888)

        # 创建临时画布
        temp_painter = QPainter(image)
        temp_painter.fillRect(self.rect(), Qt.white)  # 确保背景为白色

        # 先绘制导入的图片（如果有）
        if self.imported_image and not self.imported_image.isNull():
            # 计算居中位置
            scaled = self.imported_image.scaled(
                self.size(),
                Qt.KeepAspectRatio,
                Qt.SmoothTransformation
            )
            x = (self.width() - scaled.width()) // 2
            y = (self.height() - scaled.height()) // 2
            temp_painter.drawImage(x, y, scaled)

        # 再绘制手绘路径
        temp_painter.setPen(self.pen)
        temp_painter.drawPath(self.path)

        temp_painter.end()

        # 转换为PNG格式
        buffer = QBuffer()
        buffer.open(QBuffer.ReadWrite)
        image.save(buffer, "PNG")

        # 返回带数据前缀的完整Base64字符串
        return f"data:image/png;base64,{base64.b64encode(buffer.data()).decode('utf-8')}"
    def load_image(self, file_path):
        """加载外部图片到画板"""
        try:
            self.imported_image = QImage(file_path)
            if self.imported_image.isNull():
                return False

            return True
        except Exception as e:
            print(f"加载图片失败: {str(e)}")
            return False

    def paintEvent(self, event):
        super().paintEvent(event)
        painter = QPainter(self)
        # 绘制网格背景
        painter.fillRect(self.rect(), QColor(style.STYLE_SCHEME['bg_secondary']))
        painter.setPen(QPen(self.grid_color, 1, Qt.DotLine))
        grid_size = 40
        for x in range(0, self.width(), grid_size):
            painter.drawLine(x, 0, x, self.height())
        for y in range(0, self.height(), grid_size):
            painter.drawLine(0, y, self.width(), y)

        # 绘制导入的图片（如果有）
        if self.imported_image and not self.imported_image.isNull():
            # 计算居中位置
            scaled = self.imported_image.scaled(
                self.size(),
                Qt.KeepAspectRatio,
                Qt.SmoothTransformation
            )
            x = (self.width() - scaled.width()) // 2
            y = (self.height() - scaled.height()) // 2
            painter.drawImage(x, y, scaled)

        # 绘制路径
        painter.setPen(self.pen)
        painter.drawPath(self.path)
        painter.end()

    def clear_canvas(self):
        self.path = QPainterPath()
        self.imported_image = None  # 清除导入的图片
        self.update()