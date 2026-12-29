-- ============================================================
-- 权限维度测试数据清理脚本（Navicat 整段粘贴直接运行，幂等可重复跑）
-- 用途：pytest testcases/test_permission.py 的受限用户经 API 删除后是软删（del_flag=2）
--      残留，本脚本按固定前缀 permtest / 权限测试角色 物理清除
-- 原则：模式匹配 + user_id>10 / role_id>10 保护系统数据（1=admin 2=普通角色，绝不误删）
-- ============================================================
use ruoyi;

-- 【预览】先看本次会清理哪些数据（结果页前两个标签）
SELECT user_id, user_name, del_flag
FROM sys_user
WHERE user_name LIKE 'permtest%' AND user_id > 10;

SELECT role_id, role_name, role_key
FROM sys_role
WHERE (role_name LIKE '权限测试角色%' OR role_key LIKE 'permtest:%') AND role_id > 10;

-- 【清理1】用户-角色关联表
DELETE ur FROM sys_user_role ur
JOIN sys_user u ON ur.user_id = u.user_id
WHERE u.user_name LIKE 'permtest%' AND u.user_id > 10;

-- 【清理2】用户主表（物理删除软删残留）
DELETE FROM sys_user
WHERE user_name LIKE 'permtest%' AND user_id > 10;

-- 【清理3】角色-菜单关联表
DELETE m FROM sys_role_menu m
JOIN sys_role r ON m.role_id = r.role_id
WHERE (r.role_name LIKE '权限测试角色%' OR r.role_key LIKE 'permtest:%') AND r.role_id > 10;

-- 【清理4】角色主表
DELETE FROM sys_role
WHERE (role_name LIKE '权限测试角色%' OR role_key LIKE 'permtest:%') AND role_id > 10;

-- 【复核】下面两个查询都应为 0 行
SELECT COUNT(*) AS 剩余测试用户
FROM sys_user WHERE user_name LIKE 'permtest%' AND user_id > 10;

SELECT COUNT(*) AS 剩余测试角色
FROM sys_role WHERE role_name LIKE '权限测试角色%' OR role_key LIKE 'permtest:%';
