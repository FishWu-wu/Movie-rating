# movie_search/views.py

from django.shortcuts import render
from django.conf import settings
from .hbase_utils import get_movies_table, get_ratings_table, pad_id
import re  # 用于更灵活的模糊匹配，如果需要


def search_movies_view(request):
    search_query = request.GET.get('query', '').strip()
    results = []
    error_message = None

    if search_query:
        try:
            movies_table = get_movies_table()
            ratings_table = get_ratings_table()

            # --- 1. 模糊查询电影名称 ---
            # 扫描所有电影，并在Python中进行模糊匹配
            # 注意: 对于超大数据集，这种全表扫描在生产环境不推荐，应结合Elasticsearch等
            matched_movies_info = []
            print(f"Scanning '{settings.HBASE_MOVIES_TABLE}' for query: '{search_query}'")

            # 使用happybase的scan方法，可以迭代所有行
            # 注意：这里没有使用batch_size，因为我们是迭代器，happybase会自动处理内部批次
            for row_key_bytes, data_bytes in movies_table.scan():
                movie_id = row_key_bytes.decode('utf-8')
                title = data_bytes.get(b'details:title', b'').decode('utf-8')
                genres = data_bytes.get(b'details:genres', b'').decode('utf-8')

                # 简单的不区分大小写的模糊匹配
                if search_query.lower() in title.lower():
                    matched_movies_info.append({
                        'movie_id': movie_id,
                        'title': title,
                        'genres': genres
                    })

            print(f"Found {len(matched_movies_info)} matching movies for '{search_query}'")

            # --- 2. 为每个匹配的电影计算平均分和评分人数 ---
            for movie_info in matched_movies_info:
                current_movie_id = movie_info['movie_id']

                total_rating = 0.0
                rating_count = 0

                # 构建用于范围扫描的行键
                # ratings表的行键是 userId_movieId
                # 我们需要找到所有以 _current_movie_id 结尾的行
                # 实际上，更准确的范围是 '000000000_current_movie_id' 到 '999999999_current_movie_id'
                # 但是因为userId是9位，所以我们可以使用更通用的范围

                # happybase的scan方法可以接受row_start和row_stop
                # 注意：这里row_stop需要是下一个可能的row_key的开始，才能包含所有目标row_key
                # 例如，如果movie_id是'000000001'，则扫描范围是 '000000000_000000001' 到 '999999999_000000001'
                # 但是，happybase的row_stop是排他性的，所以我们需要构造一个稍微大一点的结束键
                # 考虑到用户ID是9位数字，我们可以这样构造范围：
                start_row_prefix = b'000000000_' + current_movie_id.encode('utf-8')
                # 结束行键通常是下一个可能的行键，以确保包含所有匹配项
                # 对于 userId_movieId 结构，我们可以通过简单地将 userId 部分增加到最大来覆盖
                end_row_prefix = b'999999999_' + current_movie_id.encode('utf-8') + b'\x00'  # 添加一个空字节确保包含所有

                print(
                    f"Scanning '{settings.HBASE_RATINGS_TABLE}' for movie_id: {current_movie_id} (Range: {start_row_prefix} to {end_row_prefix})")

                # HappyBase的scan方法，row_stop是排他性的
                for _, rating_data_bytes in ratings_table.scan(row_start=start_row_prefix, row_stop=end_row_prefix):
                    try:
                        rating_str = rating_data_bytes.get(b'info:rating', b'0.0').decode('utf-8')
                        total_rating += float(rating_str)
                        rating_count += 1
                    except ValueError:
                        print(f"Warning: Could not parse rating for movie {current_movie_id}: {rating_str}")

                avg_rating = total_rating / rating_count if rating_count > 0 else 0.0

                results.append({
                    'title': movie_info['title'],
                    'genres': movie_info['genres'],
                    'average_rating': f"{avg_rating:.2f}",
                    'rating_count': rating_count
                })

            # 按平均评分降序排列结果
            results.sort(key=lambda x: float(x['average_rating']), reverse=True)

        except Exception as e:
            error_message = f"查询HBase时发生错误: {e}. 请检查HBase Thrift Server是否运行，以及网络连接和配置。"
            print(error_message)

    context = {
        'search_query': search_query,
        'results': results,
        'error_message': error_message,
    }
    return render(request, 'movie_search/search.html', context)