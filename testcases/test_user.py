import pytest
import allure

from common.assert_util import assert_response_code_msg, get_rows
from utils.yaml_util import YamlUtil

# 读取测试数据
add_user_data = YamlUtil.read_yaml("data/user_data.yaml")["add_user_cases"]
list_user_data = YamlUtil.read_yaml("data/user_data.yaml")["list_user_cases"]
change_user_data = YamlUtil.read_yaml("data/user_data.yaml")["change_user_cases"]
resetPwd_user_data = YamlUtil.read_yaml("data/user_data.yaml")["resetPwd_user_cases"]
getUser_user_data = YamlUtil.read_yaml("data/user_data.yaml")["getUser_user_cases"]
delete_user_data = YamlUtil.read_yaml("data/user_data.yaml")["delete_user_cases"]


@allure.feature("用户管理模块")
class TestUser:
    # ========== 1. 新增用户接口（链路起点：创建测试数据） ==========
    @allure.story("新增用户")
    @allure.title("{case[name]}")
    @pytest.mark.parametrize("case", add_user_data)
    def test_add_user(self, get_token, case, test_context, db):
        res = get_token.post("/system/user", json=case["request"])
        assert_response_code_msg(res, case["expected"])

        if case["expected"]["code"] == 200:
            if "data" in res:
                assert res.get("data") is not None, "新增成功但未返回数据"

            # 按用户名查列表拿到userId，存入上下文供后续用例使用
            username = case["request"]["userName"]
            list_res = get_token.get("/system/user/list", params={"userName": username})
            rows = get_rows(list_res)
            target_user = next((u for u in rows if u.get("userName") == username), None)
            assert target_user is not None, f"新增用户【{username}】列表查不到"

            test_context["add_user_id"] = target_user.get("userId")
            test_context["add_username"] = username

            # 响应层校验：查详情核对入库字段
            check_add = get_token.get(f"/system/user/{target_user.get('userId')}")
            new_user = check_add.get("data", {})
            assert new_user.get("nickName") == case["request"]["nickName"], "昵称入库不一致"
            assert new_user.get("email") == case["request"]["email"], "邮箱入库不一致"
            assert new_user.get("phonenumber") == case["request"]["phonenumber"], "手机号入库不一致"
            assert new_user.get("deptId") == case["request"]["deptId"], "部门ID入库不一致"

            # 数据层校验：直查MySQL，核对提交字段全部真实落库（不依赖详情接口返回什么）
            row = db.query_one(
                "SELECT user_name, nick_name, email, phonenumber, dept_id, status "
                "FROM sys_user WHERE user_id=%s", (target_user.get("userId"),))
            assert row is not None, "新增用户在数据库中不存在"
            assert row["user_name"] == case["request"]["userName"], f"userName落库不一致：{row['user_name']}"
            assert row["nick_name"] == case["request"]["nickName"], f"nickName落库不一致：{row['nick_name']}"
            assert row["email"] == case["request"]["email"], f"email落库不一致：{row['email']}"
            assert row["phonenumber"] == case["request"]["phonenumber"], f"phone落库不一致：{row['phonenumber']}"
            assert row["dept_id"] == case["request"]["deptId"], f"deptId落库不一致：{row['dept_id']}"
            assert row["status"] == case["request"]["status"], f"status落库不一致：{row['status']}"

    # ========== 2. 用户列表查询接口 ==========
    @allure.story("用户列表")
    @allure.title("{case[name]}")
    @pytest.mark.parametrize("case", list_user_data)
    def test_list_user(self, get_token, case):
        res = get_token.get("/system/user/list", params=case["request"])
        assert_response_code_msg(res, case["expected"])

        if case["expected"]["code"] == 200:
            # RuoYi分页响应：total/rows在顶层
            total = res.get("total")
            rows = get_rows(res)

            assert total is not None, "返回数据缺少total字段"
            assert isinstance(rows, list), "rows格式错误，不是列表"
            assert len(rows) <= case["request"]["pageSize"], "返回条数超过页大小"

    # ========== 3. 查询用户详情接口 ==========
    @allure.story("查询用户详情")
    @allure.title("{case[name]}")
    @pytest.mark.parametrize("case", getUser_user_data)
    def test_getUser_user(self, get_token, case, test_context):
        user_id = test_context.get("add_user_id")
        assert user_id is not None, "上下文未获取到用户ID，请先执行新增用例"

        res = get_token.get(f"/system/user/{user_id}")
        assert_response_code_msg(res, case["expected"])

    # ========== 4. 修改用户接口 ==========
    @allure.story("修改用户")
    @allure.title("{case[name]}")
    @pytest.mark.parametrize("case", change_user_data)
    def test_change_user(self, get_token, case, test_context):
        user_id = test_context.get("add_user_id")
        assert user_id is not None, "上下文未获取到用户ID，请先执行新增用例"

        case["request"]["userId"] = user_id
        res = get_token.put("/system/user", json=case["request"])
        assert_response_code_msg(res, case["expected"])

        if case["expected"]["code"] == 200:
            # 响应层校验：查详情核对字段已更新
            check_res = get_token.get(f"/system/user/{user_id}")
            updated_user = check_res.get("data", {})
            assert updated_user is not None, "查询用户详情为空"
            assert updated_user.get("nickName") == case["request"]["nickName"], "昵称没有更新"
            assert updated_user.get("email") == case["request"]["email"], "邮箱没有更新"
            assert updated_user.get("phonenumber") == case["request"]["phonenumber"], "手机号没有更新"
            assert updated_user.get("deptId") == case["request"]["deptId"], "部门ID没有更新"

    # ========== 5. 重置密码接口 ==========
    @allure.story("修改密码")
    @allure.title("{case[name]}")
    @pytest.mark.parametrize("case", resetPwd_user_data)
    def test_resetPwd_user(self, get_token, case, test_context, db):
        user_id = test_context.get("add_user_id")
        assert user_id is not None, "上下文未获取到用户ID，请先执行新增用例"

        case["request"]["userId"] = user_id

        # 前置：直查数据库获取改密前的密码哈希（详情接口返回的password不可靠，可能为空或打码）
        pwd_row = db.query_one("SELECT password FROM sys_user WHERE user_id=%s", (user_id,))
        assert pwd_row is not None, "改密前数据库中查不到该用户"
        hash_before = pwd_row["password"]

        res = get_token.put("/system/user/resetPwd", json=case["request"])
        assert_response_code_msg(res, case["expected"])

        if case["expected"]["code"] == 200:
            # 断言1（数据层）：改密后直查数据库，哈希必须变化——这是详情接口做不到的铁证
            after_row = db.query_one("SELECT password FROM sys_user WHERE user_id=%s", (user_id,))
            hash_after = after_row["password"]
            assert hash_after != hash_before, "数据库中密码哈希未变化，重置密码未真正落库"

            # 顺带校验哈希格式：RuoYi用BCrypt，密文以$2开头
            assert hash_after.startswith("$2"), f"密码哈希格式异常，BCrypt密文应以$2开头，实际：{hash_after[:4]}..."

            # 断言2：业务级校验，新密码可以登录成功
            new_pwd = case["request"]["password"]
            login_res = get_token.post("/login", json={
                "username": test_context.get("add_username"),
                "password": new_pwd
            })
            assert login_res.get("code") == 200, "新密码登录失败，重置密码未生效"

    # ========== 6. 删除用户接口（链路终点：放在最后） ==========
    @allure.story("删除用户")
    @allure.title("{case[name]}")
    @pytest.mark.parametrize("case", delete_user_data)
    def test_delete_user(self, get_token, case, test_context, db):
        user_id = test_context.get("add_user_id")
        username = test_context.get("add_username")
        assert user_id is not None, "上下文未获取到用户ID，请先执行新增用例"

        res = get_token.delete(f"/system/user/{user_id}")
        assert_response_code_msg(res, case["expected"])

        if case["expected"]["code"] == 200:
            # 校验1：用户列表接口，查询不到该软删除用户
            check_res = get_token.get("/system/user/list", params={"userName": username})
            rows = get_rows(check_res)
            del_user = next((u for u in rows if u.get("userName") == username), None)
            assert del_user is None, "软删除后，用户列表仍然可以查到该用户"

            # 校验2：根据ID查询详情，记录存在，delFlag=2（RuoYi软删除标记）
            detail_res = get_token.get(f"/system/user/{user_id}")
            assert_response_code_msg(detail_res, {"code": 200})
            user_detail = detail_res.get("data", {})
            assert user_detail.get("delFlag") == "2", "用户标记未变成软删除状态"

            # 校验3（数据层）：绕过接口直查MySQL，铁证软删除真的落库
            row = db.query_one("SELECT del_flag FROM sys_user WHERE user_id=%s", (user_id,))
            assert row is not None, f"数据库中user_id={user_id}的记录不存在"
            assert row["del_flag"] == "2", f"数据库del_flag={row['del_flag']}，未标记软删除"

            # 校验4（数据层）：用户删除后，角色关联表 sys_user_role 应同步清理
            links = db.query_all("SELECT role_id FROM sys_user_role WHERE user_id=%s", (user_id,))
            assert len(links) == 0, f"用户删除后角色关联未清理，剩余{len(links)}条：{links}"
            