"""
testcases/test_role.py —— 角色管理模块（链式模式）

【业务逻辑】
接口链路（依赖文件内执行顺序）：
  新增(含sys_role_menu落库) → 列表(total口径比对) → 修改 → 状态切换 → 删除(链路终点)
关键校验点：
- 新增/修改：sys_role_menu 关联表逐条落库——menuIds 数组展开的唯一直接证据（接口回显验证不了）
- 状态切换：status 落库 + update_by 操作人记录（响应里看不到的字段）
- 删除：角色删除同样是软删（SysRoleMapper 是 update del_flag='2'，与用户口径一致），
  且 sys_role_menu 关联同步清理
上下文约定：
- request.roleId=0 为占位符，运行时注入链式ID；非0为反向/探测用例自带固定目标
- expected.chain=true 才写入上下文；其他正向用例（边界/探测）断言后自删除
- roleName/roleKey 唯一性查询过滤 del_flag='0'，软删记录不占名，固定命名可重跑

【用例设计方法】共28条（数据见 data/role_data.yaml）
- 等价类划分：有效类=完整合法角色；无效类=roleName/roleKey为空(@NotBlank)、
  角色名与系统角色重复、roleKey重复(依赖链式正向先创建，注意数据顺序)
- 边界值分析：角色名30字符(上限有效)/31字符(溢出无效)；roleKey100字符(上限有效)/101字符(溢出)；
  列表 pageSize=1/0(空页)、pageNum=0(按第1页)/9999(探测)
- 反向固定ID用例：操作超级管理员(roleId=1)——修改/状态切换/删除三处 checkRoleAllowed 拦截
- 缺陷探测（断言"现状"，后端修复时用例会失败提醒更新断言）：
  负数roleSort可落库、非法status=9可落库、修改不存在roleId返回成功(服务层返回值取关联表行数)、
  pageNum超界分页失效全量返回

【数据类型】
- String：roleName(@Size≤30)、roleKey(@Size≤100)、dataScope/status(字符枚举"0"/"1"，后端无校验)、
  remark(无长度注解)
- Long：roleId/roleSort(无校验注解，负数可落库)；数组：menuIds[](落库为sys_role_menu)
- Boolean：menuCheckStrictly/deptCheckStrictly
"""

import pytest
import allure

from common.assert_util import assert_response_code_msg, get_rows, assert_page_rows
from utils.yaml_util import YamlUtil

# 读取测试数据
add_role_data = YamlUtil.read_yaml("data/role_data.yaml")["add_role_cases"]
list_role_data = YamlUtil.read_yaml("data/role_data.yaml")["list_role_cases"]
change_role_data = YamlUtil.read_yaml("data/role_data.yaml")["change_role_cases"]
changeStatus_role_data = YamlUtil.read_yaml("data/role_data.yaml")["changeStatus_role_cases"]
delete_role_data = YamlUtil.read_yaml("data/role_data.yaml")["delete_role_cases"]



@allure.feature("角色管理模块")
class TestRole:
    # ========== 1. 新增角色接口（链路起点：创建测试数据） ==========
    @allure.story("新增角色")
    @allure.title("{case[name]}")
    @pytest.mark.parametrize("case", add_role_data)
    def test_add_role(self, get_token, case, test_context, db):
        res = get_token.post("/system/role", json=case["request"])
        assert_response_code_msg(res, case["expected"])

        if case["expected"]["code"] == 200:
            # 按角色名查列表拿到roleId，存入上下文供后续用例使用
            rolename = case["request"]["roleName"]
            list_res = get_token.get("/system/role/list", params={"roleName": rolename})
            rows = get_rows(list_res)
            target_role = next((u for u in rows if u.get("roleName") == rolename), None)
            assert target_role is not None, f"新增角色【{rolename}】列表查不到"

            role_id = target_role.get("roleId")
            # 仅 chain:true 的用例写入上下文——其他正向用例（边界/探测）也会创建成功，不能覆盖链式ID
            if case["expected"].get("chain"):
                test_context["add_role_id"] = role_id
                test_context["add_rolename"] = rolename
                test_context["add_rolekey"] = case["request"]["roleKey"]
                test_context["add_menu_ids"] = case["request"]["menuIds"]
            else:
                # 非链式正向用例（边界/探测）自清理：断言完成后删除本次创建的角色，
                # 保证固定命名的用例可重复执行（唯一性校验会忽略软删记录）
                get_token.delete(f"/system/role/{role_id}")

            # 响应层校验：查详情核对角色字段
            check_add = get_token.get(f"/system/role/{role_id}")
            new_role = check_add.get("data", {})
            assert new_role.get("roleName") == case["request"]["roleName"], "角色名称回显不一致"
            assert new_role.get("roleKey") == case["request"]["roleKey"], "权限字符回显不一致"
            assert new_role.get("roleSort") == case["request"]["roleSort"], "显示顺序回显不一致"
            assert new_role.get("dataScope") == case["request"]["dataScope"], "数据权限回显不一致"
            assert new_role.get("status") == case["request"]["status"], "状态回显不一致"

            # 数据层：sys_role 主表落库核对
            row = db.query_one(
                "SELECT role_name, role_key, role_sort, data_scope, status "
                "FROM sys_role WHERE role_id=%s", (role_id,))
            assert row is not None, "新增角色在数据库中不存在"
            assert row["role_name"] == case["request"]["roleName"], f"roleName落库不一致：{row['role_name']}"
            assert row["role_key"] == case["request"]["roleKey"], f"roleKey落库不一致：{row['role_key']}"
            assert row["role_sort"] == case["request"]["roleSort"], f"roleSort落库不一致：{row['role_sort']}"
            assert row["data_scope"] == case["request"]["dataScope"], f"dataScope落库不一致：{row['data_scope']}"
            assert row["status"] == case["request"]["status"], f"status落库不一致：{row['status']}"

            # 数据层：sys_role_menu 关联表——menuIds数组展开落库的唯一直接证据（接口回显验证不了）
            menu_rows = db.query_all(
                "SELECT menu_id FROM sys_role_menu WHERE role_id=%s", (role_id,))
            db_menu_ids = sorted(r["menu_id"] for r in menu_rows)
            assert db_menu_ids == sorted(case["request"]["menuIds"]), \
                f"菜单权限落库不一致，库中：{db_menu_ids}，提交：{sorted(case['request']['menuIds'])}"

            
    # ========== 2. 角色列表查询接口 ==========
    @allure.story("角色列表")
    @allure.title("{case[name]}")
    @pytest.mark.parametrize("case", list_role_data)
    def test_list_role(self, get_token, case, db):
        res = get_token.get("/system/role/list", params=case["request"])
        assert_response_code_msg(res, case["expected"])
        
        if case["expected"]["code"] == 200:
            # RuoYi分页响应：total/rows在顶层
            total = res.get("total")
            rows = get_rows(res)

            assert total is not None, "返回数据缺少total字段"
            assert isinstance(rows, list), "rows格式错误，不是列表"

            # expected里声明total时做精确比对（筛选无匹配等可预测场景）
            if "total" in case["expected"]:
                assert total == case["expected"]["total"], \
                    f"total不符，期望{case['expected']['total']}，实际{total}"

            # 分页条数断言（含pageNum=0/超界等边界与探测场景），公式见 assert_util
            assert_page_rows(rows, res, case["request"],
                             expect_all_rows=case["expected"].get("expect_all_rows", False))

            # 筛选生效：每行必须匹配（后端LIKE语义）
            filter_name = case["request"].get("roleName")
            if filter_name:
                for row in rows:
                    assert filter_name in (row.get("roleName") or ""), \
                        f"筛选失效：返回了不含[{filter_name}]的角色[{row.get('roleName')}]"

            # 数据层：接口total与库中COUNT(*)比对
            # 口径：列表只返回未软删的角色（del_flag='0'），历史软删残留不计入
            if not filter_name and "status" not in case["request"]:
                db_count = db.query_one(
                    "SELECT COUNT(*) AS cnt FROM sys_role WHERE del_flag='0'")["cnt"]
                assert total == db_count, \
                    f"列表数据不完整，接口total={total}，库中未软删角色实际{db_count}条"

    # ========== 3. 修改角色接口 ==========
    @allure.story("修改角色")
    @allure.title("{case[name]}")
    @pytest.mark.parametrize("case", change_role_data)
    def test_change_role(self, get_token, case, test_context, db):
        # roleId=0：占位符，运行时注入链式ID（约定见模块docstring）
        use_chain = case["request"]["roleId"] == 0
        if use_chain:
            role_id = test_context.get("add_role_id")
            assert role_id is not None, "上下文未获取到角色ID，请先执行新增用例"
            case["request"]["roleId"] = role_id

        res = get_token.put("/system/role", json=case["request"])
        assert_response_code_msg(res, case["expected"])

        if case["expected"]["code"] == 200 and use_chain:
            # 响应层校验：查详情核对字段已更新
            check_res = get_token.get(f"/system/role/{role_id}")
            updated = check_res.get("data", {})
            assert updated is not None, "查询角色详情为空"
            assert updated.get("roleSort") == case["request"]["roleSort"], "显示顺序没有更新"
            assert updated.get("dataScope") == case["request"]["dataScope"], "数据权限没有更新"
            assert updated.get("remark") == case["request"]["remark"], "备注没有更新"

            # 数据层：sys_role 主表核对修改字段真实落库
            row = db.query_one(
                "SELECT role_name, role_key, role_sort, data_scope, status, remark "
                "FROM sys_role WHERE role_id=%s", (role_id,))
            assert row is not None, "修改后在数据库中查不到该角色"
            assert row["role_sort"] == case["request"]["roleSort"], f"roleSort落库不一致：{row['role_sort']}"
            assert row["data_scope"] == case["request"]["dataScope"], f"dataScope落库不一致：{row['data_scope']}"
            assert row["remark"] == case["request"]["remark"], f"remark落库不一致：{row['remark']}"
            assert row["status"] == case["request"]["status"], f"status落库不一致：{row['status']}"

            # 数据层：修改后 sys_role_menu 应重写为新 menuIds（updateRole 先删后插）
            menu_rows = db.query_all(
                "SELECT menu_id FROM sys_role_menu WHERE role_id=%s", (role_id,))
            db_menu_ids = sorted(r["menu_id"] for r in menu_rows)
            assert db_menu_ids == sorted(case["request"]["menuIds"]), \
                f"修改后菜单权限落库不一致，库中：{db_menu_ids}，提交：{sorted(case['request']['menuIds'])}"

    # ========== 4. 角色状态切换接口 ==========
    @allure.story("角色状态切换")
    @allure.title("{case[name]}")
    @pytest.mark.parametrize("case", changeStatus_role_data)
    def test_changeStatus_role(self, get_token, case, test_context, db):
        # roleId=0：占位符，运行时注入链式ID（约定见模块docstring）
        use_chain = case["request"]["roleId"] == 0
        if use_chain:
            role_id = test_context.get("add_role_id")
            assert role_id is not None, "上下文未获取到角色ID，请先执行新增用例"
            case["request"]["roleId"] = role_id

        res = get_token.put("/system/role/changeStatus", json=case["request"])
        assert_response_code_msg(res, case["expected"])

        if case["expected"]["code"] == 200 and use_chain:
            # 数据层：status 真实落库 + update_by 记录操作人（响应里看不到的字段）
            row = db.query_one(
                "SELECT status, update_by FROM sys_role WHERE role_id=%s", (role_id,))
            assert row is not None, "数据库中查不到该角色"
            assert row["status"] == case["request"]["status"], \
                f"status落库不一致：期望{case['request']['status']}，实际{row['status']}"
            assert row["update_by"] == "admin", f"update_by未记录操作人，实际：{row['update_by']}"

    # ========== 5. 删除角色接口（链路终点：放最后） ==========
    @allure.story("删除角色")
    @allure.title("{case[name]}")
    @pytest.mark.parametrize("case", delete_role_data)
    def test_delete_role(self, get_token, case, test_context, db):
        # roleId=0：占位符，运行时注入链式ID（约定见模块docstring）
        use_chain = case["request"]["roleId"] == 0
        if use_chain:
            role_id = test_context.get("add_role_id")
            assert role_id is not None, "上下文未获取到角色ID，请先执行新增用例"
            case["request"]["roleId"] = role_id

        res = get_token.delete(f"/system/role/{case['request']['roleId']}")
        assert_response_code_msg(res, case["expected"])

        if case["expected"]["code"] == 200 and use_chain:
            # 响应层：列表中查不到该角色
            list_res = get_token.get("/system/role/list",
                                     params={"roleName": test_context.get("add_rolename")})
            rows = get_rows(list_res)
            assert next((r for r in rows if r.get("roleId") == role_id), None) is None, \
                "删除后角色列表仍能查到该角色"

            # 数据层：角色删除同样为软删除（SysRoleMapper.deleteRoleByIds 是 update del_flag='2'，
            # 与用户的del_flag软删口径一致），主表记录必须还在且标记为已删
            row = db.query_one("SELECT del_flag FROM sys_role WHERE role_id=%s", (role_id,))
            assert row is not None, f"软删除后库中查不到 role_id={role_id} 的记录"
            assert row["del_flag"] == "2", \
                f"角色未标记软删除：del_flag={row['del_flag']}，期望'2'"

            # 数据层：sys_role_menu 关联同步清理（deleteRoleByIds 先删关联再删主表）
            menu_rows = db.query_all("SELECT menu_id FROM sys_role_menu WHERE role_id=%s", (role_id,))
            assert len(menu_rows) == 0, \
                f"角色删除后菜单关联未清理，剩余{len(menu_rows)}条：{menu_rows}"
        