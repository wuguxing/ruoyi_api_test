import json
import logging

import allure
import pymysql

from common.http_request import _mask_sensitive


class DbUtil:
    """数据库查询工具：供用例做落库级断言

    只提供查询能力——写操作必须走接口，测试代码直改数据等于
    既当裁判又当运动员，还会污染测试环境。
    """

    def __init__(self, db_config):
        self.conn = pymysql.connect(
            host=db_config["host"],
            port=db_config["port"],
            user=db_config["user"],
            password=db_config["password"],
            database=db_config["database"],
            charset=db_config.get("charset", "utf8mb4"),
            cursorclass=pymysql.cursors.DictCursor,  # 结果按"列名->值"的dict返回
            autocommit=True,
        )

    def query_one(self, sql, params=None):
        """查询单条记录，返回dict；无结果返回None"""
        with self.conn.cursor() as cursor:
            cursor.execute(sql, params or ())
            row = cursor.fetchone()
        self._trace(sql, params, row)
        return row

    def query_all(self, sql, params=None):
        """查询多条记录，返回dict列表"""
        with self.conn.cursor() as cursor:
            cursor.execute(sql, params or ())
            rows = cursor.fetchall()
        self._trace(sql, params, rows)
        return rows

    def _trace(self, sql, params, result):
        """把每次SQL查询写进日志和Allure报告，让数据层校验可观察"""
        detail = f"SQL: {sql}  参数: {params}  结果: {_mask_sensitive(result)}"
        logging.info(f"落库校验查询 -> {detail}")
        allure.attach(json.dumps({"sql": sql, "params": str(params),
                                  "result": json.loads(_mask_sensitive(result)) if result else None},
                                 ensure_ascii=False, indent=2, default=str),
                      "数据库校验查询", allure.attachment_type.JSON)

    def close(self):
        self.conn.close()

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()
