from torch import nn
class AlexNet(nn.Module):
    def __init__(self,num_classes=10):
        super(AlexNet, self).__init__()
        self.features = nn.Sequential(
            nn.Conv2d(1, 64, kernel_size=3, stride=1, padding=1),  # 卷积层 1

            nn.ReLU(inplace=True),
            nn.MaxPool2d(kernel_size=2, stride=2),  # 最大池化层 1
            nn.Conv2d(64, 192, kernel_size=3, stride=1, padding=1),  # 卷积层 2
            nn.ReLU(inplace=True),
            nn.MaxPool2d(kernel_size=2, stride=2),  # 最大池化层 2
            nn.Conv2d(192, 384, kernel_size=3, stride=1, padding=1),  # 卷积层 3
            nn.ReLU(inplace=True),
            nn.Conv2d(384, 256, kernel_size=3, stride=1, padding=1),  # 卷积层 4
            nn.ReLU(inplace=True),
            nn.Conv2d(256, 256, kernel_size=3, stride=1, padding=1),  # 卷积层 5
            nn.ReLU(inplace=True),
            nn.MaxPool2d(kernel_size=2, stride=2),  # 最大池化层 3
        )
        self.classifier = nn.Sequential(
            nn.Flatten(),
            nn.Dropout(0.5),
            nn.Linear(256*3*3, 512),  # 全连接层 1
            nn.ReLU(inplace=True),
            nn.Dropout(p=0.5),  # Dropout
            nn.Linear(512, 256),  # 全连接层 2
            nn.ReLU(inplace=True),
            nn.Linear(256, num_classes),  # 全连接层 3
        )
    def forward(self, x):
        x = self.features(x)
        logits = self.classifier(x)  # 明确命名输出为logits
        return logits