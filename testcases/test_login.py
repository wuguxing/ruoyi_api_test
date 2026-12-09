import pytest
import allure
from utils.yaml_util import YamlUtil
from common.http_request import HttpRequest

# 读取测试数据
login_data = YamlUtil.read_yaml("data/login_data.yaml")["login_cases"]

# 读取全局配置，登录地址跟随 config.yaml
config = YamlUtil.read_yaml("config/config.yaml")

@allure.feature("登录模块")
class TestLogin:
    @allure.story("账号密码登录")
    @allure.title("{case[name]}")
    @pytest.mark.parametrize("case", login_data)
    def test_login(self, case):
        # 登录接口不需要Token，单独实例化请求对象
        req = HttpRequest(config["base"]["base_url"])
        
        # 发送登录请求
        res = req.post("/login", json=case["request"])
        
        # 1. 通用断言：校验业务状态码
        assert res.get("code") == case["expected"]["code"], f"状态码不符，实际：{res.get('code')}"
        
        # 2. 可选断言：校验返回信息
        if "msg" in case["expected"]:
            assert res.get("msg") == case["expected"]["msg"], f"返回消息不符，实际：{res.get('msg')}"
        
        # 3. 正向场景：校验token存在（兼容两种响应结构）
        if case["expected"]["check_token"]:
            # 先尝试从data里取，取不到就从根目录取
            token = res.get("data", {}).get("token") or res.get("token")
            assert token is not None, "登录成功但未返回token"
            assert len(token) > 0, "token为空"
