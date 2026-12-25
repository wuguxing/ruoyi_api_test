# RuoYi 接口自动化测试框架

pytest + YAML 数据驱动 + Allure 的接口自动化测试框架，被测系统为开源后台管理系统 [RuoYi-Vue](https://gitee.com/y_project/RuoYi-Vue)（Spring Boot + MySQL + Redis）。

## 框架亮点

- **响应层 + 数据层双保险断言**：不依赖接口回显，直查 MySQL 核对落库结果——改密码用例做 BCrypt 哈希前后比对与格式校验，删除用例核对软删标记及角色关联表（sys_user_role）清理，新增角色用例核对菜单关联表（sys_role_menu）逐条落库
- **DbUtil 只读设计**：数据库工具仅提供查询能力，写操作必须走业务接口——测试代码直改数据等于既当裁判又当运动员
- **全链路留痕**：每次请求响应、每条校验 SQL 自动挂载为 Allure 报告附件，日志中密码字段正则脱敏
- **可重复执行设计**：YAML 占位符约定（`userId: 0` 运行时注入链式上下文）、fixture 前置清理兜底残留数据
- **发现被测系统真实缺陷 1 个**：重置密码接口未校验空密码（详见用例 `test_resetPwd_user` 探测场景，缺陷现状以"已知缺陷探测"用例记录）

## 项目结构

```
ruoyi_api_test/
├── testcases/            # 用例层：按模块拆分（login / user / role）
├── data/                 # 数据层：YAML 用例数据，与代码完全分离
├── common/
│   ├── http_request.py   # 统一请求封装：session复用、默认超时、响应挂载Allure、日志脱敏
│   ├── db_util.py        # 只读数据库工具：DictCursor、SQL执行留痕至日志与Allure
│   └── assert_util.py    # 断言与分页取值工具
├── config/
│   ├── config.yaml       # 环境配置（不入库，见 config.example.yaml）
│   └── config.example.yaml
├── sql/                  # 测试数据清理脚本
├── logs/                 # 运行日志（自动生成）
├── conftest.py           # fixture：登录态复用(get_token)、DB连接(db)、链式上下文(test_context)
└── pytest.ini
```

## 快速开始

```bash
pip install -r requirements.txt
cp config/config.example.yaml config/config.yaml   # 填入本地环境配置
pytest                                             # 需从项目根目录执行
allure serve report/allure_results                 # 查看报告
```

## 设计决策

**为什么接口测试还要查数据库？** 接口返回 `code: 200` 只能证明"请求处理完了"，不能证明"数据写对了"。字段漏拼、关联表未清理、状态未更新这类缺陷，纯响应断言永远发现不了。数据层校验提供第二个独立信源，两个信源互相印证才是铁证。

**为什么数据用 YAML 而不是 Excel？** 用例数据存在多级嵌套（request / expected / 断言开关），YAML 能自然表达；纯文本也利于 git diff 和 code review。

**为什么用占位符而不是写死 ID？** 数据库自增 ID 只涨不退，写死 ID 的用例不可重复执行。约定 `0` 为占位符、运行时注入上下文 ID，反向用例则自带固定目标 ID——一条用例方法同时服务正向链路与反向探测。

## 规划中

部门 / 字典 / 菜单模块用例、CI 流水线接入（full_check.py 退出码已就绪）、pytest-xdist 并行执行。
