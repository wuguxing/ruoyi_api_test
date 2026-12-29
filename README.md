# RuoYi 接口自动化测试框架

[![api-test-ci](https://github.com/wuguxing/ruoyi_api_test/actions/workflows/ci.yml/badge.svg)](https://github.com/wuguxing/ruoyi_api_test/actions/workflows/ci.yml)

pytest + YAML 数据驱动 + Allure 的接口自动化测试框架，被测系统为开源后台管理系统 [RuoYi-Vue](https://gitee.com/y_project/RuoYi-Vue)（Spring Boot + MySQL + Redis）。

## 框架亮点

- **响应层 + 数据层双保险断言**：不依赖接口回显，直查 MySQL 核对落库结果——改密码用例做 BCrypt 哈希前后比对与格式校验，删除用例核对软删标记及角色关联表（sys_user_role）清理，角色新增/修改用例核对菜单关联表（sys_role_menu）逐条落库
- **DbUtil 只读设计**：数据库工具仅提供查询能力，写操作必须走业务接口——测试代码直改数据等于既当裁判又当运动员
- **全链路留痕**：每次请求响应、每条校验 SQL 自动挂载为 Allure 报告附件，日志中密码字段正则脱敏
- **可重复执行设计**：链式模式用 YAML 占位符（`roleId: 0` 运行时注入上下文）；正向边界/探测用例断言后自清理；权限维度用 fixture 自清理模式（造号→yield→删号，零顺序依赖可独立运行）
- **权限维度覆盖**：无 token / 伪造 token→401、零权限账号越权→403、无 @PreAuthorize 注解接口→200，三态边界验证认证与授权的划分
- **用例设计方法论**：YAML 用例按等价类（必填缺失/重复账号/非法邮箱）、边界值（账号 30/31、roleKey 100/101、pageSize 1/0、pageNum 0/超界）、异常（XSS 脚本字符）、缺陷探测分层标注，每条注释标明方法与约束来源（实体注解/实测确认）
- **发现被测系统真实缺陷 4 个**（均以"已知缺陷探测"用例记录现状，后端修复时用例会失败提醒更新断言）：①重置密码未校验空密码；②修改角色对不存在的 roleId 也返回成功；③pageNum 超界时分页失效、全量返回；④密码无长度/复杂度校验（4 位弱密码可创建）。另有校验缺失类行为记录：手机号无格式校验（10 位可创建）、sex/status 非法枚举值可落库、@Xss 注解被全局 XssFilter 前置剥离架空

## 项目结构

```
ruoyi_api_test/
├── testcases/            # 用例层：按模块拆分（login / user / role / permission）
├── data/                 # 数据层：YAML 用例数据，与代码完全分离
├── common/
│   ├── http_request.py   # 统一请求封装：session复用、默认超时、响应挂载Allure、日志脱敏
│   ├── db_util.py        # 只读数据库工具：DictCursor、SQL执行留痕至日志与Allure
│   └── assert_util.py    # 断言与分页取值工具
├── config/
│   ├── config.yaml       # 环境配置（不入库，见 config.example.yaml）
│   └── config.example.yaml
├── sql/                  # 测试数据清理脚本（user / role / permission 三套）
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

**为什么用占位符而不是写死 ID？** 数据库自增 ID 只涨不退，写死 ID 的用例不可重复执行。约定 `0` 为占位符、运行时注入上下文 ID，反向用例则自带固定目标 ID——一条用例方法同时服务正向链路与反向探测。正向边界/探测用例则靠断言后自删除保证固定命名可重跑。

**为什么每个期望值都要先实测？** 边界值用例的期望值锚定后端真实行为而非想当然：先读实体注解拿到约束（账号≤30、roleKey≤100…），再用 cURL 实测不确定行为（pageNum=0 被当第 1 页、超界分页失效、负数排序可落库），实测结果写进用例注释。探测用例断言"缺陷现状"而非"应有行为"，后端修复时用例失败即提醒更新断言。

## CI 流水线（GitHub Actions）

push 到 main/master 自动触发（也可在 Actions 页手动触发），一次运行完成"环境搭建 → 冒烟 → 全量回归 → 报告"全流程：

1. **服务容器**：job 级拉起 MySQL 8 + Redis 7，随 job 创建销毁，零残留
2. **环境初始化**：导入 RuoYi 建表 SQL + 定时任务 SQL，执行 UPDATE 关闭验证码（与 conftest 的环境契约校验对应）
3. **构建被测系统**：Maven 打包 springboot2 分支后端，`nohup java -jar` 启动后轮询 `/captchaImage` 等就绪
4. **冒烟优先**：`pytest -m smoke`（登录 + 认证边界），失败即止不浪费时间跑全量
5. **全量回归**：67 条用例（含落库断言与缺陷探测）
6. **报告制品**：Allure generate 后上传 Artifacts，失败另存后端启动日志便于排查

配置见 [.github/workflows/ci.yml](.github/workflows/ci.yml)。

## 规划中

角色/用户模块改造为 fixture 自清理模式（消除链式顺序依赖）、部门 / 字典 / 菜单模块用例、pytest-xdist 并行执行、Allure 报告发布到 GitHub Pages。
