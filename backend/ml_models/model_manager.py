# 模型管理器实现（新增backend/ml_models/model_manager.py）
import importlib
from pathlib import Path

import torch
from collections import OrderedDict

from backend.database import get_db
from backend.logger_config import logger
from backend.utils import config


class ModelManager:

    _cache = OrderedDict()
    _max_cache = 5
    _model_cache = {}  # 使用字典缓存模型实例

    def __init__(self, models, api_client, parent=None):
        super().__init__(parent)
        self.api_client = api_client
        self.models = models
        self.init_ui()
        self.load_models()  # 初始化时加载模型

    def load_models(self):
        """从传入的models数据加载列表"""
        self.model_list.clear()
        for model in self.models:
            item = f"{model['name']}@{model['version']}"
            self.model_list.addItem(item)

    @classmethod
    def get_model(cls, model_name: str, version: str):
        """根据名称和版本加载模型"""
        cache_key = f"{model_name}@{version}"
        if cache_key in cls._model_cache:
            return cls._model_cache[cache_key]

        try:
            with get_db() as conn:
                with conn.cursor(dictionary=True) as cursor:
                    cursor.execute("""
                        SELECT name, version, file_path, module_path 
                        FROM models 
                        WHERE name = %s AND version = %s
                    """, (model_name, version))
                    model_info = cursor.fetchone()

                    if not model_info:
                        raise ValueError(f"Model {model_name}@{version} not registered")

                    # 加载模型模块
                    module_name = f"backend.ml_models.{model_info['module_path']}"
                    module = importlib.import_module(module_name)
                    model_class = getattr(module, model_info['name'])
                    model = model_class().to(config.DEVICE)

                    # 加载权重
                    weight_path = Path(config.MODEL_DIR) / model_info['file_path']
                    if not weight_path.exists():
                        raise FileNotFoundError(f"权重文件不存在: {weight_path}")

                    state_dict = torch.load(weight_path, map_location=config.DEVICE, weights_only=True)
                    model.load_state_dict(state_dict)
                    model.eval()

                    # 更新缓存
                    cls._model_cache[cache_key] = model
                    return model

        except Exception as e:
            logger.error(f"模型加载失败: {str(e)}")
            raise RuntimeError(f"加载模型失败: {str(e)}")
    @classmethod
    def refresh_models(cls, api_client):
        """从服务端刷新模型列表"""
        try:
            response = api_client.get_models()
            return response.json() if response.ok else []
        except Exception as e:
            logger.error(f"模型刷新失败: {str(e)}")
            return []

    @classmethod
    def get_model_info(cls, model_str):
        """解析模型标识符"""
        if '__v' not in model_str:
            raise ValueError("Invalid model format")
        name, version = model_str.split('__v', 1)
        return name, version