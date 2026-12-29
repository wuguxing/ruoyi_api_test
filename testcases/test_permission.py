"""
testcases/test_permission.py —— 权限维度测试（fixture 自清理模式）
覆盖"无token/越权"两类反向场景（与链式模式的用户/角色模块互补）：
- 无token / 伪造token 访问受保护接口 -> 401（AuthenticationEntryPointImpl）
- 零权限账号访问 admin-only 接口 -> 403（GlobalExceptionHandler 处理 AccessDeniedException）
- 零权限账号访问无 @PreAuthorize 注解的 /getInfo -> 200：验证 401(未认证)/403(未授权) 边界

fixture 模式：module 级造"零权限角色+测试用户"，yield 受限用户自己的请求对象，
用例结束通过接口自动清理——不依赖执行顺序，可单独运行本文件：
pytest testcases/test_permission.py
"""

import logging
import time

import pytest
import allure

from common.http_request import HttpRequest
from utils.yaml_util import YamlUtil

config = YamlUtil.read_yaml("config/config.yaml")

# 文案来源（改动时同步更新）：
# 401 -> ruoyi-framework/.../security/handle/AuthenticationEntryPointImpl.java
# 403 -> ruoyi-framework/.../web/exception/GlobalExceptionHandler.java
MSG_AUTH_FAIL = "认证失败，无法访问系统资源"
MSG_NO_PERM = "没有权限，请联系管理员授权"


@pytest.fixture(scope="module")
def limited_user(get_token):
    """造"零权限角色+挂该角色的用户"，yield 受限用户自己的HttpRequest，module 结束自动清理

    与链式模式的关键区别：数据在 fixture 里造、在 fixture 里删，用例间零顺序依赖。
    时间戳命名保证重跑不与残留数据冲突（即使前次运行的软删用户仍在，唯一性校验
    也不会拦住新名字），也让清理 SQL 能按固定前缀精确匹配。
    """
    ts = int(time.time())
    role_name, role_key = f"权限测试角色{ts}", f"permtest:{ts}"
    username, password = f"permtest{ts}", "Abc@123456"

    # 前置1：创建零权限角色（menuIds 为空 => 不关联任何菜单 => 无任何 @PreAuthorize 权限点）
    res = get_token.post("/system/role", json={
        "roleName": role_name, "roleKey": role_key, "roleSort": 99,
        "dataScope": "1", "status": "0", "menuIds": [],
    })
    assert res.get("code") == 200, f"前置失败：创建零权限角色 {res}"
    list_res = get_token.get("/system/role/list", params={"roleName": role_name})
    role_id = next((r["roleId"] for r in list_res.get("rows", []) if r["roleName"] == role_name), None)
    assert role_id, f"前置失败：角色【{role_name}】创建后列表查不到"

    # 前置2：创建用户并挂该角色（正常创建用户必须挂角色，否则登录后权限口径不明确）
    res = get_token.post("/system/user", json={
        "userName": username, "nickName": "权限测试用户", "password": password,
        "email": "permtest@123.com", "phonenumber": "13900139000",
        "sex": "1", "status": "0", "deptId": 2, "roleIds": [role_id], "postIds": [],
    })
    assert res.get("code") == 200, f"前置失败：创建受限用户 {res}"
    user_list = get_token.get("/system/user/list", params={"userName": username})
    user_id = next((u["userId"] for u in user_list.get("rows", []) if u["userName"] == username), None)
    assert user_id, f"前置失败：用户【{username}】创建后列表查不到"

    # 前置3：受限用户登录。必须用独立请求对象——get_token 的请求头是 admin 的 token
    user_req = HttpRequest(config["base"]["base_url"])
    login_res = user_req.post("/login", json={"username": username, "password": password})
    assert login_res.get("code") == 200, f"前置失败：受限用户登录 {login_res}"
    token = login_res.get("token") or (login_res.get("data") or {}).get("token")
    assert token, f"前置失败：登录成功但未获取到token {login_res}"
    user_req.session.headers["Authorization"] = "Bearer " + token

    yield user_req

    # 清理：必须先删用户（角色已分配用户时不可删），再删角色
    # 注意：两者删除均为软删（del_flag=2）会留主表残留，物理清除用 sql/cleanup_permission_test_data.sql
    del_user = get_token.delete(f"/system/user/{user_id}")
    del_role = get_token.delete(f"/system/role/{role_id}")
    logging.info(
        f"权限测试数据清理：删用户{user_id}->{del_user.get('code')}，删角色{role_id}->{del_role.get('code')}")


@allure.feature("权限维度")
class TestPermission:
    # 两条401用例进冒烟层：不依赖fixture造号、毫秒级返回，能最早发现后端安全防线挂掉

    @allure.story("无token访问")
    @allure.title("无token访问受保护接口返回401")
    @pytest.mark.smoke
    def test_no_token_401(self):
        """不登录直接访问带 @PreAuthorize 的接口——安全过滤器链第一层（认证）"""
        req = HttpRequest(config["base"]["base_url"])
        res = req.get("/system/user/list", params={"pageNum": 1, "pageSize": 10})
        # msg 含请求URI（"请求访问：/system/user/list，认证失败..."），故断言包含而非全等
        assert res.get("code") == 401, f"期望401，实际：{res.get('code')}，响应：{res}"
        assert MSG_AUTH_FAIL in (res.get("msg") or ""), f"认证失败文案不符：{res.get('msg')}"

    @allure.story("无效token访问")
    @allure.title("伪造token访问受保护接口返回401")
    @pytest.mark.smoke
    def test_invalid_token_401(self):
        """带格式合法但伪造的 token——校验 JWT 签名层同样拒绝"""
        req = HttpRequest(config["base"]["base_url"])
        req.session.headers["Authorization"] = "Bearer fake.token.sig"
        res = req.get("/system/user/list", params={"pageNum": 1, "pageSize": 10})
        assert res.get("code") == 401, f"期望401，实际：{res.get('code')}，响应：{res}"
        assert MSG_AUTH_FAIL in (res.get("msg") or ""), f"认证失败文案不符：{res.get('msg')}"

    @allure.story("越权访问")
    @allure.title("零权限账号访问用户列表接口返回403")
    def test_forbidden_user_list_403(self, limited_user):
        """/system/user/list 需要 system:user:list 权限点，受限角色未关联任何菜单"""
        res = limited_user.get("/system/user/list", params={"pageNum": 1, "pageSize": 10})
        assert res.get("code") == 403, f"期望403，实际：{res.get('code')}，响应：{res}"
        assert res.get("msg") == MSG_NO_PERM, f"越权文案不符：{res.get('msg')}"

    @allure.story("越权访问")
    @allure.title("零权限账号访问角色列表接口返回403")
    def test_forbidden_role_list_403(self, limited_user):
        """第二个权限点交叉验证：system:role:list 同样被拒"""
        res = limited_user.get("/system/role/list", params={"pageNum": 1, "pageSize": 10})
        assert res.get("code") == 403, f"期望403，实际：{res.get('code')}，响应：{res}"
        assert res.get("msg") == MSG_NO_PERM, f"越权文案不符：{res.get('msg')}"

    @allure.story("认证与授权边界")
    @allure.title("零权限账号访问无权限注解的接口返回200")
    def test_authenticated_without_preauthorize_200(self, limited_user):
        """/getInfo 只有登录校验、没有 @PreAuthorize——同一受限账号应正常访问。
        该用例与上面两条 403 用例共同验证边界划分：未认证401、未授权403、已认证无注解放行200"""
        res = limited_user.get("/getInfo")
        assert res.get("code") == 200, f"期望200，实际：{res.get('code')}，响应：{res}"
