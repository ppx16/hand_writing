from waitress import serve
from backend.api_server import app
import os

if __name__ == "__main__":
    # Windows特定配置
    host = os.getenv('WAITRESS_HOST', '0.0.0.0')  # Windows需要0.0.0.0
    port = int(os.getenv('WAITRESS_PORT', '5000'))

    # 减少线程数避免Windows资源问题
    threads = int(os.getenv('WAITRESS_THREADS', '1'))

    # 添加Windows兼容配置
    print(f"Starting Waitress server on {host}:{port}...")
    serve(
        app,
        host=host,
        port=port,
        threads=threads,
        # Windows需要以下特殊配置
        ident=None,  # 禁用ident
        _quiet=True,  # 减少日志输出
    )