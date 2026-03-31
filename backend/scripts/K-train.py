import torch
import torch.nn as nn
from torch.amp import GradScaler, autocast
from torch.utils.data import Dataset, DataLoader, Subset
from sklearn.model_selection import KFold
from tqdm import tqdm
from torch.utils.tensorboard import SummaryWriter
import numpy as np
import torchvision.transforms as transforms
from torchvision.datasets import MNIST
import os
from backend.ml_models.LeNet import LeNet
from backend.ml_models.GoogLeNet import GoogLeNet
from backend.ml_models.AlexNet import AlexNet
from backend.ml_models.ResNet import ResNet


class TransformSubset(Dataset):
    """自定义子集类用于应用不同transform"""

    def __init__(self, subset, transform=None):
        self.subset = subset
        self.transform = transform

    def __getitem__(self, index):
        x, y = self.subset[index]
        if self.transform:
            x = self.transform(x)
        return x, y

    def __len__(self):
        return len(self.subset)


if __name__ == '__main__':
    # 固定随机种子确保可重复性
    torch.manual_seed(42)
    np.random.seed(42)
    torch.backends.cudnn.deterministic = True
    torch.backends.cudnn.benchmark = True  # 自动寻找最优卷积算法
    num_workers = min(4, os.cpu_count() - 1)  # 根据CPU核心数动态调整
    torch.multiprocessing.set_start_method('spawn', force=True)

    # 训练配置（用户可修改区域）
    config = {
        "k_folds": 10,
        "batch_size": 256,
        "epochs": 15,
        "learning_rate": 1e-3,
        "log_dir": "runs/",
        "model_class": LeNet,  # 确保输入通道为1
        "device": torch.device("cuda" if torch.cuda.is_available() else "cpu"),
        "flush_secs": 300,  # 增加TensorBoard刷新间隔以减少IO
        "max_queue": 100  # 增加最大缓存队列
    }

    # 根据模型名称创建保存目录
    model_name = config["model_class"].__name__
    model_save_dir = os.path.join(config["log_dir"], model_name)
    os.makedirs(model_save_dir, exist_ok=True)  # 确保目录存在

    # 数据预处理（训练集包含增强，验证集仅基础转换）
    train_transform = transforms.Compose([
        transforms.RandomAffine(degrees=10, translate=(0.1, 0.1), scale=(0.9, 1.1)),
        transforms.ToTensor(),
        transforms.Normalize((0.1307,), (0.3081,))
    ])
    val_transform = transforms.Compose([
        transforms.ToTensor(),
        transforms.Normalize((0.1307,), (0.3081,))
    ])

    # 加载原始数据集（不应用transform）
    full_dataset = MNIST("./data", train=True, download=True, transform=None)

    # 初始化K折交叉验证
    kfold = KFold(n_splits=config["k_folds"], shuffle=True)
    # 初始化存储结果的列表
    fold_results = []  # 存储每折的最佳结果

    # 创建主TensorBoard writer（记录所有fold的准确率和损失）
    master_writer = SummaryWriter(
        log_dir=os.path.join(config["log_dir"], f"{model_name}_summary"),
        flush_secs=config['flush_secs'],
        max_queue=config['max_queue']
    )

    for fold, (train_ids, val_ids) in enumerate(kfold.split(np.arange(len(full_dataset)))):
        print(f"\n------ FOLD {fold + 1}/{config["k_folds"]} ------")

        # 创建fold专用TensorBoard writer
        fold_writer = SummaryWriter(
            log_dir=os.path.join(config["log_dir"], model_name, f"fold_{fold + 1}"),
            flush_secs=config['flush_secs'],
            max_queue=config['max_queue']
        )

        # 应用不同transform创建子集
        train_subset = TransformSubset(Subset(full_dataset, train_ids), train_transform)
        val_subset = TransformSubset(Subset(full_dataset, val_ids), val_transform)

        train_loader = DataLoader(
            train_subset,
            batch_size=config["batch_size"],
            shuffle=True,
            num_workers=num_workers,
            pin_memory=True,
            persistent_workers=True
        )
        val_loader = DataLoader(
            val_subset,
            batch_size=config["batch_size"],
            num_workers=num_workers,
            pin_memory=True,
            persistent_workers=True
        )

        # 模型初始化
        model = config["model_class"]().to(config["device"])
        criterion = nn.CrossEntropyLoss()
        optimizer = torch.optim.Adam(model.parameters(), lr=config["learning_rate"])
        scheduler = torch.optim.lr_scheduler.ReduceLROnPlateau(optimizer, 'max', patience=2)
        best_val_acc = 0.0
        patience = 3
        no_improve = 0
        scaler = GradScaler()

        # 用于记录每个epoch的指标
        train_acc_history = []
        train_loss_history = []
        val_acc_history = []
        val_loss_history = []

        for epoch in range(config["epochs"]):
            model.train()
            train_loss = 0.0
            train_correct = 0
            train_total = 0

            # 训练阶段（带增强）- 使用进度条
            train_pbar = tqdm(train_loader, desc=f"Epoch {epoch + 1}/{config['epochs']} Train",
                              bar_format="{l_bar}{bar:20}{r_bar}", ncols=100)
            for inputs, labels in train_pbar:
                inputs, labels = inputs.to(config["device"]), labels.to(config["device"])

                # 清空梯度
                optimizer.zero_grad()

                # 混合精度前向传播
                with autocast('cuda'):
                    outputs = model(inputs)
                    loss = criterion(outputs, labels)

                # 混合精度反向传播
                scaler.scale(loss).backward()
                scaler.step(optimizer)
                scaler.update()

                # 更新指标
                batch_loss = loss.item()
                train_loss += batch_loss * inputs.size(0)
                _, predicted = torch.max(outputs.data, 1)
                batch_correct = (predicted == labels).sum().item()
                train_correct += batch_correct
                train_total += labels.size(0)

                # 更新进度条
                train_pbar.set_postfix({
                    "loss": f"{batch_loss:.4f}",
                    "acc": f"{batch_correct / labels.size(0):.4f}"
                })

            # 计算训练准确率和损失
            train_acc = train_correct / train_total
            avg_train_loss = train_loss / train_total
            # 记录训练指标
            train_acc_history.append(train_acc)
            train_loss_history.append(avg_train_loss)
            # 验证阶段（无增强）- 使用进度条
            model.eval()
            val_loss = 0.0
            val_correct = 0
            val_pbar = tqdm(val_loader, desc=f"Epoch {epoch + 1}/{config['epochs']} Valid",
                            bar_format="{l_bar}{bar:20}{r_bar}", ncols=100)
            with torch.inference_mode():
                for inputs, labels in val_pbar:
                    inputs, labels = inputs.to(config["device"]), labels.to(config["device"])

                    with autocast('cuda'):  # 添加混合精度上下文
                        outputs = model(inputs)
                        batch_loss = criterion(outputs, labels).item()  # 注意：此处应为标量值
                    val_loss += batch_loss * inputs.size(0)  # 此计算方式正确
                    # 累计正确预测数
                    _, predicted = torch.max(outputs.data, 1)
                    batch_correct = (predicted == labels).sum().item()
                    val_correct += batch_correct

                    # 更新验证进度条
                    val_pbar.set_postfix({
                        "loss": f"{batch_loss:.4f}",
                        "acc": f"{batch_correct / labels.size(0):.4f}"
                    })

            # 计算验证准确率和损失
            val_acc = val_correct / len(val_subset)
            avg_val_loss = val_loss / len(val_subset)
            # 记录验证指标
            val_acc_history.append(val_acc)
            val_loss_history.append(avg_val_loss)
            scheduler.step(val_acc)

            # 仅记录核心指标：训练集和验证集的正确率与损失
            # Fold专用Writer记录
            fold_writer.add_scalar('Accuracy/Train', train_acc, epoch)
            fold_writer.add_scalar('Accuracy/Val', val_acc, epoch)
            fold_writer.add_scalar('Loss/Train', avg_train_loss, epoch)
            fold_writer.add_scalar('Loss/Val', avg_val_loss, epoch)

            # 记录每个epoch的训练和验证指标
            fold_writer.add_scalars('Accuracy', {
                'Train': train_acc,
                'Validation': val_acc
            }, epoch)

            fold_writer.add_scalars('Loss', {
                'Train': avg_train_loss,
                'Validation': avg_val_loss
            }, epoch)

            # 主Writer记录（便于跨fold比较）
            master_writer.add_scalar(f'Fold_{fold + 1}/Train_Acc', train_acc, epoch)
            master_writer.add_scalar(f'Fold_{fold + 1}/Val_Acc', val_acc, epoch)
            master_writer.add_scalar(f'Fold_{fold + 1}/Train_Loss', avg_train_loss, epoch)
            master_writer.add_scalar(f'Fold_{fold + 1}/Val_Loss', avg_val_loss, epoch)

            # 保存最佳模型
            if val_acc > best_val_acc:
                best_val_acc = val_acc
                best_val_loss = avg_val_loss  # 更新最佳验证损失
                model_save_path = os.path.join(model_save_dir, f"fold_{fold + 1}_best_model.pth")
                torch.save({
                    'epoch': epoch,
                    'model_state_dict': model.state_dict(),
                    'val_acc': val_acc,
                    'val_loss': avg_val_loss
                }, model_save_path)
                print(f"  🚀 New best model saved with val acc: {val_acc:.4f}")
                no_improve = 0
            else:
                no_improve += 1

            # 检查早停条件
            if no_improve >= patience:
                print(f"  ⚠️ Early stopping triggered at epoch {epoch + 1}!")
                break

        # 关闭fold writer
        fold_writer.close()
        # 保存该折的最佳结果
        fold_results.append({
            'fold': fold + 1,
            'best_val_acc': best_val_acc,
            'best_val_loss': best_val_loss,
            'train_acc_history': train_acc_history,
            'train_loss_history': train_loss_history,
            'val_acc_history': val_acc_history,
            'val_loss_history': val_loss_history
        })
        print(f"\nFold {fold + 1} completed | Best Val Acc: {best_val_acc:.4f}")

    # 关闭主writer并清理资源
    master_writer.close()
    torch.cuda.empty_cache()

    # 计算所有折的平均值和标准差
    val_accs = [result['best_val_acc'] for result in fold_results]
    val_losses = [result['best_val_loss'] for result in fold_results]

    avg_val_acc = np.mean(val_accs)
    std_val_acc = np.std(val_accs)
    avg_val_loss = np.mean(val_losses)
    std_val_loss = np.std(val_losses)

    # 打印最终结果
    print(f"\nTraining completed!")
    print(f"  Average Validation Accuracy: {avg_val_acc:.4f} ± {std_val_acc:.4f}")
    print(f"  Average Validation Loss:     {avg_val_loss:.4f} ± {std_val_loss:.4f}")

    # 保存最终结果摘要
    summary_path = os.path.join(config["log_dir"], f"{model_name}_summary.txt")
    with open(summary_path, "w") as f:
        f.write(f"Model: {model_name}\n")
        f.write(f"K-Folds: {config['k_folds']}\n")
        f.write(f"Batch Size: {config['batch_size']}\n")
        f.write(f"Epochs: {config['epochs']}\n")
        f.write(f"Learning Rate: {config['learning_rate']}\n")

        # 写入每折的详细结果
        f.write("\nFold Results:\n")
        f.write(
            "Fold | Best Val Acc | Best Val Loss | Train Acc History | Train Loss History | Val Acc History | Val Loss History\n")
        for result in fold_results:
            fold_num = result['fold']
            best_val_acc = result['best_val_acc']
            best_val_loss = result['best_val_loss']

            # 将历史记录列表转换为字符串以便存储
            train_acc_hist_str = ",".join(f"{acc:.4f}" for acc in result['train_acc_history'])
            train_loss_hist_str = ",".join(f"{loss:.4f}" for loss in result['train_loss_history'])
            val_acc_hist_str = ",".join(f"{acc:.4f}" for acc in result['val_acc_history'])
            val_loss_hist_str = ",".join(f"{loss:.4f}" for loss in result['val_loss_history'])

            f.write(
                f"{fold_num} | {best_val_acc:.4f} | {best_val_loss:.4f} | [{train_acc_hist_str}] | [{train_loss_hist_str}] | [{val_acc_hist_str}] | [{val_loss_hist_str}]\n")

        # 写入统计摘要
        f.write("\nSummary Statistics:\n")
        f.write(f"Average Validation Accuracy: {avg_val_acc:.4f} ± {std_val_acc:.4f}\n")
        f.write(f"Average Validation Loss:     {avg_val_loss:.4f} ± {std_val_loss:.4f}\n")

    print(f"\nTraining summary saved to: {summary_path}")