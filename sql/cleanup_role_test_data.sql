-- ============================================================
-- 角色模块测试数据清理脚本（Navicat 整段粘贴直接运行，幂等可重复跑）
-- 用途：pytest test_role.py 每次运行会产生一条"测试角色"及其菜单关联，重跑前清理
-- 原则：模式匹配 + role_id>10 保护系统角色（1=超级管理员 2=普通角色，绝不误删）
-- ============================================================
use ruoyi;

-- 【预览】先看本次会清理哪些角色（结果页第1个标签）
SELECT role_id, role_name, role_key
FROM sys_role
WHERE (role_name LIKE '测试角色%' OR role_key LIKE 'test:%')
  AND role_id > 10;

-- 【清理1】角色-菜单关联表
DELETE m FROM sys_role_menu m
JOIN sys_role r ON m.role_id = r.role_id
WHERE (r.role_name LIKE '测试角色%' OR r.role_key LIKE 'test:%') AND r.role_id > 10;

-- 【清理2】角色-用户关联表（防御性）
DELETE ur FROM sys_user_role ur
JOIN sys_role r ON ur.role_id = r.role_id
WHERE (r.role_name LIKE '测试角色%' OR r.role_key LIKE 'test:%') AND r.role_id > 10;

-- 【清理3】角色主表
DELETE FROM sys_role
WHERE (role_name LIKE '测试角色%' OR role_key LIKE 'test:%') AND role_id > 10;

-- 【清理4】孤儿菜单关联（历史手动删主表留下的残留）
DELETE FROM sys_role_menu
WHERE role_id NOT IN (SELECT role_id FROM sys_role);

-- 【复核】消息页各 DELETE 的"受影响行数"+ 下面两个查询应为 0 行
SELECT COUNT(*) AS 剩余测试角色
FROM sys_role WHERE role_name LIKE '测试角色%' OR role_key LIKE 'test:%';

SELECT COUNT(*) AS 孤儿菜单关联
FROM sys_role_menu m
LEFT JOIN sys_role r ON m.role_id = r.role_id WHERE r.role_id IS NULL;
