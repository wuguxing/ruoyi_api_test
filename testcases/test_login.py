"""
testcases/test_login.py —— 登录模块
登录接口不依赖token，独立实例化请求对象；正向用例校验token返回，反向用例校验错误提示。
"""

import pytest
import allure

from common.http_request import HttpRequest
from utils.yaml_util import YamlUtil

login_data = YamlUtil.read_yaml("data/login_data.yaml")["login_cases"]
config = YamlUtil.read_yaml("config/config.yaml")


@allure.feature("登录模块")
class TestLogin:
    @allure.story("账号密码登录")
    @allure.title("{case[name]}")
    @pytest.mark.parametrize("case", login_data)
    def test_login(self, case):
        req = HttpRequest(config["base"]["base_url"])
        res = req.post("/login", json=case["request"])

        assert res.get("code") == case["expected"]["code"], f"状态码不符，实际：{res.get('code')}"
        if "msg" in case["expected"]:
            assert res.get("msg") == case["expected"]["msg"], f"返回消息不符，实际：{res.get('msg')}"

        # 正向场景：校验token存在（兼容 data.token 与顶层token两种响应结构）
        if case["expected"]["check_token"]:
            token = res.get("data", {}).get("token") or res.get("token")
            assert token, "登录成功但未返回token"
