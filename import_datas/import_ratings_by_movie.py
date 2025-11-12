import csv
import happybase
import os
import sys
import time
import threading

# --- HBase 配置 ---
# 请根据你的HBase Thrift Server实际配置修改
HBASE_HOST = '192.168.100.100'
HBASE_PORT = 9090
TABLE_NAME = 'ratings_by_movie'
BATCH_SIZE = 1000  # 每次批量提交的行数，可以根据性能调整

# --- CSV 文件路径 ---
CSV_FILE_PATH = 'ml-25m/ratings.csv'

# 使用线程局部存储来为每个线程维护一个连接池实例
_connection_pool_local = threading.local()


def get_hbase_connection_pool():
    """
    获取HBase连接池实例。
    每个线程会有一个独立的连接池实例。
    """
    if not hasattr(_connection_pool_local, "pool"):
        try:
            _connection_pool_local.pool = happybase.ConnectionPool(
                size=5,  # 连接池大小，根据并发请求量调整
                host=HBASE_HOST,
                port=HBASE_PORT,
                timeout=None
            )
            print(f"HBase ConnectionPool created for thread {threading.current_thread().name}")
        except Exception as e:
            print(f"Failed to create HBase ConnectionPool: {e}")
            raise
    return _connection_pool_local.pool


def pad_id(id_str, length=9):
    """
    将ID字符串补零到固定长度。
    """
    try:
        return f"{int(id_str):0{length}d}"
    except ValueError:
        print(f"Warning: Could not convert '{id_str}' to integer for padding.")
        return id_str  # 返回原始字符串，可能导致RowKey不一致


def import_data():
    print(f"--- 开始导入数据到 HBase 表: {TABLE_NAME} ---")
    print(f"HBase Thrift Server: {HBASE_HOST}:{HBASE_PORT}")
    print(f"CSV 文件路径: {CSV_FILE_PATH}")

    if not os.path.exists(CSV_FILE_PATH):
        print(f"错误: CSV文件 '{CSV_FILE_PATH}' 不存在。请检查路径。")
        sys.exit(1)

    pool = get_hbase_connection_pool()

    # 使用 with 语句确保连接在使用后返回到池中
    with pool.connection() as connection:
        table = connection.table(TABLE_NAME)

        # 使用 HappyBase 的批处理功能，提高写入效率
        batch = table.batch(batch_size=BATCH_SIZE)

        start_time = time.time()
        row_count = 0

        try:
            with open(CSV_FILE_PATH, 'r', encoding='utf-8') as csv_file:
                reader = csv.reader(csv_file)
                header = next(reader)  # 跳过CSV文件头

                # 查找列的索引
                try:
                    user_id_idx = header.index('userId')
                    movie_id_idx = header.index('movieId')
                    rating_idx = header.index('rating')
                    timestamp_idx = header.index('timestamp')
                except ValueError as e:
                    print(f"CSV文件头缺少必要列: {e}")
                    sys.exit(1)

                for i, row in enumerate(reader):
                    if not row:  # 跳过空行
                        continue

                    try:
                        user_id = row[user_id_idx]
                        movie_id = row[movie_id_idx]
                        rating = row[rating_idx]
                        timestamp = row[timestamp_idx]

                        # 构造 RowKey: movieId_userId
                        # 确保 movieId 和 userId 都补零到固定长度，以保证字典序排序的正确性
                        padded_movie_id = pad_id(movie_id)
                        padded_user_id = pad_id(user_id)

                        row_key = f"{padded_movie_id}_{padded_user_id}".encode('utf-8')

                        # 准备要写入HBase的数据
                        data = {
                            b'info:rating': str(rating).encode('utf-8'),
                            b'info:timestamp': str(timestamp).encode('utf-8')
                        }

                        batch.put(row_key, data)
                        row_count += 1

                        if row_count % BATCH_SIZE == 0:
                            print(f"已处理并批量写入 {row_count} 行数据...")

                    except IndexError:
                        print(f"警告: CSV行 {i + 2} (基于1) 数据不完整，跳过。行内容: {row}")
                    except Exception as e:
                        print(f"处理行 {i + 2} (基于1) 时发生未知错误: {e}. 行内容: {row}")

                batch.send()  # 发送剩余的批量数据
                end_time = time.time()

                print(f"\n--- 数据导入完成！---")
                print(f"总共导入 {row_count} 行数据到表 '{TABLE_NAME}'。")
                print(f"总耗时: {end_time - start_time:.2f} 秒。")

        except Exception as e:
            print(f"读取CSV文件或HBase写入时发生错误: {e}")
            sys.exit(1)


if __name__ == "__main__":
    import_data()