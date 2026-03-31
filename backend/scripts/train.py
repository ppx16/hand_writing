import argparse
import os
import json
import torch
import torch.nn as nn
from torch import amp
from torch.utils.data import DataLoader, random_split
from torch.utils.tensorboard import SummaryWriter
from torch.optim import Adam, SGD, lr_scheduler
from torchvision import transforms, datasets
import time
from datetime import datetime
from tqdm import tqdm
import numpy as np

from backend.ml_models.AlexNet import AlexNet
from backend.ml_models.GoogLeNet import GoogLeNet
from backend.ml_models.LeNet import LeNet
from backend.ml_models.ResNet import ResNet, BasicBlock


# 参数解析
def parse_args():
    parser = argparse.ArgumentParser(description='PyTorch训练脚本')

    # 数据参数
    parser.add_argument('--data-dir', default='./data', type=str, help='数据集路径')
    parser.add_argument('--batch-size', default=256, type=int, help='批次大小')
    parser.add_argument('--num-workers', default=4, type=int, help='数据加载线程数')

    # 模型参数
    parser.add_argument('--model', default='lenet', type=str,
                        choices=['resnet', 'lenet', 'alexnet', 'googlenet'], help='选择模型架构')
    parser.add_argument('--num-classes', default=10, type=int, help='分类类别数')

    # 训练参数
    parser.add_argument('--epochs', default=50, type=int, help='训练轮数')
    parser.add_argument('--lr', default=0.001, type=float, help='学习率')
    parser.add_argument('--optimizer', default='adam', choices=['adam', 'sgd'], help='优化器')
    parser.add_argument('--momentum', default=0.9, type=float, help='SGD动量')
    parser.add_argument('--weight-decay', default=1e-4, type=float, help='权重衰减')

    # 早停参数
    parser.add_argument('--patience', default=5, type=int, help='早停耐心值（多少个epoch没有提升则停止）')
    parser.add_argument('--min-delta', default=0.001, type=float, help='被视为提升的最小变化量')
    parser.add_argument('--restore-best-weights', action='store_true', help='早停时恢复最佳权重')

    # 日志和保存
    parser.add_argument('--log-dir', default='./logs', type=str, help='TensorBoard日志目录')
    parser.add_argument('--save-dir', default='./checkpoints', type=str, help='模型保存目录')
    parser.add_argument('--experiment', default='LeNet', type=str, help='实验名称标识')

    # 设备设置
    parser.add_argument('--gpu', action='store_false', help='默认使用GPU加速')

    # 添加学习率调度器参数
    parser.add_argument('--lr-scheduler', default='plateau',
                        choices=['plateau', 'step', 'cosine', 'cyclic', 'onecycle', 'none'],
                        help='学习率调度器类型')
    parser.add_argument('--lr-step-size', default=10, type=int, help='StepLR的步长大小(epoch)')
    parser.add_argument('--lr-gamma', default=0.1, type=float, help='学习率衰减因子')
    parser.add_argument('--lr-patience', default=3, type=int, help='ReduceLROnPlateau的耐心值')
    parser.add_argument('--lr-min', default=1e-5, type=float, help='最小学习率')
    parser.add_argument('--lr-max', default=0.01, type=float, help='最大学习率(用于cyclic/onecycle)')
    parser.add_argument('--lr-cycle-steps', default=1000, type=int, help='周期步数(用于cyclic)')

    # 添加混合精度训练参数
    parser.add_argument('--amp', action='store_false', help='默认启用混合精度训练')

    # 添加进度条显示参数
    parser.add_argument('--progress', action='store_false', help='默认显示训练进度条')

    return parser.parse_args()


# 模型选择器
def get_model(model_name, num_classes):
    # 简化模型实现
    if model_name == 'resnet':
        model = ResNet(BasicBlock, [2, 2, 2, 2], num_classes=num_classes)
    elif model_name == 'lenet':
        model = LeNet(num_classes)
    elif model_name == 'googlenet':
        model = GoogLeNet(num_classes)
    elif model_name == 'alexnet':
        model = AlexNet(num_classes)
    return model


# 训练函数 - 添加混合精度训练和学习率调度器
def train(model, train_loader, val_loader, args, writer):
    device = torch.device('cuda' if args.gpu and torch.cuda.is_available() else 'cpu')
    model = model.to(device)

    # 初始化混合精度训练的GradScaler
    scaler = amp.GradScaler(enabled=args.amp and device.type == 'cuda')

    # 损失函数和优化器
    criterion = nn.CrossEntropyLoss()
    if args.optimizer == 'adam':
        optimizer = Adam(model.parameters(), lr=args.lr, weight_decay=args.weight_decay)
    else:
        optimizer = SGD(model.parameters(), lr=args.lr, momentum=args.momentum,
                        weight_decay=args.weight_decay)

    # 初始化学习率调度器
    schedulers = {
        'plateau': lr_scheduler.ReduceLROnPlateau(
            optimizer, mode='max', factor=args.lr_gamma, patience=args.lr_patience, min_lr=args.lr_min
        ),
        'step': lr_scheduler.StepLR(
            optimizer, step_size=args.lr_step_size, gamma=args.lr_gamma
        ),
        'cosine': lr_scheduler.CosineAnnealingLR(
            optimizer, T_max=args.epochs, eta_min=args.lr_min
        ),
        'cyclic': lr_scheduler.CyclicLR(
            optimizer, base_lr=args.lr_min, max_lr=args.lr_max,
            step_size_up=args.lr_cycle_steps // 2,
            step_size_down=args.lr_cycle_steps // 2,
            mode='triangular2'
        ),
        'onecycle': lr_scheduler.OneCycleLR(
            optimizer, max_lr=args.lr_max,
            total_steps=args.epochs * len(train_loader),
            pct_start=0.3
        )
    }

    scheduler = schedulers.get(args.lr_scheduler) if args.lr_scheduler != 'none' else None

    # 学习率历史记录
    lr_history = []

    def record_lr():
        lr = optimizer.param_groups[0]['lr']
        lr_history.append(lr)
        return lr

    best_acc = 0.0
    best_epoch = 0
    epochs_no_improve = 0
    early_stop = False
    best_model_state = None

    for epoch in range(args.epochs):
        if early_stop:
            print(f"早停触发！在epoch {epoch}停止训练")
            break

        # 训练阶段
        model.train()
        train_loss = 0.0
        train_correct = 0
        train_total = 0
        start_time = time.time()

        # 使用tqdm进度条
        train_iter = tqdm(train_loader, desc=f'Epoch {epoch + 1}/{args.epochs}',
                          leave=True, disable=not args.progress)

        for inputs, labels in train_iter:
            inputs, labels = inputs.to(device), labels.to(device)

            # 使用混合精度训练的前向传播
            with amp.autocast(device_type='cuda', enabled=args.amp and device.type == 'cuda'):
                outputs = model(inputs)
                loss = criterion(outputs, labels)

            # 使用混合精度训练的反向传播
            optimizer.zero_grad()
            scaler.scale(loss).backward()
            scaler.step(optimizer)
            scaler.update()

            # 更新OneCycleLR调度器（每个step后更新）
            if scheduler and args.lr_scheduler == 'onecycle':
                scheduler.step()

            # 计算训练准确度
            _, predicted = torch.max(outputs.data, 1)
            train_total += labels.size(0)
            train_correct += (predicted == labels).sum().item()
            train_loss += loss.item() * inputs.size(0)

            # 更新进度条
            if args.progress:
                batch_acc = 100 * (predicted == labels).sum().item() / labels.size(0)
                train_iter.set_postfix(loss=f'{loss.item():.4f}', acc=f'{batch_acc:.2f}%')

        # 计算训练指标
        train_loss = train_loss / len(train_loader.dataset)
        train_acc = 100 * train_correct / train_total
        epoch_time = time.time() - start_time

        # 验证阶段
        val_iter = tqdm(val_loader, desc='Validating', leave=True, disable=not args.progress)
        val_loss, val_acc = validate(model, val_iter, criterion, device)

        # 更新学习率调度器
        current_lr = record_lr()
        if scheduler:
            if args.lr_scheduler == 'plateau':
                scheduler.step(val_acc)  # 根据验证准确率调整学习率
            elif args.lr_scheduler not in ['cyclic', 'onecycle']:  # 这些调度器已按step更新
                scheduler.step()  # 按固定步长调整学习率

        # 记录TensorBoard指标
        writer.add_scalar('LR', current_lr, epoch)
        writer.add_scalar('Loss/train', train_loss, epoch)
        writer.add_scalar('Loss/val', val_loss, epoch)
        writer.add_scalar('Accuracy/train', train_acc, epoch)
        writer.add_scalar('Accuracy/val', val_acc, epoch)
        writer.add_scalar('Time/epoch', epoch_time, epoch)
        writer.add_scalar('EarlyStop/epochs_no_improve', epochs_no_improve, epoch)

        # 早停机制检查
        if val_acc > best_acc + args.min_delta:
            best_acc = val_acc
            best_epoch = epoch
            epochs_no_improve = 0
            # 保存最佳模型状态
            best_model_state = model.state_dict().copy()
            # 保存最佳模型
            best_model_path = os.path.join(args.save_dir, f'{args.experiment}_best.pth')
            torch.save(model.state_dict(), best_model_path)
        else:
            epochs_no_improve += 1
            if epochs_no_improve >= args.patience:
                early_stop = True
                # 如果设置了恢复最佳权重
                if args.restore_best_weights and best_model_state is not None:
                    model.load_state_dict(best_model_state)
                    print(f"已恢复第{best_epoch}轮的最佳权重")

        # 打印epoch总结
        print(f'\nEpoch [{epoch + 1}/{args.epochs}] - '
              f'Train Loss: {train_loss:.4f}, Train Acc: {train_acc:.2f}%, '
              f'Val Loss: {val_loss:.4f}, Val Acc: {val_acc:.2f}%, Time: {epoch_time:.2f}s, '
              f'Best Acc: {best_acc:.2f}% (Epoch {best_epoch + 1}), LR: {current_lr:.6f}')

        # 检查学习率变化
        if len(lr_history) > 1 and abs(lr_history[-1] - lr_history[-2]) > 1e-6:
            print(f"学习率更新: {lr_history[-2]:.6f} → {lr_history[-1]:.6f}")

    # 保存最终模型
    final_model_path = os.path.join(args.save_dir, f'{args.experiment}_final.pth')
    torch.save(model.state_dict(), final_model_path)

    return best_acc, best_epoch, early_stop, lr_history


# 验证函数
def validate(model, loader, criterion, device):
    model.eval()
    val_loss = 0.0
    correct = 0
    total = 0

    with torch.no_grad():
        for inputs, labels in loader:
            inputs, labels = inputs.to(device), labels.to(device)
            outputs = model(inputs)
            loss = criterion(outputs, labels)

            val_loss += loss.item() * inputs.size(0)
            _, predicted = torch.max(outputs, 1)
            total += labels.size(0)
            correct += (predicted == labels).sum().item()

            # 更新进度条
            if isinstance(loader, tqdm):
                batch_acc = 100 * (predicted == labels).sum().item() / labels.size(0)
                loader.set_postfix(loss=f'{loss.item():.4f}', acc=f'{batch_acc:.2f}%')

    loss = val_loss / total
    accuracy = 100 * correct / total
    return loss, accuracy


# 结果文档生成 - 添加调度器和混合精度信息
def generate_report(args, best_acc, best_epoch, log_dir, stopped_early, lr_history):
    report = {
        "experiment": args.experiment,
        "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "parameters": vars(args),
        "results": {
            "best_val_accuracy": best_acc,
            "best_epoch": best_epoch + 1,
            "stopped_early": stopped_early,
            "tensorboard_logs": log_dir
        },
        "learning_rate": {
            "history": lr_history,
            "min": min(lr_history) if lr_history else None,
            "max": max(lr_history) if lr_history else None,
            "changes": len([i for i in range(1, len(lr_history))
                            if abs(lr_history[i] - lr_history[i - 1]) > 1e-6])
        },
        "saved_models": {
            "best": f"{args.experiment}_best.pth",
            "final": f"{args.experiment}_final.pth"
        }
    }

    report_path = os.path.join(args.save_dir, f'{args.experiment}_report.json')
    with open(report_path, 'w') as f:
        json.dump(report, f, indent=4)

    return report_path


def main():
    args = parse_args()

    # 创建日志和保存目录
    os.makedirs(args.log_dir, exist_ok=True)
    os.makedirs(args.save_dir, exist_ok=True)

    # 准备TensorBoard记录器
    log_subdir = f"{args.experiment}_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
    log_path = os.path.join(args.log_dir, log_subdir)
    writer = SummaryWriter(log_path)

    # 准备数据集
    transform = transforms.Compose([
        transforms.RandomAffine(degrees=10, translate=(0.1, 0.1), scale=(0.9, 1.1)),
        transforms.ToTensor(),
        transforms.Normalize((0.1307,), (0.3081,))
    ])

    # 加载训练集和测试集
    train_dataset = datasets.MNIST(
        root=args.data_dir, train=True,
        download=True, transform=transform
    )

    test_dataset = datasets.MNIST(
        root=args.data_dir, train=False,
        download=True, transform=transform
    )

    # 分割训练集为训练和验证
    val_size = int(0.1 * len(train_dataset))
    train_size = len(train_dataset) - val_size
    train_subset, val_subset = random_split(train_dataset, [train_size, val_size])

    train_loader = DataLoader(train_subset, batch_size=args.batch_size, shuffle=True,
                              num_workers=args.num_workers, pin_memory=True)
    val_loader = DataLoader(val_subset, batch_size=args.batch_size, shuffle=False,
                            num_workers=args.num_workers, pin_memory=True)

    # 初始化模型
    model = get_model(args.model, args.num_classes)
    total_params = sum(p.numel() for p in model.parameters())
    print(f"使用模型: {args.model}, 总参数量: {total_params}")
    print(f"训练配置: LR={args.lr}, 批次={args.batch_size}, 优化器={args.optimizer}, "
          f"调度器={args.lr_scheduler}, 混合精度={args.amp}, 进度条={args.progress}")

    # 训练模型
    best_acc, best_epoch, stopped_early, lr_history = train(model, train_loader, val_loader, args, writer)

    # 关闭TensorBoard写入器
    writer.close()

    # 在测试集上评估最佳模型
    test_model = get_model(args.model, args.num_classes)
    best_model_path = os.path.join(args.save_dir, f'{args.experiment}_best.pth')
    test_model.load_state_dict(torch.load(best_model_path))
    test_model.eval()
    device = torch.device('cuda' if args.gpu and torch.cuda.is_available() else 'cpu')
    test_model.to(device)

    test_loader = DataLoader(test_dataset, batch_size=args.batch_size, shuffle=False)
    test_loss, test_acc = validate(test_model, test_loader, nn.CrossEntropyLoss(), device)

    print(f"\n测试集结果 - Loss: {test_loss:.4f}, Acc: {test_acc:.2f}%")

    # 生成结果报告
    report_path = generate_report(args, best_acc, best_epoch, log_path, stopped_early, lr_history)
    print(f"\n训练完成! 最佳验证准确率: {best_acc:.2f}% (在第{best_epoch + 1}轮)")
    print(f"TensorBoard日志: tensorboard --logdir={log_path}")
    print(f"结果报告已保存至: {report_path}")


if __name__ == '__main__':
    main()