import pandas as pd
import happybase
import csv
import time
import os

# --- 配置信息 ---
HBASE_HOST = '192.168.100.100'  # HBase Thrift Server 的主机名或IP地址
HBASE_PORT = 9090  # HBase Thrift Server 的端口 (默认9090)

# 数据集文件路径 (请根据你的实际情况修改)
# 假设 ml-25m 文件夹在当前脚本的同级目录下
DATASET_DIR = 'ml-25m'
MOVIES_CSV_PATH = os.path.join(DATASET_DIR, 'movies.csv')
RATINGS_CSV_PATH = os.path.join(DATASET_DIR, 'ratings.csv')

MOVIES_TABLE_NAME = 'movies'
RATINGS_TABLE_NAME = 'ratings'


# --- 连接HBase ---
def get_hbase_connection():
    """建立并返回HBase连接"""
    try:
        # timeout=None 避免在长时间操作时连接超时
        connection = happybase.Connection(host=HBASE_HOST, port=HBASE_PORT, timeout=None)
        connection.open()
        print(f"成功连接到 HBase at {HBASE_HOST}:{HBASE_PORT}")
        return connection
    except Exception as e:
        print(f"连接 HBase 失败: {e}")
        print("请确保 HBase Thrift Server 正在运行 (例如，执行 'hbase thrift start' 命令)。")
        exit(1)


# --- 导入电影数据 ---
def import_movies(connection):
    """从 movies.csv 导入数据到 HBase 的 movies 表"""
    print(f"\n--- 正在导入数据到 '{MOVIES_TABLE_NAME}' 表 ---")
    table = connection.table(MOVIES_TABLE_NAME)
    # 使用批量写入，提高效率。batch_size 可以根据实际情况调整。
    batch = table.batch(batch_size=1000)

    start_time = time.time()
    count = 0

    try:
        # 使用 csv 模块逐行读取，避免一次性加载大文件到内存
        with open(MOVIES_CSV_PATH, 'r', encoding='utf-8') as f:
            reader = csv.reader(f)
            header = next(reader)  # 跳过CSV文件的标题行

            for row in reader:
                try:
                    movie_id = row[0]
                    title = row[1]
                    genres = row[2]

                    # 将 movie_id 补零到固定长度，例如 9 位，确保字典序排序正确
                    # 假设最大 movieId 不会超过 999,999,999
                    padded_movie_id = f"{int(movie_id):09d}"

                    row_key = padded_movie_id.encode('utf-8')  # Row Key 必须是字节类型

                    # 准备要写入的数据，列名也必须是字节类型
                    batch.put(row_key, {
                        b'details:title': title.encode('utf-8'),
                        b'details:genres': genres.encode('utf-8')
                    })
                    count += 1
                    if count % 10000 == 0:
                        print(f"已处理 {count} 部电影...")
                except IndexError:
                    print(f"警告: 跳过 movies.csv 中格式错误的行: {row}")
                except ValueError as ve:
                    print(f"警告: 跳过 movies.csv 中因值错误导致的问题行: {ve} 在行: {row}")
            batch.send()  # 发送批次中剩余的所有数据

        end_time = time.time()
        print(f"成功导入 {count} 部电影，耗时 {end_time - start_time:.2f} 秒。")
    except FileNotFoundError:
        print(f"错误: 未找到文件 '{MOVIES_CSV_PATH}'。请检查路径是否正确。")
    except Exception as e:
        print(f"导入电影数据时发生错误: {e}")


# --- 导入评分数据 ---
def import_ratings(connection):
    """从 ratings.csv 导入数据到 HBase 的 ratings 表"""
    print(f"\n--- 正在导入数据到 '{RATINGS_TABLE_NAME}' 表 ---")
    table = connection.table(RATINGS_TABLE_NAME)
    # 评分数据量大，可以尝试更大的 batch_size
    batch = table.batch(batch_size=5000)

    start_time = time.time()
    count = 0

    try:
        with open(RATINGS_CSV_PATH, 'r', encoding='utf-8') as f:
            reader = csv.reader(f)
            header = next(reader)  # 跳过CSV文件的标题行

            for row in reader:
                try:
                    user_id = row[0]
                    movie_id = row[1]
                    rating = row[2]
                    timestamp = row[3]

                    # 将 user_id 和 movie_id 补零到固定长度，例如 9 位
                    padded_user_id = f"{int(user_id):09d}"
                    padded_movie_id = f"{int(movie_id):09d}"

                    # 组合成复合行键
                    row_key = f"{padded_user_id}_{padded_movie_id}".encode('utf-8')

                    batch.put(row_key, {
                        b'info:rating': rating.encode('utf-8'),
                        b'info:timestamp': timestamp.encode('utf-8')
                    })
                    count += 1
                    if count % 100000 == 0:  # 每处理10万条评分打印一次进度
                        print(f"已处理 {count} 条评分...")
                except IndexError:
                    print(f"警告: 跳过 ratings.csv 中格式错误的行: {row}")
                except ValueError as ve:
                    print(f"警告: 跳过 ratings.csv 中因值错误导致的问题行: {ve} 在行: {row}")
            batch.send()  # 发送批次中剩余的所有数据

        end_time = time.time()
        print(f"成功导入 {count} 条评分，耗时 {end_time - start_time:.2f} 秒。")
    except FileNotFoundError:
        print(f"错误: 未找到文件 '{RATINGS_CSV_PATH}'。请检查路径是否正确。")
    except Exception as e:
        print(f"导入评分数据时发生错误: {e}")


# --- 主程序入口 ---
if __name__ == "__main__":
    connection = get_hbase_connection()
    if connection:
        try:
            import_movies(connection)
            import_ratings(connection)
        finally:
            connection.close()
            print("HBase 连接已关闭。")