from datetime import datetime, timezone, timedelta
from PyQt5.QtCore import QSettings


def set_token_expiration_to_past():
    """将令牌过期时间设置为过去"""
    settings = QSettings("MyCompany", "HandwritingApp")

    # 获取当前时间并减去1小时
    past_time = datetime.now(timezone.utc) - timedelta(hours=1)

    # 更新过期时间
    settings.setValue("auth/refresh_token_expires", past_time.isoformat())
    settings.sync()

    print(f"已将令牌过期时间设置为: {past_time.isoformat()}")


if __name__ == "__main__":
    set_token_expiration_to_past()