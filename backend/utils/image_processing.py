import cv2
import numpy as np
import base64
from io import BytesIO
from PIL import Image

from torchvision import transforms


def preprocess_image(image_array):
    """图像预处理：灰度化、二值化、去噪"""
    if len(image_array.shape) == 3:
        image_gray = cv2.cvtColor(image_array, cv2.COLOR_BGR2GRAY)
    else:
        image_gray = image_array
    _, binary_image = cv2.threshold(image_gray, 128, 255, cv2.THRESH_BINARY_INV)
    kernel = np.ones((3, 3), np.uint8)
    return cv2.morphologyEx(binary_image, cv2.MORPH_OPEN, kernel)


def find_and_sort_contours(image):
    """查找并按从左到右顺序排序轮廓"""
    contours, _ = cv2.findContours(image, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    return sorted(contours, key=lambda ctr: cv2.boundingRect(ctr)[0])


def pad_image(char_image, target_size=28):
    """将字符图像填充为正方形并resize到模型输入尺寸"""
    height, width = char_image.shape
    max_size = max(height, width)
    padded = np.zeros((max_size, max_size), dtype=np.uint8)
    x_offset = (max_size - width) // 2
    y_offset = (max_size - height) // 2
    padded[y_offset:y_offset + height, x_offset:x_offset + width] = char_image
    return cv2.resize(padded, (target_size, target_size), interpolation=cv2.INTER_AREA)


def imagetensor_from_array(image_array):
    """将图像数组转换为模型输入张量"""
    transform = transforms.Compose([
        transforms.ToTensor(),
        transforms.Normalize((0.1307,), (0.3081,))
    ])
    return transform(image_array).unsqueeze(0)


def process_and_split(image):
    """仅处理图像并返回字符张量列表（不包含模型预测）"""
    try:
        image_array = np.array(image)
        processed = preprocess_image(image_array)
        contours = find_and_sort_contours(processed)
        if not contours:
            return None, "未检测到字符轮廓"

        char_tensors = []
        for contour in contours:
            x, y, w, h = cv2.boundingRect(contour)
            char_image = processed[y:y + h, x:x + w]
            padded_char = pad_image(char_image)
            char_tensor = imagetensor_from_array(padded_char)
            char_tensors.append(char_tensor)

        return char_tensors, None  # 返回张量列表和错误信息（无错误时为None）
    except Exception as e:
        return None, str(e)
def base64_to_image(base64_str: str):
    try:
        # 处理带数据前缀的Base64（如"data:image/png;base64,"）
        if 'base64,' in base64_str:
            base64_str = base64_str.split('base64,')[1]
        image_data = base64.b64decode(base64_str)
        return Image.open(BytesIO(image_data))
    except Exception as e:
        raise ValueError("无效的Base64图像数据") from e  # 明确错误类型

def image_to_base64(image):
    """PIL图像转Base64字符串"""
    buffer = BytesIO()
    image.save(buffer, format="PNG")
    return base64.b64encode(buffer.getvalue()).decode("utf-8")
