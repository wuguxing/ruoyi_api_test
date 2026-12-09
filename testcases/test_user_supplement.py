"""
testcases/test_user_supplement.py —— 用户管理模块补充用例

作用：补充 test_user.py 未覆盖的校验维度，不改动原文件。
要点：
1. 自带独立 fixture 造号/清理，不依赖 test_user.py 的执行顺序。
2. 反向场景 expected 均已实测确认（2026-12-03）。
3. 后端已知缺陷：resetPwd 未加 @Validated，空密码可修改成功（见空密码用例）。

运行：pytest testcases/test_user_supplement.py -v
"""

import allure
import pytest

from common.assert_util import get_rows

# ============ 用例数据 ============

# 查询用户：补充的反向/边界场景
get_user_extra_cases = [
    {
        "name": "查询用户-反向-用户ID不存在",
        "userId": 99999,
        # 实测：getInfo 查不到用户时 NPE，返回 {'msg': None, 'code': 500}
        "expected": {"code": 500},
    },
    {
        "name": "查询用户-正向-查询超级管理员",
        "userId": 1,
        "expected": {"code": 200},
    },
    {
        "name": "查询用户-反向-userId类型非法",
        "userId": "abc",
        # 实测：Spring 类型转换异常，msg 固定
        "expected": {
            "code": 500,
            "msg": "请求参数类型不匹配，参数[userId]要求类型为：'java.lang.Long'，但输入值为：'abc'",
        },
    },
]

# 修改密码：补充的反向场景
reset_pwd_extra_cases = [
    {
        "name": "修改密码-反向-不允许操作超级管理员",
        "request": {"userId": 1, "password": "Abc@123456"},
        # 实测：checkUserAllowed 对 userId=1 抛 ServiceException，msg 源码写死
        "expected": {"code": 500, "msg": "不允许操作超级管理员用户"},
    },
    {
        "name": "修改密码-反向-用户ID不存在",
        "request": {"userId": 99999, "password": "Abc@123456"},
        # 实测：admin 登录时数据权限放行，update 影响 0 行，toAjax(0) 返回"操作失败"
        "expected": {"code": 500, "msg": "操作失败"},
    },
]


# ============ fixture：独立造号，模块结束自动清理 ============
@pytest.fixture(scope="module")
def supplement_user(get_token):
    ctx = {}
    username = "test_supplement_user"

    # 前置清理：上次运行中断残留的同名用户会导致"用户名称已存在"，先查再删
    list_res = get_token.get("/system/user/list", params={"userName": username})
    rows = get_rows(list_res)
    leftover = next((u for u in rows if u["userName"] == username), None)
    if leftover:
        del_res = get_token.delete(f"/system/user/{leftover['userId']}")
        assert del_res.get("code") == 200, f"前置清理失败，响应：{del_res}"

    # 造专用用户（密码 123456 为"旧密码"；roleIds/postIds 供查询用例校验回显）
    add_res = get_token.post("/system/user", json={
        "userName": username,
        "nickName": "补充用例专用用户",
        "password": "123456",
        "email": "supplement@test.com",
        "phonenumber": "13800138001",
        "sex": "1",
        "status": "0",
        "deptId": 2,
        "roleIds": [2],
        "postIds": [4],
    })
    assert add_res.get("code") == 200, f"前置新增用户失败，响应：{add_res}"

    # 列表反查 userId 存入上下文
    list_res = get_token.get("/system/user/list", params={"userName": username})
    rows = get_rows(list_res)
    target = next((u for u in rows if u["userName"] == username), None)
    assert target is not None, f"新增用户【{username}】列表查不到"

    ctx["userId"] = target["userId"]
    ctx["userName"] = username
    ctx["old_password"] = "123456"

    yield ctx

    # 后置清理
    get_token.delete(f"/system/user/{ctx['userId']}")


# ============ 查询用户：补充用例 ============
@allure.feature("用户管理模块")
@allure.story("查询用户-补充")
class TestGetUserSupplement:

    @allure.title("查询用户-正向-校验详情字段与角色岗位关联回显")
    def test_get_user_detail_fields(self, get_token, supplement_user):
        """核心补充：原 test_getUser_user 只断言 code/msg，这里补 data 和关联字段校验。"""
        res = get_token.get(f"/system/user/{supplement_user['userId']}")
        assert res.get("code") == 200, f"状态码不符，实际：{res.get('code')}"

        # data 基础字段与造号时写入的值一致
        user_detail = res.get("data")
        assert user_detail is not None, "查询成功但未返回data"
        assert user_detail["userId"] == supplement_user["userId"], "userId不一致"
        assert user_detail["userName"] == supplement_user["userName"], "userName不一致"
        assert user_detail["nickName"] == "补充用例专用用户", "nickName不一致"
        assert user_detail["email"] == "supplement@test.com", "email不一致"

        # 关联回显：新增时设置的 roleIds=[2]、postIds=[4] 必须原样回显
        assert res.get("roleIds") == [2], f"角色回显不一致，实际：{res.get('roleIds')}"
        assert res.get("postIds") == [4], f"岗位回显不一致，实际：{res.get('postIds')}"

        # admin 权限下应能拿到全部角色/岗位下拉，非空即可
        assert res.get("roles"), "roles下拉列表为空"
        assert res.get("posts"), "posts下拉列表为空"

    @allure.title("{case[name]}")
    @pytest.mark.parametrize("case", get_user_extra_cases)
    def test_get_user_extra(self, get_token, case):
        """查询用户的反向/边界场景。"""
        res = get_token.get(f"/system/user/{case['userId']}")
        assert res.get("code") == case["expected"]["code"], \
            f"状态码不符，期望：{case['expected']['code']}，实际：{res.get('code')}"
        if "msg" in case["expected"]:
            assert res.get("msg") == case["expected"]["msg"], \
                f"返回消息不符，期望：{case['expected']['msg']}，实际：{res.get('msg')}"

        # 查询超级管理员：进一步校验能查到 admin 本人
        if case["userId"] == 1:
            data = res.get("data")
            assert data is not None, "查询超级管理员未返回data"
            assert data["userName"] == "admin", "查到的不是admin账号"


# ============ 修改密码：补充用例 ============
@allure.feature("用户管理模块")
@allure.story("修改密码-补充")
class TestResetPwdSupplement:

    @allure.title("{case[name]}")
    @pytest.mark.parametrize("case", reset_pwd_extra_cases)
    def test_reset_pwd_extra(self, get_token, case):
        """修改密码的反向场景（超级管理员/不存在用户）。"""
        res = get_token.put("/system/user/resetPwd", json=case["request"])
        assert res.get("code") == case["expected"]["code"], \
            f"状态码不符，期望：{case['expected']['code']}，实际：{res.get('code')}"
        assert res.get("msg") == case["expected"]["msg"], \
            f"返回消息不符，期望：{case['expected']['msg']}，实际：{res.get('msg')}"

    @allure.title("修改密码-探测-空密码也能修改成功")
    def test_reset_pwd_empty_password(self, get_token, supplement_user):
        """已知缺陷：resetPwd 无 @Validated，空密码被加密后正常入库。按实测行为断言 200。"""
        res = get_token.put("/system/user/resetPwd", json={
            "userId": supplement_user["userId"],
            "password": "",
        })
        # 后端补了 @Validated 返回 500 时，本用例失败，提醒更新断言
        assert res.get("code") == 200, \
            f"实际返回：{res.get('code')}，若为500说明后端已加空密码校验，请更新本用例"

    @allure.title("修改密码-正向-改密后新密码可登录旧密码失效")
    def test_reset_pwd_then_login(self, get_token, supplement_user):
        """
        补充校验：test_user.py 已覆盖"新密码可登录 + 数据库哈希变化"，
        本用例补最后一个维度——旧密码必须失效。
        """
        user_id = supplement_user["userId"]
        new_password = "Abc@123456"

        # 执行修改密码
        res = get_token.put("/system/user/resetPwd", json={
            "userId": user_id,
            "password": new_password,
        })
        assert res.get("code") == 200, f"修改密码失败，实际：{res.get('msg')}"

        # 验证1：新密码登录成功
        login_res = get_token.post("/login", json={
            "username": supplement_user["userName"],
            "password": new_password,
        })
        assert login_res.get("code") == 200, f"新密码登录失败，响应：{login_res}"

        # 验证2：旧密码必须失效（仅错1次，不会触发5次锁定）
        old_res = get_token.post("/login", json={
            "username": supplement_user["userName"],
            "password": supplement_user["old_password"],
        })
        assert old_res.get("code") == 500, \
            f"旧密码仍然能登录，修改密码可能未生效，响应：{old_res}"

        # 收尾：改回旧密码，保证可重复执行
        get_token.put("/system/user/resetPwd", json={
            "userId": user_id,
            "password": supplement_user["old_password"],
        })
