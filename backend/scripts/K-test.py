import torch
import torch.nn as nn
from torch.utils.data import DataLoader
from torchvision.datasets import MNIST
import torchvision.transforms as transforms
from torch.utils.tensorboard import SummaryWriter

import os
import glob
import re
import datetime
import numpy as np

from backend.ml_models.AlexNet import AlexNet
from backend.ml_models.GoogLeNet import GoogLeNet
from backend.ml_models.LeNet import LeNet
from backend.ml_models.ResNet import ResNet
from backend.ml_models.ResNet152 import ResNet152

# 模型类映射字典，确保名称与类对应
MODEL_CLASSES = {
    "AlexNet": AlexNet,
    "ResNet": ResNet,
    "ResNet152": ResNet152,
    "LeNet": LeNet,
    "GoogLeNet": GoogLeNet,
}


def evaluate(model, test_loader, device, criterion):
    """模型评估函数"""
    model.eval()
    total_loss = 0.0
    correct = 0
    total = 0

    with torch.inference_mode():
        for inputs, labels in test_loader:
            inputs, labels = inputs.to(device), labels.to(device)
            outputs = model(inputs)
            loss = criterion(outputs, labels)

            total_loss += loss.item() * inputs.size(0)
            _, predicted = torch.max(outputs.data, 1)
            correct += (predicted == labels).sum().item()
            total += labels.size(0)

    avg_loss = total_loss / total
    accuracy = correct / total
    return avg_loss, accuracy


def main():
    # 配置参数（硬编码）
    config = {
        "model_dir": "runs/ResNet",  # 指向训练保存的权重目录
        "results_dir": "test_results",
        "batch_size": 128,
        "model_name": "ResNet"  # 必须与MODEL_CLASSES中的键匹配
    }

    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    print(f"Using device: {device}")
    print(f"Testing model: {config['model_name']}")
    print(f"Model directory: {config['model_dir']}")

    # 验证模型类是否存在
    if config["model_name"] not in MODEL_CLASSES:
        raise ValueError(f"模型 '{config['model_name']}' 不存在，可选: {list(MODEL_CLASSES.keys())}")

    model_class = MODEL_CLASSES[config["model_name"]]

    # 确保结果目录存在
    os.makedirs(config["results_dir"], exist_ok=True)
    timestamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")

    # 创建TensorBoard writer
    log_dir = os.path.join(config["model_dir"], f"test_logs_{timestamp}")
    writer = SummaryWriter(log_dir=log_dir)
    print(f"TensorBoard logs saved to: {log_dir}")

    # 创建结果文本文件
    results_txt = os.path.join(config["results_dir"], f"{config['model_name']}_test_{timestamp}.txt")

    # 数据预处理
    test_transform = transforms.Compose([
        transforms.ToTensor(),
        transforms.Normalize((0.1307,), (0.3081,))
    ])

    test_dataset = MNIST(root="./data", train=False, download=True, transform=test_transform)
    test_loader = DataLoader(
        test_dataset,
        batch_size=config["batch_size"],
        shuffle=False,
        num_workers=min(4, os.cpu_count() - 1),
        pin_memory=True
    )

    model_files = glob.glob(os.path.join(config["model_dir"], "fold_*_best_model.pth"))
    print(f"找到 {len(model_files)} 个模型文件")

    all_results = []
    for model_path in model_files:
        # 提取fold编号
        fold_match = re.search(r"fold_(\d+)_best", model_path)
        if not fold_match:
            print(f"跳过无效文件: {model_path}")
            continue
        fold = fold_match.group(1)

        # 初始化模型（确保与训练参数一致）
        model = model_class().to(device)
        criterion = nn.CrossEntropyLoss()

        # 加载权重
        try:
            # 兼容不同PyTorch版本的加载方式
            load_kwargs = {"map_location": device}
            if hasattr(torch, 'weights_only') and torch.weights_only:
                load_kwargs["weights_only"] = True

            checkpoint = torch.load(model_path, **load_kwargs,weights_only=True)
            model.load_state_dict(checkpoint['model_state_dict'])
            print(f"成功加载模型: {os.path.basename(model_path)}")
        except Exception as e:
            print(f"加载模型 {model_path} 失败: {e}")
            continue

        # 评估
        test_loss, test_acc = evaluate(model, test_loader, device, criterion)
        print(f"Fold {fold} - 损失: {test_loss:.4f}, 准确率: {test_acc:.4f}")
        all_results.append((fold, test_loss, test_acc))

        # 记录到TensorBoard
        writer.add_scalar(f'Test/Accuracy_Fold{fold}', test_acc, int(fold))
        writer.add_scalar(f'Test/Loss_Fold{fold}', test_loss, int(fold))

        # 写入文本文件
        with open(results_txt, "a") as f:
            line = (f"[{timestamp}] 模型: {config['model_name']} | Fold: {fold} | "
                    f"测试损失: {test_loss:.4f} | 准确率: {test_acc:.4f}\n")
            f.write(line)

    # 计算平均结果
    if all_results:
        folds = [r[0] for r in all_results]
        losses = [r[1] for r in all_results]
        accuracies = [r[2] for r in all_results]

        avg_loss = np.mean(losses)
        avg_acc = np.mean(accuracies)
        std_acc = np.std(accuracies)

        print(f"\n平均结果 - 损失: {avg_loss:.4f}, 准确率: {avg_acc:.4f} ± {std_acc:.4f}")

        # 记录平均结果到TensorBoard
        writer.add_scalar('Test/Avg_Accuracy', avg_acc, 0)
        writer.add_scalar('Test/Avg_Loss', avg_loss, 0)
        writer.add_scalar('Test/Std_Accuracy', std_acc, 0)

        # 添加详细结果到TensorBoard
        for fold, loss, acc in all_results:
            writer.add_text('Test/Detailed_Results',
                            f"Fold {fold}: Loss={loss:.4f}, Acc={acc:.4f}", 0)

        # 写入文本文件
        with open(results_txt, "a") as f:
            f.write("\n" + "=" * 50 + "\n")
            f.write(f"平均值 | 损失: {avg_loss:.4f} | 准确率: {avg_acc:.4f} ± {std_acc:.4f}\n")
            f.write("=" * 50 + "\n")

            # 添加详细结果
            f.write("\n详细结果:\n")
            for fold, loss, acc in all_results:
                f.write(f"Fold {fold}: 损失={loss:.4f}, 准确率={acc:.4f}\n")

    writer.close()
    print(f"\n测试结果已保存至: {results_txt}")


if __name__ == "__main__":
    main()