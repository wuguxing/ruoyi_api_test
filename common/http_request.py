import json
import logging
import re

import allure
import requests


def _mask_sensitive(data):
    """日志脱敏：把参数里的password值替换成***，避免明文密码落盘"""
    s = json.dumps(data, ensure_ascii=False, default=str)
    return re.sub(r'("password"\s*:\s*")[^"]*(")', r'\1***\2', s)


class HttpRequest:
    def __init__(self, base_url):
        # 创建会话对象，自动维护Cookie、请求头
        self.session = requests.session()
        self.base_url = base_url

    def request(self, method, url, **kwargs):
        """统一请求入口，自动拼接URL，返回JSON格式响应"""
        # 默认10秒超时，防止后端无响应时用例无限卡死；个别慢接口可在用例里传 timeout 覆盖
        kwargs.setdefault("timeout", 10)
        full_url = self.base_url + url
        logging.info(f"请求: {method.upper()} {url} 参数: {_mask_sensitive(kwargs)}")
        response = self.session.request(method=method, url=full_url, **kwargs)
        res = response.json()
        logging.info(f"响应: {url} -> code={res.get('code')}, msg={res.get('msg')}")
        # 完整响应JSON挂进Allure报告，失败用例点开详情即可看到现场
        allure.attach(json.dumps(res, ensure_ascii=False, indent=2),
                      f"{method.upper()} {url} 请求响应", allure.attachment_type.JSON)
        return res

    def get(self, url, **kwargs):
        return self.request("get", url, **kwargs)

    def post(self, url, **kwargs):
        return self.request("post", url, **kwargs)

    def put(self, url, **kwargs):
        return self.request("put", url, **kwargs)

    def delete(self, url, **kwargs):
        return self.request("delete", url, **kwargs)
