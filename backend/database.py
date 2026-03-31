# backend/database.py
import logging
import mysql.connector.pooling
from backend.utils import config

logger = logging.getLogger(__name__)

# 初始化连接池
mysql_pool = mysql.connector.pooling.MySQLConnectionPool(
    **config.DatabaseConfig.CONNECTION_CONFIG,
    **config.DatabaseConfig.POOL_CONFIG
)

def get_db():
    """获取数据库连接"""
    max_retries = 3
    for attempt in range(max_retries):
        try:
            conn = mysql_pool.get_connection()
            conn.ping(reconnect=True, attempts=3, delay=1)
            return conn
        except Exception as e:
            logger.warning(f"获取连接失败（尝试{attempt+1}/{max_retries}）: {str(e)}")
            if attempt == max_retries - 1:
                raise