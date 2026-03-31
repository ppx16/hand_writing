from locust import HttpUser, task, between
import random
import string
import json
import base64
import os


class HandwritingSystemUser(HttpUser):
    wait_time = between(1, 3)
    token = None
    user_id = None
    is_admin = False
    test_image_base64 = None
    available_models = []  # 存储可用的模型列表

    def on_start(self):
        """在用户开始运行时初始化测试数据"""
        self.generate_test_image()
        self.login_or_register()

        # 如果是管理员用户，获取模型列表
        if self.is_admin:
            self.get_available_models()

    def generate_random_string(self, length):
        letters = string.ascii_lowercase
        return ''.join(random.choice(letters) for i in range(length))

    def generate_test_image(self):
        """生成更真实的测试图像（32x32像素的手写数字）"""
        if not self.test_image_base64:
            # 这是一个简单的手写数字图像（32x32像素）
            self.test_image_base64 = (
                    "iVBORw0KGgoAAAANSUhEUgAAACAAAAAgCAYAAABzenr0AAAAAXNSR0IArs4c6QAAAARnQU1BAACx"
                    "jwv8YQUAAAAJcEhZcwAADsMAAA7DAcdvqGQAAAHkSURBVFhH7ZZLbtswEEWpkpIoaZq0C+gi3UQX"
                    "0UV0kS6iQJdJ0iKJbBp0EdlFNtFFdpFdZBdZRBaRRWQRWcR/x5xQimzJkZ2kDdADBpA4nDePmTci"
                    "rfVf4rLf7x/4zWYzN5vN5vT5U4jX6/XHcrn8WK1WxXq9/lytVp/FYvHBNeLw+0dYr9c3wF+v1+fb"
                    "7fZzu91+7nY7brcY57gXP/wd4mKx+AD+4XD4PB6Pn6fT6fN8Pn+ez+fP0+nE7QbjnPv4E+8QZ7PZ"
                    "B/Cvr6/Pt7e3z/f398/39zfucY1z7uPvmM1mHwB/uVw+39/fPz8+Pj4/Pz+5xzXOuY+/YzqdfgD/"
                    + "7e3t8/39/fPz85N7XOOc+/g7JpPJB/BfX18/398/Pj8+uMc1zrmPv2M8Hn8A//n5+fP9/fPz44N7"
                      "XOOc+/g7RqPRB/Cfnp4+398/Pz+4xzXOuY+/YzAYfAD/8fHx8/398/ODexzjnPv4O/r9/gfwHx4e"
                      "Pt/fPz8/uMc1zrmPv6PX630A//7+/vP9/fPzg3tc45z7+Du63e4H8O/u7j7f3z8/P7jHMc65j7+j"
                      "0+l8AP/29vbz/f3z84N7XOOc+/g72u32B/Bvbm4+398/Pz+4xzXOuY+/o9VqfQD/+vr68/398/OD"
                      "e1zjnPv4O5rN5gfwr66uPt/fPz8/uMc1zrmPv6PRaHwA/+Li4vP9/fPzg3tc45z7+DtqtdrHfD5/"
                      "AJT3+Pn5wT2ucc59/B3VavUD+JeXl5/v75+fH9zjGufcx9/xD5hMqYQZ8n7QAAAAAElFTkSuQmCC"
            )

    @task(3)
    def login_or_register(self):
        """登录或注册任务"""
        if random.random() < 0.7:  # 70%的概率尝试登录
            self.login()
        else:  # 30%的概率注册新用户
            self.register()

    def register(self):
        """用户注册"""
        username = self.generate_random_string(8)
        password = self.generate_random_string(10)
        email = f"{username}@example.com"

        data = {
            "username": username,
            "password": password,
            "email": email
        }

        with self.client.post("/api/register", json=data, catch_response=True) as response:
            if response.status_code == 201:
                self.token = response.json().get("token")
                self.user_id = response.json().get("user_id")
                self.is_admin = response.json().get("is_admin", False)
                return True
            elif response.status_code == 400 and "用户名已存在" in response.text:
                return self.login_with_credentials(username, password)
            else:
                response.failure(f"注册失败: {response.status_code} - {response.text}")
                return False

    def login(self):
        """用户登录"""
        if self.user_id and random.random() < 0.3:
            # 30%的概率使用现有用户登录
            return self.login_with_credentials(self.generate_random_string(8), self.generate_random_string(10))
        else:
            # 70%的概率创建新用户
            return self.register()

    def login_with_credentials(self, username, password):
        """使用特定凭据登录"""
        data = {"username": username, "password": password}

        with self.client.post("/api/login", json=data, catch_response=True) as response:
            if response.status_code == 200:
                self.token = response.json().get("token")
                self.user_id = response.json().get("user_id")
                self.is_admin = response.json().get("is_admin", False)

                # 如果是管理员用户，获取模型列表
                if self.is_admin:
                    self.get_available_models()
                return True
            else:
                response.failure(f"登录失败: {response.status_code} - {response.text}")
                return False

    def get_available_models(self):
        """获取可用模型列表（管理员功能）"""
        if not self.token or not self.is_admin:
            return

        headers = {"Authorization": f"Bearer {self.token}"}

        with self.client.get("/api/models", headers=headers, catch_response=True) as response:
            if response.status_code == 200:
                self.available_models = response.json()
                return True
            else:
                response.failure(f"获取模型列表失败: {response.status_code} - {response.text}")
                return False

    @task(8)
    def make_prediction(self):
        """手写识别预测（核心功能）"""
        if not self.token or not self.user_id:
            self.login_or_register()
            if not self.token:
                return

        headers = {"Authorization": f"Bearer {self.token}"}

        # 随机选择模型
        if self.available_models:
            model = random.choice(self.available_models)
            model_identifier = f"{model['name']}@{model['version']}"
        else:
            model_identifier = "default@1.0"

        data = {
            "image": self.test_image_base64,
            "model": model_identifier
        }

        with self.client.post("/api/predict", json=data, headers=headers, catch_response=True) as response:
            if response.status_code == 200:
                history_id = response.json().get("history_id")
                if history_id:
                    if not hasattr(self, "history_ids"):
                        self.history_ids = []
                    self.history_ids.append(history_id)
                return True
            else:
                response.failure(f"预测失败: {response.status_code} - {response.text}")
                if response.status_code == 401:
                    self.token = None
                return False

    @task(4)
    def view_history(self):
        """查看历史记录"""
        if not self.token or not self.user_id:
            self.login_or_register()
            if not self.token:
                return

        headers = {"Authorization": f"Bearer {self.token}"}

        # 查看特定历史详情（如果有）
        if hasattr(self, "history_ids") and self.history_ids and random.random() < 0.4:
            history_id = random.choice(self.history_ids)

            with self.client.get(f"/api/history/{history_id}", headers=headers, catch_response=True) as response:
                if response.status_code == 200:
                    return True
                else:
                    response.failure(f"获取历史详情失败: {response.status_code} - {response.text}")
                    return False

        # 查看历史列表
        else:
            page = random.randint(1, 3)
            per_page = random.choice([5, 10, 15])

            with self.client.get(f"/api/history?page={page}&per_page={per_page}", headers=headers,
                                 catch_response=True) as response:
                if response.status_code == 200:
                    # 如果返回了历史记录，随机选择一个查看详情
                    if response.json().get("data") and random.random() < 0.3:
                        history_id = random.choice(response.json()["data"])["recognition_id"]
                        self.client.get(f"/api/history/{history_id}", headers=headers,
                                        name="/api/history/[id] (from list)")
                    return True
                else:
                    response.failure(f"获取历史列表失败: {response.status_code} - {response.text}")
                    return False

    @task(2)
    def manage_preferences(self):
        """管理用户偏好"""
        if not self.token or not self.user_id:
            self.login_or_register()
            if not self.token:
                return

        headers = {"Authorization": f"Bearer {self.token}"}

        if random.random() < 0.5:
            # 获取偏好
            with self.client.get("/api/user/preferences?key=default_model", headers=headers,
                                 catch_response=True) as response:
                if response.status_code == 200:
                    return True
                else:
                    response.failure(f"获取偏好失败: {response.status_code} - {response.text}")
                    return False
        else:
            # 更新偏好（使用可用模型）
            if self.available_models:
                model = random.choice(self.available_models)
                selected_model = f"{model['name']}@{model['version']}"
            else:
                selected_model = "default@1.0"

            data = {"key": "default_model", "value": selected_model}

            with self.client.put("/api/user/preferences", json=data, headers=headers, catch_response=True) as response:
                if response.status_code == 200:
                    return True
                else:
                    response.failure(f"更新偏好失败: {response.status_code} - {response.text}")
                    return False

    @task(1)
    def logout(self):
        """用户注销"""
        if self.token:
            headers = {"Authorization": f"Bearer {self.token}"}

            with self.client.delete("/api/logout", headers=headers, catch_response=True) as response:
                if response.status_code == 200:
                    self.token = None
                    self.user_id = None
                    self.is_admin = False
                    return True
                else:
                    response.failure(f"注销失败: {response.status_code} - {response.text}")
                    return False
        return False

    @task(1)
    def manage_models(self):
        """模型管理（管理员功能）"""
        if not self.token or not self.user_id or not self.is_admin:
            return

        if not self.available_models:
            return

        headers = {"Authorization": f"Bearer {self.token}"}

        # 50%概率查看模型列表，50%概率上传/删除模型
        if random.random() < 0.5:
            # 查看模型列表
            with self.client.get("/api/models", headers=headers, catch_response=True) as response:
                if response.status_code == 200:
                    # 更新模型列表
                    self.available_models = response.json()
                    return True
                else:
                    response.failure(f"获取模型列表失败: {response.status_code} - {response.text}")
                    return False
        else:
            # 20%概率上传新模型，80%概率删除现有模型
            if random.random() < 0.2:
                # 上传新模型（模拟）
                model_data = {
                    "name": f"test_model_{self.generate_random_string(4)}",
                    "version": f"{random.randint(1, 3)}.{random.randint(0, 5)}",
                    "module_path": "backend.ml_models.test_model"
                }

                # 创建模拟模型文件
                with open("temp_model.pth", "w") as f:
                    f.write("This is a test model file")

                # 上传模型
                with open("temp_model.pth", "rb") as f:
                    files = {"model_file": ("test_model.pth", f, "application/octet-stream")}
                    data = model_data

                    with self.client.post("/api/models", data=data, files=files, headers=headers,
                                          catch_response=True) as response:
                        os.remove("temp_model.pth")
                        if response.status_code == 201:
                            # 更新模型列表
                            self.get_available_models()
                            return True
                        else:
                            response.failure(f"上传模型失败: {response.status_code} - {response.text}")
                            return False
            else:
                # 删除现有模型（随机选择一个）
                if self.available_models:
                    model = random.choice(self.available_models)
                    model_id = model["model_id"]

                    with self.client.delete(f"/api/models/{model_id}", headers=headers,
                                            catch_response=True) as response:
                        if response.status_code == 200:
                            # 更新模型列表
                            self.get_available_models()
                            return True
                        else:
                            response.failure(f"删除模型失败: {response.status_code} - {response.text}")
                            return False
                return False

    @task(1)
    def view_user_profile(self):
        """查看用户信息（模拟）"""
        if not self.token or not self.user_id:
            return

        headers = {"Authorization": f"Bearer {self.token}"}

        # 模拟获取用户信息（实际API中可能没有这个端点）
        with self.client.get("/api/user", headers=headers, catch_response=True) as response:
            if response.status_code == 200 or response.status_code == 404:
                return True
            else:
                response.failure(f"获取用户信息失败: {response.status_code} - {response.text}")
                return False