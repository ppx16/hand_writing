# test.py
import argparse
import os
import json
import torch
import torch.nn as nn
from torch.utils.data import DataLoader
from torch.utils.tensorboard import SummaryWriter
from torchvision import transforms, datasets
from datetime import datetime
from tqdm import tqdm

# 导入模型定义（确保与训练时使用相同的模型结构）
from backend.ml_models.AlexNet import AlexNet
from backend.ml_models.GoogLeNet import GoogLeNet
from backend.ml_models.LeNet import LeNet
from backend.ml_models.ResNet import ResNet, BasicBlock


def parse_args():
    parser = argparse.ArgumentParser(description='模型测试脚本')

    # 必要参数
    parser.add_argument('--checkpoint',default=r'.\checkpoints\AlexNet_best.pth', type=str,
                        help='训练好的模型权重路径')

    # 数据参数
    parser.add_argument('--data-dir', default='./data', type=str, help='数据集路径')
    parser.add_argument('--batch-size', default=256, type=int, help='批次大小')
    parser.add_argument('--num-workers', default=4, type=int, help='数据加载线程数')

    # 模型参数
    parser.add_argument('--model', default='alexnet', type=str,
                        choices=['resnet', 'lenet', 'alexnet', 'googlenet'],
                        help='选择模型架构 (必须与训练时一致)')
    parser.add_argument('--num-classes', default=10, type=int, help='分类类别数')

    # 日志参数
    parser.add_argument('--log-dir', default='./test_logs', type=str,
                        help='TensorBoard日志目录')
    parser.add_argument('--experiment', default='AlexNet_Test', type=str,
                        help='实验名称标识')

    # 设备设置
    parser.add_argument('--gpu', action='store_false', help='使用GPU加速')

    # 进度条
    parser.add_argument('--progress',action='store_false', help='显示测试进度条')

    return parser.parse_args()


def get_model(model_name, num_classes):
    if model_name == 'resnet':
        model = ResNet(BasicBlock, [2, 2, 2, 2], num_classes=num_classes)
    elif model_name == 'lenet':
        model = LeNet(num_classes)
    elif model_name == 'googlenet':
        model = GoogLeNet(num_classes)
    elif model_name == 'alexnet':
        model = AlexNet(num_classes)
    return model


def test(model, test_loader, device, writer):
    model.eval()
    criterion = nn.CrossEntropyLoss()
    batch_index = 0  # 添加批计数器
    test_loss = 0.0
    correct = 0
    total = 0
    all_preds = []
    all_labels = []

    # 使用tqdm进度条
    test_iter = tqdm(test_loader, desc='Testing',
                     leave=True, disable=not args.progress)

    with torch.no_grad():
        for inputs, labels in test_iter:
            inputs, labels = inputs.to(device), labels.to(device)

            outputs = model(inputs)
            loss = criterion(outputs, labels)

            test_loss += loss.item() * inputs.size(0)
            _, predicted = torch.max(outputs, 1)
            total_current = labels.size(0)
            total += total_current
            correct_current = (predicted == labels).sum().item()
            correct += correct_current

            # 收集预测结果用于TensorBoard可视化
            all_preds.append(predicted.cpu())
            all_labels.append(labels.cpu())

            # 计算当前batch的准确率
            batch_acc = 100.0 * correct_current / total_current

            # 记录每个batch的指标（关键修改点）
            writer.add_scalar('Loss/test_batch', loss.item(), batch_index)
            writer.add_scalar('Accuracy/test_batch', batch_acc, batch_index)

            # 更新批计数器
            batch_index += 1

            # 更新进度条
            if args.progress:
                test_iter.set_postfix(loss=f'{loss.item():.4f}', acc=f'{batch_acc:.2f}%')

    # 计算整体指标
    test_loss = test_loss / total
    test_acc = 100 * correct / total

    # 转换为Tensor用于TensorBoard
    all_preds = torch.cat(all_preds)
    all_labels = torch.cat(all_labels)

    # 添加混淆矩阵
    writer.add_embedding(
        mat=torch.stack([all_preds.float(), all_labels.float()], dim=1),
        metadata=[f'Pred: {p}, True: {l}' for p, l in zip(all_preds.tolist(), all_labels.tolist())],
        tag='Confusion_Matrix'
    )

    # 添加文本摘要
    summary_text = f"""
    ## 测试结果总结

    - **模型**: {args.model}
    - **数据集**: MNIST
    - **准确率**: {test_acc:.2f}%
    - **损失**: {test_loss:.4f}
    - **样本数**: {total}
    - **检查点**: {args.checkpoint}
    """
    writer.add_text('Summary', summary_text, 0)

    return test_loss, test_acc


def generate_report(args, test_loss, test_acc):
    report = {
        "experiment": args.experiment,
        "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "parameters": vars(args),
        "results": {
            "test_accuracy": test_acc,
            "test_loss": test_loss,
            "tensorboard_logs": log_path
        }
    }

    report_path = os.path.join(log_path, f'{args.experiment}_test_report.json')
    with open(report_path, 'w') as f:
        json.dump(report, f, indent=4)

    return report_path


if __name__ == '__main__':
    args = parse_args()

    # 设置设备
    device = torch.device('cuda' if args.gpu and torch.cuda.is_available() else 'cpu')
    print(f"使用设备: {device}")

    # 创建日志目录
    os.makedirs(args.log_dir, exist_ok=True)
    log_subdir = f"{args.experiment}_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
    log_path = os.path.join(args.log_dir, log_subdir)
    os.makedirs(log_path, exist_ok=True)

    # 准备TensorBoard记录器
    writer = SummaryWriter(log_path)

    # 准备数据集 (使用与训练相同的预处理)
    transform = transforms.Compose([
        transforms.ToTensor(),
        transforms.Normalize((0.1307,), (0.3081,))
    ])

    test_dataset = datasets.MNIST(
        root=args.data_dir, train=False,
        download=True, transform=transform
    )

    test_loader = DataLoader(test_dataset, batch_size=args.batch_size, shuffle=False,
                             num_workers=args.num_workers, pin_memory=True)

    # 初始化模型
    model = get_model(args.model, args.num_classes)
    model.to(device)

    # 加载训练好的权重
    checkpoint = torch.load(args.checkpoint, map_location=device, weights_only=True)
    model.load_state_dict(checkpoint)
    print(f"已加载模型权重: {args.checkpoint}")

    # 测试模型
    test_loss, test_acc = test(model, test_loader, device, writer)

    # 关闭TensorBoard写入器
    writer.close()

    # 生成测试报告
    report_path = generate_report(args, test_loss, test_acc)

    print(f"\n测试完成!")
    print(f"测试准确率: {test_acc:.2f}%")
    print(f"测试损失: {test_loss:.4f}")
    print(f"TensorBoard日志: tensorboard --logdir={log_path}")
    print(f"测试报告已保存至: {report_path}")