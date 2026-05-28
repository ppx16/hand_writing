# 手写数字识别系统 / Handwritten Digit Recognition System

大学毕业设计项目 —— 基于深度学习的多模型手写数字识别系统，支持手写输入、图片导入、多模型切换和历史记录管理。

## 功能特性

### 核心功能
- **手写输入识别**：提供绘图板，用户可直接用鼠标手写数字，实时识别
- **图片导入识别**：支持导入 PNG/JPG/JPEG 图片进行识别
- **多数字识别**：自动分割图片中的多个数字字符，逐一识别并拼接结果
- **多模型支持**：内置 5 种 CNN 模型（LeNet、AlexNet、GoogLeNet、ResNet、ResNet152），可自由切换
- **置信度展示**：每次识别附带置信度分数，直观评估结果可靠性

### 用户系统
- **注册/登录**：基于 JWT 的认证系统，支持 Access Token + Refresh Token 双令牌机制
- **自动登录**：刷新令牌有效期内自动恢复会话
- **管理员权限**：管理员可上传、删除模型权重文件

### 辅助功能
- **识别历史**：完整记录每次识别的结果、置信度、模型、图片，支持查看详情及全部概率分布
- **模型偏好**：用户可设置默认使用的模型，下次登录自动恢复
- **模型管理**：管理员可通过界面上传新模型权重、查看已注册模型

## 技术架构

```
hand_writing/
├── frontend/                 # PyQt5 桌面客户端
│   ├── app.entry.py          # 程序入口
│   ├── mainwindow.py         # 主窗口（无边框、自定义标题栏）
│   ├── api/api_client.py     # HTTP API 客户端（自动令牌刷新）
│   ├── components/
│   │   ├── drawing_board.py  # 绘图板组件（网格背景、手绘路径、图片叠加）
│   │   ├── controlpanel.py   # 控制面板（识别、清空、模型选择、历史）
│   │   └── title_bar.py      # 自定义标题栏（最小化/最大化/关闭）
│   ├── dialogs/
│   │   ├── auth_dialog.py    # 登录/注册对话框
│   │   ├── HistoryDetailDialog.py  # 历史记录详情
│   │   └── ModelManagerDialog.py   # 模型管理对话框（管理员）
│   └── styles/style.py       # 全局样式主题
├── backend/                  # Flask 后端服务
│   ├── api_server.py         # REST API 服务（Flask + JWT）
│   ├── database.py           # MySQL 连接池管理
│   ├── logger_config.py      # 日志配置
│   ├── run_waitress.py       # Waitress 生产服务器启动
│   ├── ml_models/
│   │   ├── LeNet.py          # LeNet-5 模型
│   │   ├── AlexNet.py        # AlexNet 模型
│   │   ├── GoogLeNet.py      # GoogLeNet (Inception) 模型
│   │   ├── ResNet.py         # ResNet-34 模型
│   │   ├── ResNet152.py      # ResNet-152 模型
│   │   └── model_manager.py  # 模型加载/缓存管理器
│   ├── utils/
│   │   ├── config.py         # 全局配置（JWT/数据库/模型路径）
│   │   └── image_processing.py  # 图像预处理（灰度化/二值化/字符分割）
│   └── scripts/
│       ├── train.py          # 训练脚本（支持 5 种调度器 + 混合精度）
│       ├── test.py           # 测试脚本（混淆矩阵 + TensorBoard）
│       ├── K-train.py        # K 折交叉验证训练
│       └── K-test.py         # K 折交叉验证测试
└── handwriting_system.sql    # 数据库初始化脚本
```

## 模型介绍

| 模型 | 参数量 | 特点 |
|------|--------|------|
| **LeNet-5** | ~60K | 经典浅层 CNN，2 层卷积 + 3 层全连接，适合轻量级部署 |
| **AlexNet** | ~3.7M | 更深的卷积网络，使用 ReLU 激活，含 Dropout 防过拟合 |
| **GoogLeNet** | ~6.6M | Inception 架构，多尺度卷积并行，高效利用计算资源 |
| **ResNet-34** | ~21M | 残差连接解决深层网络退化问题，识别精度高 |
| **ResNet-152** | ~60M | 极深残差网络，最高识别精度，适合服务端部署 |

所有模型均在 MNIST 数据集上训练，支持自动 GPU/CPU 推理切换。

## 环境要求

| 组件 | 版本要求 |
|------|----------|
| Python | 3.12+ |
| PyTorch | ≥2.0 (CUDA 可选) |
| MySQL | 8.0+ |
| PyQt5 | ≥5.15 |

### Python 依赖

```
torch>=2.0.0
torchvision>=0.15.0
flask>=2.3.0
flask-jwt-extended>=4.5.0
waitress>=2.1.0
mysql-connector-python>=8.0.0
bcrypt>=4.0.0
opencv-python>=4.8.0
Pillow>=10.0.0
PyQt5>=5.15.0
requests>=2.31.0
numpy>=1.24.0
tensorboard>=2.13.0
tqdm>=4.65.0
```

## 快速开始

### 1. 初始化数据库

```bash
mysql -u root -p < handwriting_system.sql
```

### 2. 配置后端

编辑 `backend/utils/config.py`，修改数据库连接信息：

```python
class DatabaseConfig:
    CONNECTION_CONFIG = {
        "host": "localhost",
        "user": "root",
        "password": "your_password",
        "database": "handwriting_system",
        ...
    }
```

### 3. 训练模型（可选，已提供预训练权重）

```bash
cd backend/scripts

# 训练 LeNet（默认）
python train.py --model lenet --epochs 50

# 训练 ResNet 并启用混合精度
python train.py --model resnet --epochs 100 --lr-scheduler cosine --amp

# 查看所有参数
python train.py --help
```

训练脚本支持的特性：
- 5 种学习率调度器（ReduceLROnPlateau / Step / Cosine / Cyclic / OneCycle）
- 自动混合精度训练（AMP）
- 早停机制（Early Stopping）+ 最佳权重恢复
- TensorBoard 可视化日志
- 训练报告 JSON 自动生成

### 4. 启动后端服务

```bash
cd backend
python run_waitress.py
```

API 服务默认运行在 `http://localhost:5000`。

### 5. 启动桌面客户端

```bash
cd frontend
python app.entry.py
```

首次使用需注册账号，管理员用户可通过数据库手动设置 `is_admin=1`。

## API 接口概览

| 方法 | 路径 | 说明 |
|------|------|------|
| POST | `/api/register` | 用户注册 |
| POST | `/api/login` | 用户登录 |
| POST | `/api/refresh` | 刷新访问令牌 |
| POST | `/api/logout` | 退出登录 |
| GET | `/api/user/current` | 获取当前用户信息 |
| POST | `/api/predict` | 提交图片进行识别 |
| GET | `/api/models` | 获取可用模型列表 |
| POST | `/api/models` | 上传新模型（管理员） |
| DELETE | `/api/models/<id>` | 删除模型（管理员） |
| GET | `/api/history` | 获取识别历史 |
| GET | `/api/history/<id>` | 获取单条历史详情 |
| GET/PUT | `/api/user/preferences` | 获取/更新用户偏好 |

## 数据库结构

- **users** — 用户表（用户名、密码哈希、邮箱、管理员标识）
- **refresh_tokens** — 刷新令牌表
- **models** — 模型注册表（名称、版本、权重路径、模块路径）
- **recognition_history** — 识别历史（结果、置信度、概率分布、模型信息）
- **recognition_images** — 识别图片存储（Base64）
- **user_preferences** — 用户偏好（默认模型等）

## 许可证

本项目为大学毕业设计作品，仅供学习和参考。
