# config.py
import os
import pathlib
from datetime import timedelta

import torch

# 环境配置
DEVICE = torch.device("cuda" if torch.cuda.is_available() else "cpu")

# JWT配置
JWT_SECRET_KEY = "d4a3d8e7b2c1a9f5e6d7c8b9a5f4e3d2c1b0a9f8e7d6c5b4a3f2e1d0c9b8a7"
JWT_ACCESS_TOKEN_EXPIRES = timedelta(minutes=30)
JWT_REFRESH_TOKEN_EXPIRES = timedelta(days=7)
STORE_REFRESH_TOKENS = True  # 明确标识存储刷新令牌
JWT_TOKEN_LOCATION = ['cookies', 'headers']      # 支持多位置获取
WT_COOKIE_SECURE = True                         # 仅HTTPS传输
JWT_COOKIE_CSRF_PROTECT = True                   # 启用CSRF保护
JWT_CSRF_IN_COOKIES = True                       # CSRF令牌存储在cookie中
JWT_ACCESS_CSRF_HEADER_NAME = 'X-CSRF-TOKEN'     # CSRF头名称
JWT_IDENTITY_CLAIM ='sub'  # 确保设置正确

class DatabaseConfig:
    CONNECTION_CONFIG = {
        "host": "localhost",
        "user": "root",
        "password": "19567",
        "database": "handwriting_system",
        'time_zone': '+8:00',
        "auth_plugin": "mysql_native_password",
        "charset": "utf8mb4",
        "connect_timeout": 15
    }

    POOL_CONFIG = {
        "pool_name": "main_pool",
        "pool_size": 15,
        "pool_reset_session": True,
        "autocommit": True
    }
class ServerConfig:
    # 允许Nginx代理的IP
    TRUSTED_PROXIES = ['127.0.0.1', '::1']
    PREFERRED_URL_SCHEME = 'http'  # 如果启用HTTPS需改为https

# 模型权重路径配置（与数据字典和模型文件对应）
MODEL_STORAGE_PATH = os.path.abspath('models/')  # 模型存储目录
BASE_DIR = pathlib.Path(__file__).parent.parent
MODEL_DIR = BASE_DIR / "ml_models/models"  # 指向权重文件目录
MODEL_CLASS_DIR = BASE_DIR / "ml_models"    # 模型类文件目录
# 图像处理配置
CHAR_SPLIT_THRESHOLD = 15  # 字符分割阈值
BCRYPT_ROUNDS = 8  # 降低哈希轮数（默认12）