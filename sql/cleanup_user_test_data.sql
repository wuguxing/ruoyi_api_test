-- ============================================================
-- 用户模块测试数据清理脚本（Navicat 整段粘贴直接运行，幂等可重复跑）
-- 用途：pytest test_user.py / test_permission.py 的正向与探测用例会产生用户数据，
--      经 API 删除后是软删（del_flag=2）残留，本脚本按固定前缀物理清除
-- 原则：模式匹配 + user_id>10 保护系统数据（user_id=1=admin，绝不误删）
-- ============================================================
use ruoyi;

-- 【预览】先看本次会清理哪些用户（结果页第1个标签）
SELECT user_id, user_name, del_flag
FROM sys_user
WHERE (user_name LIKE 'test%' OR user_name LIKE 'probe%') AND user_id > 10;

-- 【清理1】用户-角色关联表
DELETE ur FROM sys_user_role ur
JOIN sys_user u ON ur.user_id = u.user_id
WHERE (u.user_name LIKE 'test%' OR u.user_name LIKE 'probe%') AND u.user_id > 10;

-- 【清理2】用户-岗位关联表
DELETE up FROM sys_user_post up
JOIN sys_user u ON up.user_id = u.user_id
WHERE (u.user_name LIKE 'test%' OR u.user_name LIKE 'probe%') AND u.user_id > 10;

-- 【清理3】用户主表（物理删除软删残留）
DELETE FROM sys_user
WHERE (user_name LIKE 'test%' OR user_name LIKE 'probe%') AND user_id > 10;

-- 【复核】应为 0 行
SELECT COUNT(*) AS 剩余测试用户
FROM sys_user
WHERE (user_name LIKE 'test%' OR user_name LIKE 'probe%') AND user_id > 10;
