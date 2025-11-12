# movie_search/hbase_utils.py

import happybase
from django.conf import settings
import threading

# 使用线程局部存储来为每个线程维护一个连接池实例
# 这样可以避免在多线程环境下共享ConnectionPool实例可能导致的问题
_connection_pool_local = threading.local()

def get_hbase_connection_pool():
    """
    获取HBase连接池实例。
    每个线程会有一个独立的连接池实例。
    """
    if not hasattr(_connection_pool_local, "pool"):
        try:
            _connection_pool_local.pool = happybase.ConnectionPool(
                size=3,  # 连接池大小，根据并发请求量调整
                host=settings.HBASE_HOST,
                port=settings.HBASE_PORT,
                timeout=None # 避免在长时间操作时连接超时
            )
            print(f"HBase ConnectionPool created for thread {threading.current_thread().name}")
        except Exception as e:
            print(f"Failed to create HBase ConnectionPool: {e}")
            raise
    return _connection_pool_local.pool

def get_hbase_table(table_name):
    """
    从连接池中获取一个连接，并返回指定表的实例。
    使用 'with' 语句确保连接在使用后返回到池中。
    """
    pool = get_hbase_connection_pool()
    with pool.connection() as connection:
        return connection.table(table_name)

def get_movies_table():
    return get_hbase_table(settings.HBASE_MOVIES_TABLE)

def get_ratings_table():
    return get_hbase_table(settings.HBASE_RATINGS_TABLE)

def pad_id(id_str):
    """
    将ID字符串补零到固定长度 (9位)，与导入脚本保持一致。
    """
    return f"{int(id_str):09d}"