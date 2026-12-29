"""公共断言与响应取值工具：用例层统一调用，收敛RuoYi响应结构的取值路径"""

def assert_response_code_msg(res, expected):
    """校验业务状态码code与返回消息msg"""
    assert res.get("code") == expected["code"], f"状态码不符，实际：{res.get('code')}"
    if "msg" in expected:
        assert res.get("msg") == expected["msg"], f"返回消息不符，实际：{res.get('msg')}"


def get_rows(res):
    """取分页列表的rows（RuoYi分页响应：rows/total在顶层）"""
    return res.get("rows") or []


def assert_page_rows(rows, res, page_request, expect_all_rows=False):
    """分页条数断言：第k页应返回 min(max(total-(k-1)*size, 0), size) 条
    - pageNum<=0 被后端当作第1页处理（实测确认，2026-12-29）
    - expect_all_rows=True 用于"pageNum超界分页失效"探测场景：断言全量返回
    """
    total = res.get("total")
    assert total is not None, "返回数据缺少total字段"
    if expect_all_rows:
        assert len(rows) == total, \
            f"探测断言失败：期望分页失效全量返回{total}条，实际{len(rows)}条"
        return
    page_size = page_request.get("pageSize")
    if page_size is None:
        return
    page_num = page_request.get("pageNum")
    page_num = page_num if (page_num is not None and page_num >= 1) else 1
    expected_rows = min(max(total - (page_num - 1) * page_size, 0), page_size)
    assert len(rows) == expected_rows, \
        f"分页条数不符：期望{expected_rows}条，实际{len(rows)}条（total={total}，pageNum={page_num}，pageSize={page_size}）"
