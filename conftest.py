import logging
import os
import time

import pytest
from utils.yaml_util import YamlUtil
from common.http_request import HttpRequest

# 项目启动时读取一次全局配置
config = YamlUtil.read_yaml("config/config.yaml")


@pytest.fixture(scope="session", autouse=True)
def setup_logging():
    """会话级日志初始化：每次pytest运行自动生效，生成带时间戳的独立日志文件"""
    # 锚定项目根目录：无论从哪个目录启动pytest（根目录/testcases/IDE测试面板），日志都落在根目录logs下
    log_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "logs")
    os.makedirs(log_dir, exist_ok=True)
    logfile = os.path.join(log_dir, f"run_{time.strftime('%Y%m%d_%H%M%S')}.log")
    fmt = logging.Formatter("%(asctime)s [%(levelname)s] %(message)s")
    fh = logging.FileHandler(logfile, encoding="utf-8")
    fh.setFormatter(fmt)
    # force=True：pytest的logging插件会先挂自己的handler，不加force会让basicConfig静默失效，日志文件会是空的
    logging.basicConfig(level=logging.INFO, handlers=[fh], force=True)
    logging.info(f"===== 测试开始，日志文件：{logfile} =====")
    # 控制台直接报出本次运行的日志文件路径，不用再去 logs 目录里猜
    print(f"\n[LOG] 本次运行日志：{logfile}")
    yield
    logging.info("===== 测试结束 =====")


@pytest.fixture(autouse=True)
def log_case_name(request):
    """每条用例开始前，把用例名写进日志——给文件内部的请求/响应划分边界"""
    logging.info(f"===== 用例开始: {request.node.name} =====")
    yield


@pytest.fixture(scope="session", autouse=True)
def env_contract():
    """环境契约校验：接口自动化依赖"测试环境关闭验证码"这一约定（企业主流做法）。

    会话开始先探测验证码开关，未关闭立即失败并给出修复指引——
    避免67条用例全部连环报"登录失败"，却查不到根因是环境变了。
    """
    req = HttpRequest(config["base"]["base_url"])
    res = req.get("/captchaImage")
    if res.get("captchaEnabled"):
        pytest.fail(
            "环境契约不满足：测试环境验证码未关闭。请在后台【系统管理-参数设置】将"
            "'账号自助-验证码开关'(sys.account.captchaEnabled)改为false并清缓存，"
            "或重启后端。CI环境的关闭动作见 .github/workflows/ci.yml 初始化步骤")


@pytest.fixture(scope="session")
def get_token():
    """会话级登录：token写入请求头后全程复用，登录用例不要调用此fixture"""
    req = HttpRequest(config["base"]["base_url"])
    login_res = req.post("/login", json={
        "username": config["base"]["username"],
        "password": config["base"]["password"],
    })
    if login_res.get("code") != 200:
        pytest.fail(f"全局登录失败，完整响应：{login_res}", attach=login_res)

    # 兼容两种响应结构：token可能在data里，也可能在根节点
    token = login_res.get("data", {}).get("token") or login_res.get("token")
    if not token:
        pytest.fail(f"登录成功但未获取到token，响应：{login_res}", attach=login_res)

    req.session.headers["Authorization"] = "Bearer " + token
    return req


@pytest.fixture(scope="session")
def db():
    """数据库查询工具：session级连接，全程复用，会话结束自动关闭"""
    from common.db_util import DbUtil
    util = DbUtil(config["database"])
    yield util
    util.close()


@pytest.fixture(scope="session")
def test_context():
    """会话级上下文：跨用例传递动态变量（如新增用户的userId）"""
    ctx = {}
    yield ctx
    ctx.clear()
