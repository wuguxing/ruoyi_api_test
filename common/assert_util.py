"""公共断言与响应取值工具：用例层统一调用，收敛RuoYi响应结构的取值路径"""

def assert_response_code_msg(res, expected):
    """校验业务状态码code与返回消息msg"""
    assert res.get("code") == expected["code"], f"状态码不符，实际：{res.get('code')}"
    if "msg" in expected:
        assert res.get("msg") == expected["msg"], f"返回消息不符，实际：{res.get('msg')}"


def get_rows(res):
    """取分页列表的rows（RuoYi分页响应：rows/total在顶层）"""
    return res.get("rows") or []
