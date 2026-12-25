"""
testcases/test_role.py —— 角色管理模块（链式模式）
新增（含 sys_role_menu 关联落库校验）与列表（分页/筛选/total口径比对）。
上下文沿用链式模式：add_role_id 存入 test_context，供修改/删除用例（待补充）使用。
"""

import pytest
import allure

from common.assert_util import assert_response_code_msg, get_rows
from utils.yaml_util import YamlUtil

# 读取测试数据
add_role_data = YamlUtil.read_yaml("data/role_data.yaml")["add_role_cases"]
list_role_data = YamlUtil.read_yaml("data/role_data.yaml")["list_role_cases"]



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
            test_context["add_role_id"] = role_id
            test_context["add_rolename"] = rolename
            test_context["add_rolekey"] = case["request"]["roleKey"]
            test_context["add_menu_ids"] = case["request"]["menuIds"]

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

            # 分页裁剪：第1页条数 = min(total, pageSize)
            page_size = case["request"].get("pageSize")
            if page_size is not None:
                assert len(rows) == min(total, page_size), \
                    f"分页条数不符，期望{min(total, page_size)}条，实际{len(rows)}条"

            # 筛选生效：每行必须匹配（后端LIKE语义）
            filter_name = case["request"].get("roleName")
            if filter_name:
                for row in rows:
                    assert filter_name in (row.get("roleName") or ""), \
                        f"筛选失效：返回了不含[{filter_name}]的角色[{row.get('roleName')}]"

            # 数据层：接口total与库中COUNT(*)比对（口径：列表返回含admin/common的全部角色）
            if not filter_name and "status" not in case["request"]:
                db_count = db.query_one("SELECT COUNT(*) AS cnt FROM sys_role")["cnt"]
                assert total == db_count, \
                    f"列表数据不完整，接口total={total}，库中实际{db_count}条"
        