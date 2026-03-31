import torch.nn as nn

class LeNet(nn.Module):
    def __init__(self, num_classes=10):
        super(LeNet, self).__init__()
        # 卷积层组
        self.conv_block = nn.Sequential(
            # C1: 卷积层 (输入通道=1, 输出通道=6, 卷积核=5x5)
            nn.Conv2d(1, 6, kernel_size=5, padding=2),  # padding=2保持28x28->28x28
            nn.ReLU(),  # 使用ReLU替代原始Tanh[4,7](@ref)
            # S2: 池化层 (降采样)
            nn.MaxPool2d(kernel_size=2, stride=2),  # 输出14x14

            # C3: 卷积层 (输入=6, 输出=16, 卷积核=5x5)
            nn.Conv2d(6, 16, kernel_size=5),
            nn.ReLU(),
            # S4: 池化层
            nn.MaxPool2d(kernel_size=2, stride=2)  # 输出5x5
        )

        # 全连接层组
        self.fc_block = nn.Sequential(
            # F5: 全连接层
            nn.Linear(16 * 5 * 5, 120),  # 输入维度400(16 * 5 * 5)
            nn.ReLU(),

            # F6: 全连接层
            nn.Linear(120, 84),
            nn.ReLU(),

            # 输出层
            nn.Linear(84, num_classes)
        )

    def forward(self, x):
        # 卷积层组前向传播
        x = self.conv_block(x)

        # 展平特征图 (保留batch维度)
        x = x.view(x.size(0), -1)  # 输出形状: [batch, 16 * 5 * 5]

        # 全连接层组前向传播
        x = self.fc_block(x)
        return x
