from datetime import datetime, timezone, timedelta
import requests
import logging  # 新增导入
from PyQt5.QtCore import QSettings
from requests.adapters import HTTPAdapter
from urllib3 import Retry

from backend.database import logger


class APIClient:
    def __init__(self, base_url="http://192.168.43.31/api"):
        self.base_url = base_url.rstrip('/')
        self.access_token = None
        self.refresh_token = None
        self.refresh_token_expires = None  # 新增属性
        self.session = requests.Session()
        self.logger = logging.getLogger(__name__)
        self.load_tokens()
        # 添加重试配置
        retries = Retry(total=3, backoff_factor=1,
                       status_forcelist=[502, 503, 504])
        self.session.mount('http://', HTTPAdapter(max_retries=retries))
        self.session.mount('https://', HTTPAdapter(max_retries=retries))

    def parse_datetime_with_timezone(self, datetime_str):
        """更健壮的时间解析方法，处理带时区和不带时区的情况"""
        try:
            # 尝试解析带时区的时间
            if datetime_str.endswith('Z'):
                return datetime.fromisoformat(datetime_str[:-1] + '+00:00')
            parsed = datetime.fromisoformat(datetime_str)
            if parsed.tzinfo is None:
                parsed = parsed.replace(tzinfo=timezone.utc)
            return parsed
        except ValueError:
            # 尝试解析不带毫秒的格式
            try:
                return datetime.strptime(datetime_str, '%Y-%m-%d %H:%M:%S').replace(tzinfo=timezone.utc)
            except Exception:
                logger.error(f"无法解析时间字符串: {datetime_str}")
                return None

    def load_tokens(self):
        """加载令牌和过期时间"""
        settings = QSettings("MyCompany", "HandwritingApp")
        self.access_token = settings.value("auth/access_token")
        self.refresh_token = settings.value("auth/refresh_token")
        expires_str = settings.value("auth/refresh_token_expires")

        # 检查令牌是否完整
        if not all([self.access_token, self.refresh_token, expires_str]):
            self.clear_tokens()
            return

        try:
            self.refresh_token_expires = self.parse_datetime_with_timezone(expires_str)
            if self.refresh_token_expires is None:
                raise ValueError("时间解析失败")
        except Exception as e:
            logger.error(f"加载刷新令牌过期时间失败: {str(e)}")
            self.clear_tokens()

    def save_tokens(self, access_token, refresh_token, refresh_expires=None):
        """保存令牌和过期时间（确保时区信息）"""
        settings = QSettings("MyCompany", "HandwritingApp")
        settings.setValue("auth/access_token", access_token)
        settings.setValue("auth/refresh_token", refresh_token)

        if refresh_expires:
            if refresh_expires.tzinfo is None:
                refresh_expires = refresh_expires.replace(tzinfo=timezone.utc)
            settings.setValue("auth/refresh_token_expires", refresh_expires.isoformat())
        settings.sync()

        # 更新当前实例的令牌
        self.access_token = access_token
        self.refresh_token = refresh_token
        self.refresh_token_expires = refresh_expires

    def clear_tokens(self):
        """清除存储的令牌"""
        settings = QSettings("MyCompany", "HandwritingApp")
        settings.remove("auth/access_token")
        settings.remove("auth/refresh_token")
        settings.remove("auth/refresh_token_expires")
        settings.sync()
        self.access_token = None
        self.refresh_token = None
        self.refresh_token_expires = None

    def is_refresh_token_valid(self):
        """增强版刷新令牌有效性检查"""
        # 添加详细日志
        self.logger.debug(f"验证刷新令牌: token={self.refresh_token[:10] if self.refresh_token else 'None'}, "
                          f"expires={self.refresh_token_expires}, "
                          f"now={datetime.now(timezone.utc)}")

        if not self.refresh_token or not self.refresh_token_expires:
            self.logger.warning("刷新令牌无效: 令牌缺失或过期时间未设置")
            return False

        now = datetime.now(timezone.utc)
        # 添加10分钟缓冲期，避免时钟同步问题
        buffer = timedelta(minutes=10)
        is_valid = now < (self.refresh_token_expires - buffer)

        self.logger.debug(f"令牌有效性: {'有效' if is_valid else '已过期'}")
        return is_valid

    def refresh_access_token(self):
        """刷新访问令牌 - 关键修复"""
        if not self.refresh_token:
            self.logger.error("尝试刷新但无可用刷新令牌")
            self.clear_tokens()
            raise APIError("没有可用的刷新令牌")

        try:
            response = self.session.post(
                f"{self.base_url}/refresh",
                json={"refresh_token": self.refresh_token},
                headers={"Content-Type": "application/json"},
                timeout=5
            )

            if response.status_code != 200:
                error_msg = "刷新令牌失败，请重新登录"
                if response.status_code == 401:
                    error_msg = "刷新令牌已过期或无效，请重新登录"
                logger.error(f"刷新失败: HTTP {response.status_code}, {response.text}")
                self.clear_tokens()
                raise APIError(error_msg)

            data = response.json()
            # 保存新令牌
            self.save_tokens(
                data['access_token'],
                data['refresh_token'],
                datetime.fromisoformat(data['refresh_token_expires'])
            )

            logger.info("令牌刷新成功")
            return True
        except APIError as e:
            # 传播需要用户重新登录的错误
            raise e
        except Exception as e:
            logger.exception("刷新令牌失败，请重新登录")
            self.clear_tokens()
            raise APIError(f"刷新失败: {str(e)}，请重新登录")

    def request(self, method, endpoint, **kwargs):
        """带自动令牌刷新的请求"""
        url = f"{self.base_url}/{endpoint.lstrip('/')}"
        headers = kwargs.get('headers', {})

        # 首次添加访问令牌
        if self.access_token:
            headers['Authorization'] = f'Bearer {self.access_token}'

        # 添加令牌刷新重试机制
        for attempt in range(2):  # 最多尝试2次
            try:
                response = self.session.request(
                    method, url, headers=headers, **kwargs
                )

                # 令牌过期时尝试刷新
                if response.status_code == 401 and attempt == 0:
                    self.refresh_access_token()
                    headers['Authorization'] = f'Bearer {self.access_token}'
                    continue  # 使用新令牌重试

                return response
            except requests.RequestException as e:
                # 创建带有空response属性的APIError
                api_error = APIError(f"请求失败: {str(e)}")
                api_error.response = None
                raise api_error

    def try_auto_login(self):
        """尝试自动登录（使用刷新令牌）"""
        self.logger.info("尝试自动登录...")
        self.logger.debug(f"当前令牌状态: refresh_token_exists={bool(self.refresh_token)}, "
                          f"expires={self.refresh_token_expires}")

        if not self.is_refresh_token_valid():
            self.logger.warning("刷新令牌无效，无法自动登录")
            self.clear_tokens()
            return False

        try:
            self.logger.info("刷新令牌有效，尝试刷新访问令牌...")
            if self.refresh_access_token():
                self.logger.info("自动登录成功")
                return True
        except APIError as e:
            self.logger.error(f"自动登录失败: {str(e)}")
            self.clear_tokens()
        return False
    def login(self, username, password):
        """简化登录方法"""
        return self.post('login', json={"username": username, "password": password})

    def register(self, username, password, email):
        """简化注册方法"""
        return self.post('register', json={"username": username, "password": password, "email": email})

    def get_available_modules(self):
        """获取可用模块列表"""
        return self.get("models/available_modules")
    def post(self, endpoint, json=None, headers=None):
        if headers is None:
            headers = {}
        if self.access_token:
            headers["Authorization"] = f"Bearer {self.access_token}"
        url = f"{self.base_url}/{endpoint}"
        response = requests.post(url, json=json, headers=headers)
            # 添加令牌刷新重试机制
        for _ in range(2):
            if response.status_code != 401:
                return response
            try:
                self.refresh_access_token()
                headers["Authorization"] = f"Bearer {self.access_token}"
            except APIError:
                break
        return response

    def get(self, endpoint, params=None, headers=None):
        if headers is None:
            headers = {}
        if self.access_token:
            headers["Authorization"] = f"Bearer {self.access_token}"
        url = f"{self.base_url}/{endpoint}"
        response = requests.get(url, headers=headers, params=params)  # 添加 params 参数
        if response.status_code == 401:
            try:
                self.refresh_access_token()
                headers["Authorization"] = f"Bearer {self.access_token}"
                response = requests.get(url, headers=headers, params=params)  # 同样添加这里
            except APIError:
                pass
        return response

    def put(self, endpoint, **kwargs):
        return self.request('PUT', endpoint, **kwargs)  # 添加PUT方法

    def predict(self, data):
        """发送预测请求"""
        return self.post('predict', json=data)

    def get_user_preferences(self, key='default_model'):
        """获取用户偏好"""
        try:
            response = self.get(f"user/preferences?key={key}")
            return response.json().get('value')  # 可能返回None
        except APIError as e:
            if e.response.status_code == 404:
                return None
            raise

    def update_preference(self, key, value):
        """更新用户偏好"""
        return self.put('user/preferences', json={
            'key': key,
            'value': value
        })

    def get_history(self, page=1):
        """获取识别历史"""
        return self.get('history', params={'page': page})

    def get_models(self):
        """获取所有可用模型"""
        return self.get('models')

    def get_module_classes(self, module_name):
        """获取指定模块中的模型类列表"""
        return self.get(f"models/module_classes?module_name={module_name}")

    def upload_model(self, name, version, file_path, module_path):
        with open(file_path, 'rb') as f:
            files = {'model_file': f}
            data = {
                'name': name,
                'version': version,
                'module_path': module_path
            }
            return self.request('POST', 'models', files=files, data=data)
    def delete_model(self, model_id):
        """删除指定模型"""
        return self.request('DELETE', f'models/{model_id}')
class APIError(Exception):
    """自定义API错误类，统一处理接口请求异常"""
    def __init__(self, message: str, response: requests.Response = None):
        super().__init__(message)
        self.message = message
        self.response = response

    def __str__(self):
        """返回简洁的错误字符串"""
        return self.args[0]  # 直接使用父类存储的message（通过args[0]访问）
