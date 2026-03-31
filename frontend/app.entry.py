
from frontend.mainwindow import MainWindow
import sys
import logging
from PyQt5.QtWidgets import QApplication

# 配置日志
logging.basicConfig(
    level=logging.ERROR,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[logging.FileHandler('../app_crash.log'), logging.StreamHandler()]
)

def excepthook(exc_type, exc_value, exc_traceback):
    if issubclass(exc_type, (KeyboardInterrupt, SystemExit)):
        sys.__excepthook__(exc_type, exc_value, exc_traceback)
        return
    logging.critical("致命错误", exc_info=(exc_type, exc_value, exc_traceback))
    QApplication.quit()
sys.excepthook = excepthook

if __name__ == "__main__":
    app = QApplication(sys.argv)
    window = MainWindow()
    window.show()
    sys.exit(app.exec_())