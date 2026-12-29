"""
testcases/test_login.py —— 登录模块

【业务逻辑】
登录是唯一不依赖token的入口：POST /login（username+password）成功返回顶层token，
失败由统一异常处理返回 code=500 与具体文案。本模块独立实例化请求对象
（不使用conftest的get_token），覆盖未认证访问的第一道防线。

【用例设计方法】共7条（数据见 data/login_data.yaml）
- 等价类-有效：正确管理员凭据（校验code=200 + token返回）
- 等价类-无效：密码错误 / 不存在用户（校验"用户不存在/密码错误"文案）；
              用户名、密码为空（后端msg不保证文案，只校验code）
- 边界值：用户名50字符超长
- 异常：密码含特殊字符 @#$%^&*()

【数据类型】
- 请求体：username/password 均为 String（LoginBody 无校验注解，超长走"用户不存在"分支）
- 响应：code(int) + msg(String) + token(String，顶层返回)

【执行约束】不依赖token与执行顺序，可独立运行，适合作为冒烟用例
"""

import pytest
import allure

from common.http_request import HttpRequest
from utils.yaml_util import YamlUtil

login_data = YamlUtil.read_yaml("data/login_data.yaml")["login_cases"]
config = YamlUtil.read_yaml("config/config.yaml")


@allure.feature("登录模块")
@pytest.mark.smoke   # 登录是所有业务用例的前置，冒烟层必含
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
