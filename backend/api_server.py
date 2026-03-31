import functools
import importlib
import inspect
import json
import os
import re
from datetime import datetime, timezone
from pathlib import Path
from sqlite3 import OperationalError, InterfaceError, IntegrityError
import bcrypt
import flask
from flask import Flask, request, jsonify, g, abort
from flask_jwt_extended import (
    JWTManager, create_access_token, jwt_required, get_jwt_identity, decode_token, create_refresh_token,
    unset_jwt_cookies
)
import mysql.connector
from mysql.connector import Error as DBError, pooling
import torch
from torch import nn

from backend.ml_models.model_manager import ModelManager
from backend.utils import config, image_processing
from backend.database import get_db  # 从新模块导入
from backend.logger_config import logger, configure_logger  # 从新模块导入

# 初始化日志
configure_logger()
app = Flask(__name__)
app.config.from_object(config)
jwt = JWTManager(app)
mysql_pool = pooling.MySQLConnectionPool(
    **config.DatabaseConfig.CONNECTION_CONFIG,
    **config.DatabaseConfig.POOL_CONFIG
)
# 修复用户查找回调
@jwt.user_lookup_loader
def user_lookup_callback(_jwt_header, jwt_data):
    identity = jwt_data["sub"]
    try:
        with get_db() as conn:
            with conn.cursor(dictionary=True) as cursor:
                cursor.execute("SELECT * FROM users WHERE user_id = %s", (identity,))
                return cursor.fetchone()
    except Exception as e:
        logger.error(f"用户查找失败: {str(e)}")
        return None
# 在JWT验证回调中添加日志
@jwt.expired_token_loader
def expired_token_callback(jwt_header, jwt_payload):
    logger.warning(f"令牌已过期: {jwt_payload}")
    return jsonify({'message': '访问令牌已过期'}), 401

@jwt.invalid_token_loader
def invalid_token_callback(error):
    logger.warning(f"无效令牌: {str(error)}")
    return jsonify({'message': '无效的访问令牌'}), 401

@jwt.unauthorized_loader
def unauthorized_callback(error):
    logger.warning(f"未授权访问: {str(error)}")
    return jsonify({'message': '缺少访问令牌'}), 401
@app.errorhandler(405)
def handle_method_not_allowed(e):
    return jsonify({
        'status': 'error',
        'message': '此接口仅支持GET请求'
    }), 405

def with_db_connection(retries=3):
    def decorator(func):
        @functools.wraps(func)  # 添加此行
        def wrapper(*args, **kwargs):
            for attempt in range(retries):
                try:
                    with get_db() as conn:
                        return func(conn, *args, **kwargs)
                except (OperationalError, InterfaceError) as e:
                    logger.warning(f"数据库操作失败（尝试{attempt+1}/{retries}）: {str(e)}")
                    if attempt == retries - 1:
                        raise flask.abort(503, description="数据库操作失败")
                except DBError as e:
                    logger.error(f"数据库错误: {str(e)}")
                    raise flask.abort(500, description="数据库服务异常")
        return wrapper
    return decorator

# 原check_connection_health函数（约第72-80行）替换为：
def check_connection_health():
    try:
        conn = mysql_pool.get_connection()
        try:
            with conn.cursor() as cursor:
                cursor.execute("SELECT 1")
                logger.info(f"连接池状态: 当前连接数={mysql_pool._cnx_queue.qsize()}, 使用中={len(mysql_pool._cnx_queue._used)}")
                return True
        finally:
            conn.close()
    except Exception as e:
        logger.critical(f"数据库健康检查失败: {str(e)}")
        return False

# 原请求生命周期管理（约第43-55行）替换为：
@app.before_request
def before_request():
    if not hasattr(g, 'db_conn') or not g.db_conn.is_connected():
        try:
            g.db_conn = mysql_pool.get_connection()
            g.db_conn.ping(reconnect=True)  # 确保连接活跃
        except Exception as e:
            logger.error(f"连接获取失败: {str(e)}")
            abort(503, description="数据库服务不可用")

@app.teardown_appcontext
def close_db(error=None):
    """确保连接正确返回连接池"""
    if hasattr(g, 'db_conn'):
        try:
            g.db_conn.close()
            logger.debug("成功释放数据库连接回池")
        except Exception as e:
            logger.error(f"释放连接失败: {str(e)}")
# 统一错误处理
@app.errorhandler(400)
@app.errorhandler(401)
@app.errorhandler(500)
def handle_error(e):
    response = {
        'status': 'error',
        'message': str(e.description if hasattr(e, 'description') else e)
    }
    return jsonify(response), e.code

@app.errorhandler(Exception)
def handle_unexpected_error(error):
    logger.exception("未处理的异常")
    response = {
        'status': 'error',
        'message': '发生意外的服务器错误'
    }
    return jsonify(response), 500


@app.route('/api/user/current', methods=['GET'])
@jwt_required()
def get_current_user():
    user_id = get_jwt_identity()

    try:
        with get_db() as conn:
            with conn.cursor(dictionary=True) as cursor:
                cursor.execute("""
                    SELECT user_id, username, email, is_admin 
                    FROM users 
                    WHERE user_id = %s
                """, (user_id,))
                user = cursor.fetchone()

                if not user:
                    return jsonify({'message': '用户不存在'}), 404

                return jsonify({
                    'user_id': user['user_id'],
                    'username': user['username'],
                    'email': user['email'],
                    'is_admin': user['is_admin']
                }), 200
    except Exception as e:
        logger.error(f"获取用户信息失败: {str(e)}")
        return jsonify({'message': '服务器错误'}), 500

# 用户注册接口
@app.route('/api/register', methods=['POST'])
def register():
    data = request.get_json()
    required_fields = ['username', 'password', 'email']
    if not re.match(r'^[\w\.-]+@[\w\.-]+\.\w+$', data.get('email', '')):
        return jsonify({'message': '无效的邮箱格式'}), 400
    if not all(field in data for field in required_fields):
        return jsonify({'message': '缺少必填字段'}), 400
    if len(data['password']) < 6:
        return jsonify({'message': '密码至少6位'}), 400

    try:
        with get_db() as conn:
            with conn.cursor(dictionary=True) as cursor:
                # 检查用户名是否已存在
                cursor.execute("SELECT user_id FROM users WHERE username = %s", (data['username'],))
                if cursor.fetchone():
                    return jsonify({'message': '用户名已存在'}), 400

                # 插入用户数据
                hashed_pw = bcrypt.hashpw(
                    data['password'].encode(),
                    bcrypt.gensalt(rounds=config.BCRYPT_ROUNDS)
                ).decode('utf-8')
                cursor.execute("""
                    INSERT INTO users (username, password_hash, email,is_admin)
                    VALUES (%s, %s, %s,0)
                """, (data['username'], hashed_pw, data['email']))
                user_id = cursor.lastrowid

                # 尝试获取任意可用模型作为默认
                cursor.execute("SELECT model_id FROM models LIMIT 1")
                default_model = cursor.fetchone()
                # 插入偏好记录（如果存在模型）
                if default_model:
                    cursor.execute("""
                        INSERT INTO user_preferences (user_id, preference_key, preference_value)
                        VALUES (%s, 'default_model', %s)
                    """, (user_id, str(default_model['model_id'])))
                else:
                    # 无模型时跳过偏好设置或插入空值（需调整数据库约束）
                    # 此处假设允许preference_value为空
                    cursor.execute("""
                        INSERT INTO user_preferences (user_id, preference_key, preference_value)
                        VALUES (%s, 'default_model', NULL)
                    """, (user_id,))

                # 生成JWT Token和Refresh Token
                access_token = create_access_token(identity=str(user_id))
                refresh_token = create_refresh_token(identity=str(user_id))
                decoded_refresh_token = decode_token(refresh_token)
                refresh_expires_at = datetime.fromtimestamp(decoded_refresh_token['exp'])

                # 插入Refresh Token到refresh_tokens表
                cursor.execute("""
                     INSERT INTO refresh_tokens (user_id, refresh_token, expires_at)
                     VALUES (%s, %s, %s)
                 """, (user_id, decoded_refresh_token['jti'], refresh_expires_at))  # 存储jti而不是完整令牌
                conn.commit()

                return jsonify({
                    'user_id': user_id,
                    'username': data['username'],
                    'is_admin': 0,
                    'access_token': access_token,
                    'refresh_token': refresh_token,
                    'refresh_token_expires': refresh_expires_at.isoformat(timespec='seconds')
                }), 200
    except DBError as e:
        conn.rollback()
        return jsonify({'message': f'数据库错误: {str(e)}'}), 500
    except Exception as e:
        logger.error(f"注册失败: {str(e)}")
        return jsonify({'message': '注册失败'}), 500

@app.route('/api/login', methods=['POST'])
def login():
    data = request.get_json()
    required_fields = ['username', 'password']
    if not all(field in data for field in required_fields):
        return jsonify({'message': '缺少用户名或密码'}), 400

    try:
        with get_db() as conn:
            with conn.cursor(dictionary=True) as cursor:
                # 查询用户信息
                cursor.execute("""
                    SELECT user_id, password_hash, is_admin 
                    FROM users 
                    WHERE LOWER(username) = LOWER(%s)
                """, (data['username'],))
                user = cursor.fetchone()
                if not user:
                    return jsonify({'message': '用户名不存在'}), 401

                # 验证密码
                stored_hash = user['password_hash'].encode('utf-8')
                input_password = data['password'].encode('utf-8')
                if not bcrypt.checkpw(input_password, stored_hash):
                    return jsonify({'message': '密码错误'}), 401

                # 1. 彻底删除该用户所有旧刷新令牌
                cursor.execute("DELETE FROM refresh_tokens WHERE user_id = %s", (user['user_id'],))
                deleted_rows = cursor.rowcount
                logger.info(f"删除了 {deleted_rows} 条旧刷新令牌记录")
                # 2. 生成新的访问令牌和刷新令牌
                access_token = create_access_token(identity=str(user['user_id']))
                refresh_token = create_refresh_token(identity=str(user['user_id']))
                refresh_expires_at = datetime.now(timezone.utc) + app.config['JWT_REFRESH_TOKEN_EXPIRES']
                decoded_refresh = decode_token(refresh_token)
                jti = decoded_refresh['jti']

                # 3. 插入新的刷新令牌
                cursor.execute("""
                    INSERT INTO refresh_tokens 
                    (user_id, refresh_token, expires_at) 
                    VALUES (%s, %s, %s)
                """, (user['user_id'], jti, refresh_expires_at))

                conn.commit()  # 确保事务提交
                return jsonify({
                    'user_id': user['user_id'],
                    'username': data['username'],
                    'is_admin': user['is_admin'],
                    'access_token': access_token,
                    'refresh_token': refresh_token,
                    # 确保返回标准ISO8601格式，带时区
                    'refresh_token_expires': refresh_expires_at.isoformat(timespec='seconds')
                }), 200
    except DBError as e:
        conn.rollback()
        return jsonify({'message': f'数据库错误: {str(e)}'}), 500
    except Exception as e:
        logger.error(f"登录失败: {str(e)}")
        return jsonify({'message': '登录失败'}), 500


@app.route('/api/refresh', methods=['POST'])
def refresh():
    try:
        refresh_token = request.json.get('refresh_token')
        if not refresh_token:
            abort(400, description="Missing refresh token")

        # 解码获取jti
        decoded_token = decode_token(refresh_token)
        jti = decoded_token['jti']
        user_id = decoded_token['sub']

        # 生成新令牌
        access_token = create_access_token(identity=user_id)
        new_refresh_token = create_refresh_token(identity=user_id)
        new_decoded = decode_token(new_refresh_token)
        new_jti = new_decoded['jti']
        new_exp = new_decoded['exp']

        # 更新数据库（替换旧jti）
        with get_db() as conn:
            cursor = conn.cursor()
            cursor.execute("DELETE FROM refresh_tokens WHERE user_id = %s AND refresh_token = %s",
                           (user_id, jti))
            cursor.execute("INSERT INTO refresh_tokens (user_id, refresh_token, expires_at) VALUES (%s, %s, %s)",
                           (user_id, new_jti, datetime.fromtimestamp(new_exp)))
            conn.commit()

        return jsonify({
            'access_token': access_token,
            'refresh_token': new_refresh_token,
            'refresh_token_expires': datetime.fromtimestamp(new_exp).isoformat()
        }), 200

    except Exception as e:
        logger.error(f"Refresh failed: {str(e)}")
        abort(401, description="Invalid refresh token")
@app.route('/api/logout', methods=['POST'])
@jwt_required()
def logout():
    user_id = get_jwt_identity()
    try:
        user_id_int = int(user_id)
        with get_db() as conn:
            cursor = conn.cursor()
            # 清除该用户的所有刷新令牌
            cursor.execute("DELETE FROM refresh_tokens WHERE user_id = %s", (user_id_int,))
            conn.commit()
        logger.info(f"已删除用户 {user_id} 的所有刷新令牌")
        response = jsonify({'message': '成功退出登录，请重新登录'}), 200
        unset_jwt_cookies(response)
        return response
    except Exception as e:
        logger.error(f"登出失败: {str(e)}")
        return jsonify({'message': '登出失败，请稍后重试'}), 500

@app.route('/api/models/available_modules', methods=['GET'])
@jwt_required()
def get_available_modules():
    """获取可用模型模块列表"""
    if not current_user_is_admin(get_jwt_identity()):
        return jsonify({'message': '需要管理员权限'}), 403

    try:
        # 使用正确的路径：backend/scripts/ml_models
        project_root = Path(__file__).resolve().parent.parent
        modules_dir = project_root / "backend" /  "ml_models"

        # 确保目录存在
        if not modules_dir.exists():
            logger.error(f"模型模块目录不存在: {str(modules_dir)}")
            return jsonify({
                'message': '模型模块目录未找到',
                'expected_path': str(modules_dir)
            }), 500

        # 扫描目录获取可用模块
        module_files = []
        for f in os.listdir(modules_dir):
            if f.endswith('.py') and f != '__init__.py':
                # 我们只需要文件名（不带扩展名）作为模块名
                module_name = f.replace('.py', '')
                module_files.append(module_name)

        logger.info(f"扫描到 {len(module_files)} 个可用模块: {module_files}")
        return jsonify({'modules': module_files}), 200
    except Exception as e:
        logger.error(f"获取模块列表失败: {str(e)}", exc_info=True)
        return jsonify({'message': '获取模块列表失败'}), 500
# 预测接口（核心功能）
@app.route('/api/predict', methods=['POST'])
@jwt_required()
def predict():
    #参数检验
    data = request.get_json()

    if not all(key in data for key in ['image', 'model']):
        return jsonify({'message': '缺少image或model参数'}), 400

    user_id = get_jwt_identity()
    try:
        user_id = int(user_id)
    except ValueError:
        return jsonify({'message': '用户ID格式错误'}), 400

    try:
        # 解析模型标识
        model_full = data['model']
        if '@' not in model_full:
            logger.error(f"无效的模型格式: {model_full}")
            abort(400, description="模型格式应为名称@版本")
        model_name, version = model_full.split('@', 1)

        # 查询模型ID确保存在
        with g.db_conn.cursor(dictionary=True) as cursor:
            cursor.execute("""
                SELECT model_id FROM models 
                WHERE name = %s AND version = %s
            """, (model_name, version))
            model_info = cursor.fetchone()
            # 添加以下行确保结果集被处理
            cursor.fetchall()  # 显式消费所有结果

            if not model_info:
                return jsonify({'message': '指定模型不存在'}), 400

        try:
            model = ModelManager.get_model(model_name, version)
        except Exception as e:
            logger.error(f"模型加载失败: {str(e)}", exc_info=True)
            return jsonify({'message': f'模型加载失败: {str(e)}'}), 500

        # 处理图像
        char_tensors = image_processing.process_and_split(data['image'])

        results = []
        with torch.no_grad():
            for tensor in char_tensors:
                # 增加维度处理单个字符（假设输入是单字符）
                if tensor.dim() == 3:
                    tensor = tensor.unsqueeze(0)  # 添加batch维度
                output = model(tensor.to(config.DEVICE))  # 使用config.DEVICE
                probabilities = torch.nn.functional.softmax(output, dim=1)
                max_prob, pred_class = torch.max(probabilities, dim=1)
                results.append({
                    'character': str(pred_class.item()),
                    'confidence': round(max_prob.item() * 100, 2)  # 关键修改：乘以100
                })
        # 生成结果字符串和置信度列表
        result_str = ''.join([item['character'] for item in results])
        # 保存识别历史
        # 在预测结果处理部分计算平均置信度
        confidences = [item['confidence'] for item in results]
        average_confidence = sum(confidences) / len(confidences) if confidences else 0.0
        with g.db_conn.cursor() as cursor:
            cursor.execute("""
                       INSERT INTO recognition_history 
                       (user_id, result, confidence, confidences, model_name, model_version)
                       VALUES (%s, %s, %s, %s, %s, %s)
                   """, (
                user_id,
                result_str,
                round(average_confidence, 2),
                json.dumps(confidences),
                model_name,
                version
            ))
            recognition_id = cursor.lastrowid
            # 插入图片数据到recognition_images表
            cursor.execute("""
                       INSERT INTO recognition_images (recognition_id, image_data)
                       VALUES (%s, %s)
                   """, (recognition_id, data['image']))
            # 添加以下行确保结果集被处理
            cursor.fetchall()  # 显式消费所有结果
            return jsonify({
                'prediction': result_str,
                'confidence': average_confidence,
                'history_id': recognition_id  # 新增字段
            }), 200
        logger.debug(f"模型原始输出logits: {output}")
        probabilities = torch.nn.functional.softmax(output, dim=1)
        logger.debug(f"Softmax后概率: {probabilities}")
        max_prob, pred_class = torch.max(probabilities, dim=1)
        logger.debug(f"最大概率值: {max_prob.item()}")
    except mysql.connector.Error as e:
        logger.error(f"数据库操作失败: {str(e)}")
        return jsonify({'message': '数据库操作失败，请重试'}), 500
    except Exception as e:
        logger.error(f"预测失败: {str(e)}", exc_info=True)
        return jsonify({'message': f'预测失败: {str(e)}'}), 500


@app.route('/api/user/preferences', methods=['GET'])
@jwt_required()
@with_db_connection()
def get_preference(conn):
    current_user_id = get_jwt_identity()
    key = request.args.get('key', 'default_model')

    try:
        with conn.cursor(dictionary=True) as cursor:
            cursor.execute("""
                SELECT preference_value 
                FROM user_preferences 
                WHERE user_id = %s AND preference_key = %s
            """, (current_user_id, key))
            pref = cursor.fetchone()
            return jsonify({'value': pref['preference_value'] if pref else None}), 200
    except DBError as e:
        logger.error(f"获取偏好失败: {str(e)}")
        return jsonify({'message': '数据库错误'}), 500
@app.route('/api/user/preferences', methods=['PUT'])
@jwt_required()
@with_db_connection()
def update_user_preference(conn):
    data = request.get_json()
    key = data.get('key')
    value = data.get('value')
    user_id = get_jwt_identity()

    if not key or value is None:
        return jsonify({'message': 'Missing required fields'}), 400

    # 特别处理default_model验证
    if key == 'default_model':
        if '@' not in value:
            return jsonify({'message': 'Invalid model format, should be name@version'}), 400

        model_name, version = value.split('@', 1)

        # 验证模型是否存在
        try:
            with conn.cursor(dictionary=True) as cursor:
                cursor.execute(
                    "SELECT model_id FROM models WHERE name = %s AND version = %s",
                    (model_name, version)
                )
                if not cursor.fetchone():
                    return jsonify({'message': 'Specified model does not exist'}), 400
        except DBError as e:
            return jsonify({'message': f'Database error: {str(e)}'}), 500

    # 更新数据库
    try:
        with conn.cursor() as cursor:
            cursor.execute("""
                   INSERT INTO user_preferences 
                   (user_id, preference_key, preference_value)
                   VALUES (%s, %s, %s)
                   ON DUPLICATE KEY UPDATE preference_value = %s
               """, (user_id, key, value, value))
        conn.commit()
        return jsonify({'message': 'Preference updated'}), 200
    except DBError as e:
        conn.rollback()
        return jsonify({'message': f'Database error: {str(e)}'}), 500


@app.route('/api/history', methods=['GET'])
@jwt_required()
def get_history():
    user_id = get_jwt_identity()
    page = request.args.get('page', 1, type=int)
    per_page = request.args.get('per_page', 5, type=int)

    try:
        with get_db() as conn:
            cursor = conn.cursor(dictionary=True)
            # 查询总记录数
            cursor.execute("""
                SELECT COUNT(*) as total 
                FROM recognition_history 
                WHERE user_id = %s
            """, (user_id,))
            total = cursor.fetchone()['total']

            # 分页查询历史记录并关联图片数据
            cursor.execute("""
                SELECT rh.*, ri.image_data 
                FROM recognition_history rh
                LEFT JOIN recognition_images ri ON rh.recognition_id = ri.recognition_id
                WHERE rh.user_id = %s
                ORDER BY rh.recognition_time DESC
                LIMIT %s OFFSET %s
            """, (user_id, per_page, (page-1)*per_page))
            history = cursor.fetchall()

            return jsonify({
                'data': history,
                'pagination': {
                    'total': total,
                    'page': page,
                    'per_page': per_page,
                    'total_pages': (total + per_page -1) // per_page
                }
            }), 200
    except Exception as e:
        logger.error(f"获取历史失败: {str(e)}")
        return jsonify({'message': '获取历史失败'}), 500
# 修改 /api/history/all 接口支持分页
# 获取单条历史详情（供双击查看）
@app.route('/api/history/<int:history_id>', methods=['GET'])
@jwt_required()
@with_db_connection()
def get_history_detail(conn, history_id):
    try:
        user_id = get_jwt_identity()
        with conn.cursor(dictionary=True) as cursor:
            cursor.execute("""
                SELECT h.*, i.image_data 
                FROM recognition_history h
                LEFT JOIN recognition_images i ON h.recognition_id = i.recognition_id
                WHERE h.recognition_id = %s AND h.user_id = %s
            """, (history_id, user_id))
            record = cursor.fetchone()

            if not record:
                return jsonify({'message': '历史记录不存在或无权访问'}), 404

            # 处理图片数据
            image_data = record.get('image_data')
            if image_data:
                record['image_data'] = f"data:image/png;base64,{image_data}"
            else:
                record['image_data'] = None

            # 格式化时间
            record['recognition_time'] = record['recognition_time'].isoformat()

            return jsonify(record), 200

    except DBError as e:
        logger.error(f"数据库错误: {str(e)}")
        return jsonify({'message': '数据库错误'}), 500
    except Exception as e:
        logger.error(f"获取详情失败: {str(e)}", exc_info=True)
        return jsonify({'message': '服务器内部错误'}), 500
@app.errorhandler(401)
def unauthorized(e):
    return jsonify({'message': '用户名或密码错误'}), 401  # 与前端解析一致
# 在JWT配置部分添加以下回调
@jwt.user_identity_loader
def user_identity_lookup(user):
    return str(user)  # 确保返回字符串类型
@jwt.user_lookup_loader
def user_lookup_callback(_jwt_header, jwt_data):
    identity = jwt_data["sub"]  # 从sub字段获取用户标识
    with get_db() as conn:
        cursor = conn.cursor(dictionary=True)
        cursor.execute("SELECT * FROM users WHERE user_id = %s", (identity,))
        return cursor.fetchone()

# 模型管理接口
def current_user_is_admin(user_id):
    """检查当前用户是否为管理员"""
    try:
        with get_db() as conn:
            with conn.cursor(dictionary=True) as cursor:
                cursor.execute("SELECT is_admin FROM users WHERE user_id = %s", (user_id,))
                user = cursor.fetchone()
                return user and user['is_admin'] == 1
    except DBError as e:
        logger.error(f"检查管理员权限失败: {str(e)}")
        return False


@app.route('/api/models', methods=['GET'])
@jwt_required()
@with_db_connection()
def get_models_list(conn):
    """获取所有注册的模型列表"""
    try:
        with conn.cursor(dictionary=True) as cursor:
            cursor.execute("""
                SELECT model_id, name, version, module_path, file_path, created_at 
                FROM models
            """)
            models = cursor.fetchall()
            return jsonify([{
                'id': m['model_id'],
                'name': m['name'],
                'version': m['version'],
                'module_path': m['module_path'],  # 确保字段名与数据库一致
                'file_path': m['file_path']
            } for m in models]), 200
    except DBError as e:
        logger.error(f"获取模型列表失败: {str(e)}")
        return jsonify({'message': '数据库错误'}), 500


@app.route('/api/models', methods=['POST'])
@jwt_required()
def upload_new_model():
    # 权限验证
    current_user_id = get_jwt_identity()
    if not current_user_is_admin(current_user_id):
        abort(403, description="需要管理员权限")

    # 参数验证
    if 'model_file' not in request.files:
        return jsonify({'message': '未上传模型文件'}), 400

    file = request.files['model_file']
    name = request.form.get('name')
    version = request.form.get('version')
    module_path = request.form.get('module_path')

    # 文件保存路径
    try:
        os.makedirs(config.MODEL_DIR, exist_ok=True)
        safe_name = re.sub(r'[^\w\-]', '_', name)
        file_name = f"{safe_name}__v{version}.pth"
        file_path = os.path.join(config.MODEL_DIR, file_name)
        file.save(file_path)
    except Exception as e:
        logger.error(f"文件保存失败: {str(e)}")
        return jsonify({'message': '文件保存失败'}), 500

    # 数据库操作
    try:
        with get_db() as conn:
            with conn.cursor() as cursor:
                cursor.execute("""
                    INSERT INTO models 
                    (name, version, module_path, file_path, user_id)
                    VALUES (%s, %s, %s, %s, %s)
                """, (name, version, module_path, file_name, current_user_id))
                conn.commit()
            return jsonify({'message': '模型注册成功'}), 201
    except IntegrityError:
        return jsonify({'message': '模型名称或版本已存在'}), 409
    except Exception as e:
        logger.error(f"数据库错误: {str(e)}")
        return jsonify({'message': '数据库操作失败'}), 500

@app.route('/api/models/<int:model_id>', methods=['DELETE'])
@jwt_required()
def delete_existing_model(model_id):
    """删除指定模型"""
    current_user_id = get_jwt_identity()
    if not current_user_is_admin(current_user_id):
        abort(403, description="需要管理员权限")

    try:
        with get_db() as conn:
            with conn.cursor(dictionary=True) as cursor:
                # 获取模型文件路径
                cursor.execute("""
                    SELECT file_path, user_id 
                    FROM models 
                    WHERE model_id = %s
                """, (model_id,))
                model = cursor.fetchone()

                if not model:
                    abort(404, description="模型不存在")

                if model['user_id'] != int(current_user_id):
                    abort(403, description="无权删除此模型")

                # 删除数据库记录
                cursor.execute("""
                    DELETE FROM models 
                    WHERE model_id = %s
                """, (model_id,))
                conn.commit()

                # 删除物理文件
                if model['file_path']:
                    file_path = os.path.join(config.MODEL_DIR, model['file_path'])
                    try:
                        if os.path.exists(file_path):
                            os.remove(file_path)
                            logger.info(f"已删除模型文件: {file_path}")
                    except Exception as e:
                        logger.error(f"删除模型文件失败: {str(e)}")

        return jsonify({"message": "模型删除成功"}), 200
    except Exception as e:
        logger.error(f"删除失败: {str(e)}")
        return jsonify({'message': '删除操作失败'}), 500


@app.route('/api/models/module_classes', methods=['GET'])
@jwt_required()
def get_module_classes():
    """获取指定模块中的模型类列表"""
    module_name = request.args.get('module_name')
    if not module_name:
        return jsonify({'message': '缺少模块名称参数'}), 400

    try:
        # 动态加载模块
        module_path = f"backend.ml_models.{module_name}"
        module = importlib.import_module(module_path)

        # 获取所有模型类（继承自nn.Module）
        model_classes = []
        for name, obj in inspect.getmembers(module):
            if inspect.isclass(obj) and issubclass(obj, nn.Module) and obj != nn.Module:
                model_classes.append(name)

        return jsonify({'classes': model_classes}), 200

    except ImportError:
        return jsonify({'message': '模块未找到'}), 404
    except Exception as e:
        logger.error(f"获取模型类失败: {str(e)}")
        return jsonify({'message': '获取模型类失败'}), 500
# 添加根路由处理
@app.route('/')
def index():
    return "Handwriting Recognition API is running."

# 添加favicon.ico处理
@app.route('/favicon.ico')
def favicon():
    return '', 204  # 返回空响应

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5000, debug=True, threaded=False)
