import mysql.connector


def truncate_all_tables():
    # 数据库连接配置
    db_config = {
        'host': 'localhost',
        'user': 'your_username',
        'password': 'your_password',
        'database': 'handwriting_system'
    }

    try:
        # 建立数据库连接
        conn = mysql.connector.connect(**db_config)
        cursor = conn.cursor()

        # 禁用外键检查
        cursor.execute("SET FOREIGN_KEY_CHECKS = 0")

        # 需要清空的表列表
        tables = [
            'jwt_tokens',
            'models',
            'recognition_history',
            'recognition_images',
            'refresh_tokens',
            'user_preferences',
            'users'
        ]

        # 清空每个表
        for table in tables:
            try:
                cursor.execute(f"TRUNCATE TABLE {table}")
                print(f"表 {table} 已清空")
            except mysql.connector.Error as err:
                print(f"清空表 {table} 失败: {err}")

        # 重新启用外键检查
        cursor.execute("SET FOREIGN_KEY_CHECKS = 1")

        # 重置自增ID
        reset_tables = ['models', 'recognition_history', 'users']
        for table in reset_tables:
            cursor.execute(f"ALTER TABLE {table} AUTO_INCREMENT = 1")

        # 提交事务
        conn.commit()

    except mysql.connector.Error as err:
        print(f"数据库错误: {err}")
    finally:
        if 'conn' in locals() and conn.is_connected():
            cursor.close()
            conn.close()


if __name__ == "__main__":
    truncate_all_tables()