"""
testcases/test_user.py —— 用户管理模块（链式模式）

【业务逻辑】
接口链路（依赖文件内执行顺序）：
  新增 → 列表(查userId入上下文) → 详情(回显核对) → 修改 → 重置密码 → 删除(链路终点)
关键校验点：
- 新增/修改：响应层字段核对 + 数据层直查 sys_user 落库（双保险断言）
- 重置密码：DB哈希前后比对 + BCrypt格式($2开头) + 新密码可登录/旧密码失效 三重闭环
- 删除：软删标记 del_flag=2 + sys_user_role 关联表同步清理
上下文约定：
- request.userId=0 为占位符，运行时注入链式ID；非0为反向用例自带固定目标
- expected.chain=true 才写入上下文；其他正向用例（边界/探测）断言后自删除，
  保证固定命名可重复执行（唯一性校验过滤del_flag，软删记录不占名）

【用例设计方法】共26条数据 + 1个专属方法（数据见 data/user_data.yaml）
- 等价类划分：有效类=完整合法字段新增；无效类=账号为空、账号重复(admin)、邮箱格式非法
- 边界值分析：账号30字符(上限有效)/31字符(溢出无效)；昵称31字符溢出；
  手机号10位/12位(@Size(max=11)只限上限)；列表 pageSize=1/0(空页)、pageNum=0(按第1页)/9999(探测)
- 异常/安全：XSS脚本字符（test_add_user_xss_strip 专属方法——XssFilter剥离标签后落库，
  不适配数据驱动路径）
- 缺陷探测（断言"现状"，后端修复返回500/空页时用例会失败提醒更新断言）：
  弱密码4位可创建、手机号10位可创建、非法sex=9可落库、
  pageNum超界分页失效全量返回、resetPwd未校验空密码

【数据类型】
- String：userName(@Size≤30+@Xss)、nickName(≤30)、email(@Email,≤50)、
  phonenumber(@Size≤11)、password(无任何校验注解！)、sex/status(字符枚举"0"/"1"，后端无枚举校验)
- Long：userId/deptId；数组：roleIds[]/postIds[](落库为sys_user_role/sys_user_post关联表)
- 分页响应：total(int)+rows(list)位于顶层
"""

import pytest
import allure

from common.assert_util import assert_response_code_msg, get_rows, assert_page_rows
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
            # 按用户名查列表拿到userId；仅 chain:true 的用例写入上下文——
            # 其他正向用例（边界/探测）也会创建成功，不能覆盖链式ID
            username = case["request"]["userName"]
            list_res = get_token.get("/system/user/list", params={"userName": username})
            rows = get_rows(list_res)
            target_user = next((u for u in rows if u.get("userName") == username), None)
            assert target_user is not None, f"新增用户【{username}】列表查不到"

            if case["expected"].get("chain"):
                test_context["add_user_id"] = target_user.get("userId")
                test_context["add_username"] = username
            else:
                # 非链式正向用例（边界/探测）自清理：断言完成后删除本次创建的用户，
                # 保证固定命名的用例可重复执行（唯一性校验会忽略软删记录）
                get_token.delete(f"/system/user/{target_user.get('userId')}")

            # 响应层校验：查详情核对入库字段
            check_add = get_token.get(f"/system/user/{target_user.get('userId')}")
            new_user = check_add.get("data", {})
            assert new_user.get("nickName") == case["request"]["nickName"], "昵称入库不一致"
            assert new_user.get("email") == case["request"]["email"], "邮箱入库不一致"
            assert new_user.get("phonenumber") == case["request"]["phonenumber"], "手机号入库不一致"
            assert new_user.get("deptId") == case["request"]["deptId"], "部门ID入库不一致"

            # 数据层校验：直查MySQL核对落库（不依赖接口回显）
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
            # 分页条数断言（含边界页/探测场景），公式见 assert_util
            assert_page_rows(rows, res, case["request"],
                             expect_all_rows=case["expected"].get("expect_all_rows", False))

    # ========== 3. 查询用户详情接口 ==========
    @allure.story("查询用户详情")
    @allure.title("{case[name]}")
    @pytest.mark.parametrize("case", getUser_user_data)
    def test_getUser_user(self, get_token, case, test_context):
        # userId=0：占位符，运行时注入链式ID（约定见模块docstring）
        use_chain = case["request"]["userId"] == 0
        if use_chain:
            chain_user_id = test_context.get("add_user_id")
            assert chain_user_id is not None, "上下文未获取到用户ID，请先执行新增用例"
            case["request"]["userId"] = chain_user_id

        res = get_token.get(f"/system/user/{case['request']['userId']}")
        assert_response_code_msg(res, case["expected"])

        if case["expected"]["code"] == 200:
            user_detail = res.get("data")
            assert user_detail is not None, "查询成功但未返回data"

            if case["request"]["userId"] == 1:
                assert user_detail["userName"] == "admin", "查到的不是admin账号"

            # 关联回显：新增时写入的 roleIds=[2]、postIds=[4]
            if use_chain:
                assert res.get("roleIds") == [2], f"角色回显不一致，实际：{res.get('roleIds')}"
                assert res.get("postIds") == [4], f"岗位回显不一致，实际：{res.get('postIds')}"

    # ========== 4. 修改用户接口 ==========
    @allure.story("修改用户")
    @allure.title("{case[name]}")
    @pytest.mark.parametrize("case", change_user_data)
    def test_change_user(self, get_token, case, test_context, db):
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

            # 数据层校验：直查MySQL，核对修改字段真实落库
            row = db.query_one(
                "SELECT nick_name, email, phonenumber, dept_id, status, remark "
                "FROM sys_user WHERE user_id=%s", (user_id,))
            assert row is not None, "修改后在数据库中查不到该用户"
            assert row["nick_name"] == case["request"]["nickName"], f"nickName落库不一致：{row['nick_name']}"
            assert row["email"] == case["request"]["email"], f"email落库不一致：{row['email']}"
            assert row["phonenumber"] == case["request"]["phonenumber"], f"phone落库不一致：{row['phonenumber']}"
            assert row["dept_id"] == case["request"]["deptId"], f"deptId落库不一致：{row['dept_id']}"
            assert row["status"] == case["request"]["status"], f"status落库不一致：{row['status']}"
            assert row["remark"] == case["request"]["remark"], f"remark落库不一致：{row['remark']}"

    # ========== 5. 重置密码接口 ==========
    @allure.story("修改密码")
    @allure.title("{case[name]}")
    @pytest.mark.parametrize("case", resetPwd_user_data)
    def test_resetPwd_user(self, get_token, case, test_context, db):
        # userId=0：占位符，运行时注入链式ID（约定见模块docstring）
        use_chain = case["request"]["userId"] == 0
        if use_chain:
            user_id = test_context.get("add_user_id")
            assert user_id is not None, "上下文未获取到用户ID，请先执行新增用例"
            case["request"]["userId"] = user_id

            # 前置：直查改密前的哈希（详情接口返回的password不可靠，可能打码）
            pwd_row = db.query_one("SELECT password FROM sys_user WHERE user_id=%s", (user_id,))
            assert pwd_row is not None, "改密前数据库中查不到该用户"
            hash_before = pwd_row["password"]

        res = get_token.put("/system/user/resetPwd", json=case["request"])
        assert_response_code_msg(res, case["expected"])

        if case["expected"]["code"] == 200 and use_chain:
            # 数据层：哈希必须变化——接口回显做不到的铁证
            after_row = db.query_one("SELECT password FROM sys_user WHERE user_id=%s", (user_id,))
            hash_after = after_row["password"]
            assert hash_after != hash_before, "数据库中密码哈希未变化，重置密码未真正落库"

            # BCrypt格式校验：密文以$2开头
            assert hash_after.startswith("$2"), f"密码哈希格式异常，BCrypt密文应以$2开头，实际：{hash_after[:4]}..."

            # 业务级：新密码可登录+旧密码失效（由expected的old_password_invalid声明）
            if case["expected"].get("old_password_invalid"):
                # 新密码必须能登录
                login_res = get_token.post("/login", json={
                    "username": test_context.get("add_username"),
                    "password": case["request"]["password"]
                })
                assert login_res.get("code") == 200, "新密码登录失败，重置密码未生效"

                # 旧密码必须失效：改密业务闭环的最后一环
                old_res = get_token.post("/login", json={
                    "username": test_context.get("add_username"),
                    "password": "123456"
                })
                assert old_res.get("code") == 500, \
                    f"旧密码仍然能登录，修改密码可能未生效，响应：{old_res}"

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
            check_res = get_token.get("/system/user/list", params={"userName": username})
            rows = get_rows(check_res)
            del_user = next((u for u in rows if u.get("userName") == username), None)
            assert del_user is None, "软删除后，用户列表仍然可以查到该用户"

            # 软删除标记：RuoYi约定 delFlag=2
            detail_res = get_token.get(f"/system/user/{user_id}")
            assert_response_code_msg(detail_res, {"code": 200})
            user_detail = detail_res.get("data", {})
            assert user_detail.get("delFlag") == "2", "用户标记未变成软删除状态"

            # 数据层：直查铁证软删除落库
            row = db.query_one("SELECT del_flag FROM sys_user WHERE user_id=%s", (user_id,))
            assert row is not None, f"数据库中user_id={user_id}的记录不存在"
            assert row["del_flag"] == "2", f"数据库del_flag={row['del_flag']}，未标记软删除"

            # 数据层：角色关联表 sys_user_role 应同步清理
            links = db.query_all("SELECT role_id FROM sys_user_role WHERE user_id=%s", (user_id,))
            assert len(links) == 0, f"用户删除后角色关联未清理，剩余{len(links)}条：{links}"

    # ========== 7. XSS 探测（专属方法：过滤器会改写用户名，不适配数据驱动的正向断言路径） ==========
    @allure.story("XSS防护探测")
    @allure.title("账号含脚本字符：XssFilter剥离标签后创建成功")
    def test_add_user_xss_strip(self, get_token, db):
        """纵深防御验证：全局 XssFilter（application.yml xss.enabled=true）在过滤器层
        剥离请求体中的 HTML 标签，请求到不了 @Xss 注解校验——标签被静默剥离、
        残余文本直接落库（实测：<script>alert(1)</script> 落库为 alert(1)）。
        断言记录该行为：防线生效（脚本不可注入），但 @Xss 注解形同虚设。
        """
        res = get_token.post("/system/user", json={
            "userName": "<script>alert(1)</script>",
            "nickName": "xss探测", "password": "123456",
            "email": "testxss@123.com", "phonenumber": "13800138008",
            "sex": "1", "status": "0", "deptId": 2, "roleIds": [2], "postIds": [],
        })
        assert res.get("code") == 200, f"期望200（过滤器剥离后创建成功），实际：{res}"

        # 数据层铁证：库中 userName 是剥离标签后的残余文本，且只匹配本次新建（未软删）的记录
        row = db.query_one(
            "SELECT user_id, user_name FROM sys_user "
            "WHERE user_name=%s AND del_flag='0'", ("alert(1)",))
        assert row is not None, "剥离标签后的残余文本用户未落库"
        assert row["user_name"] == "alert(1)", f"标签未被剥离：{row['user_name']}"

        # 自清理：软删本次创建的用户，物理清除走 cleanup_user_test_data.sql
        get_token.delete(f"/system/user/{row['user_id']}")