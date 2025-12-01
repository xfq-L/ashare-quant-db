import tushare as ts
import pandas as pd
from sqlalchemy import create_engine, text
import time
import numpy as np
import math
import datetime
import os
import logging
import traceback



# 设置日志记录
def setup_logger():
    logger = logging.getLogger('stock_data_updater')
    logger.setLevel(logging.INFO)

    # 创建文件处理器
    log_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'logs')
    os.makedirs(log_dir, exist_ok=True)
    log_file = os.path.join(log_dir, f"update_log_{datetime.date.today().strftime('%Y%m%d')}.log")

    file_handler = logging.FileHandler(log_file)
    file_handler.setLevel(logging.INFO)

    # 创建控制台处理器
    console_handler = logging.StreamHandler()
    console_handler.setLevel(logging.INFO)

    # 创建格式化器
    formatter = logging.Formatter('%(asctime)s - %(name)s - %(levelname)s - %(message)s')
    file_handler.setFormatter(formatter)
    console_handler.setFormatter(formatter)

    # 添加处理器到日志器
    logger.addHandler(file_handler)
    logger.addHandler(console_handler)

    return logger


# 初始化日志
logger = setup_logger()

# 设置tushare token
ts.set_token('aa5388c77aa253d9a65fca973a0b79c9182b810b7f5ec7caa317a2a4')
pro = ts.pro_api()

# 数据库配置
DB_HOST = '47.120.17.60'
DB_USER = 'test'
DB_PASSWORD = '123456'
DB_NAME = 'stock'
TABLE_NAME = 'HT_qfq'

# 创建数据库连接
engine = create_engine(
    f'mysql+mysqlconnector://{DB_USER}:{DB_PASSWORD}@{DB_HOST}/{DB_NAME}?charset=utf8'
)


# 获取所有A股股票代码（六位字符串）
def get_stock_codes():
    try:
        df = pro.stock_basic(exchange='', list_status='L', fields='ts_code')
        df['stock_code'] = df['ts_code'].str[:6]
        logger.info(f"获取到 {len(df)} 只A股股票代码")
        return df['stock_code'].tolist()
    except Exception as e:
        logger.error(f"获取股票代码失败: {str(e)}")
        return []


# 获取最近N天的历史数据（用于计算指标）
def get_recent_data(stock_code, days=90):
    """从数据库获取指定股票最近N天的历史数据"""
    try:
        query = f"""
            SELECT * 
            FROM {TABLE_NAME} 
            WHERE stock_code = '{stock_code}'
            ORDER BY trade_date DESC 
            LIMIT {days}
        """
        df = pd.read_sql(query, engine)

        if not df.empty:
            # 确保数据类型正确
            df['trade_date'] = pd.to_datetime(df['trade_date']).dt.date
            logger.info(f"获取股票 {stock_code} 最近 {len(df)} 天历史数据")
        else:
            logger.info(f"股票 {stock_code} 无历史数据")

        return df
    except Exception as e:
        logger.error(f"获取股票 {stock_code} 历史数据失败: {str(e)}")
        return pd.DataFrame()


# 计算移动平均线
def calculate_moving_averages(df):
    if df.empty:
        return df

    # 确保按日期升序排列
    df = df.sort_values('trade_date')

    # 计算各周期移动平均（收盘价）
    df['MA5'] = df['close'].rolling(window=5, min_periods=1).mean()
    df['MA10'] = df['close'].rolling(window=10, min_periods=1).mean()
    df['MA20'] = df['close'].rolling(window=20, min_periods=1).mean()
    df['MA60'] = df['close'].rolling(window=60, min_periods=1).mean()
    df['MA89'] = df['close'].rolling(window=89, min_periods=1).mean()

    # 计算成交额的5日移动平均（用于DB指标）
    df['MA5_amount'] = df['amount'].rolling(window=5, min_periods=1).mean()

    return df


# 计算角度指标JD
def calculate_jd_indicators(df):
    if df.empty:
        return df

    # 确保按日期升序排列
    df = df.sort_values('trade_date')

    # 计算各JD指标
    for period in [5, 10, 20, 60]:
        ma_col = f'MA{period}'
        jd_col = f'JD{period}'

        # 计算MA的变化率
        df['prev_ma'] = df[ma_col].shift(1)

        # 计算变化率：(当前MA / 前一日MA - 1) * 100
        df['ma_change_rate'] = np.where(
            (df['prev_ma'] != 0) & (~df['prev_ma'].isna()),
            (df[ma_col] / df['prev_ma'] - 1) * 100,
            np.nan
        )

        # 计算角度：arctan(变化率) * (180/π)
        df[jd_col] = df['ma_change_rate'].apply(
            lambda x: math.atan(x) * (180 / math.pi) if not pd.isna(x) else np.nan
        )

    # 计算JD4L = JD5 + JD10 + JD20 + JD60
    df['JD4L'] = df['JD5'] + df['JD10'] + df['JD20'] + df['JD60']

    # 清理临时列
    df = df.drop(columns=['prev_ma', 'ma_change_rate'])

    return df


# 计算TOPRANGE指标（增量优化版）
def calculate_top_range(df, all_close=None):
    """计算TOPRANGE指标，支持增量更新"""
    if df.empty:
        return df

    # 确保按日期升序排列
    df = df.sort_values('trade_date')

    # 如果是增量计算，使用完整的收盘价序列
    if all_close is not None:
        # 将新数据追加到历史数据
        combined_close = all_close + df['close'].tolist()

        # 只计算最后一天（新增日）的TOPRANGE
        top_range = []
        for i in range(len(df)):
            # 当前收盘价在完整序列中的位置
            idx = len(all_close) + i
            current_close = combined_close[idx]

            # 向前查找第一个更高的收盘价
            j = idx - 1
            while j >= 0:
                if combined_close[j] > current_close:
                    break
                j -= 1

            # 计算TOPRANGE值
            top_range_value = idx - j
            top_range.append(top_range_value)

        df['TOPRANGE'] = top_range
    else:
        # 完整计算（首次使用）
        max_vals = df['close'].expanding(min_periods=1).max()
        top_range = []

        for i in range(len(df)):
            current_close = df['close'].iloc[i]
            j = i
            while j >= 0:
                if df['close'].iloc[j] > current_close:
                    break
                j -= 1

            top_range_value = i - j
            top_range.append(top_range_value)

        df['TOPRANGE'] = top_range

    return df


# 计算DB、DB2和HT指标
def calculate_madb_indicators(df):
    if df.empty:
        return df

    # 确保按日期升序排列
    df = df.sort_values('trade_date')

    # 计算DB指标：DB(t) = amount(t) / MA5_amount(t-1)
    df['prev_MA5_amount'] = df['MA5_amount'].shift(1)

    # 计算DB
    df['DB'] = np.where(
        (df['prev_MA5_amount'] != 0) & (~df['prev_MA5_amount'].isna()),
        df['amount'] / df['prev_MA5_amount'],
        np.nan
    )

    # 计算DB2：DB2(t) = max(DB(t), DB(t-1))
    df['prev_DB'] = df['DB'].shift(1)
    df['DB2'] = np.maximum(df['DB'], df['prev_DB'])

    # 计算HT：HT(t) = (HHV(H,2) / close(t)) - 1
    df['HHV_H2'] = df['high'].rolling(window=2, min_periods=1).max()
    df['HT'] = (df['HHV_H2'] / df['close']) - 1

    # 清理临时列
    df = df.drop(columns=['prev_MA5_amount', 'prev_DB', 'HHV_H2', 'MA5_amount'])

    return df


# 获取股票完整收盘价历史（用于TOPRANGE计算）
def get_full_close_history(stock_code):
    """获取指定股票所有历史收盘价（按日期升序）"""
    try:
        query = f"""
            SELECT trade_date, close 
            FROM {TABLE_NAME} 
            WHERE stock_code = '{stock_code}'
            ORDER BY trade_date ASC
        """
        df = pd.read_sql(query, engine)

        if not df.empty:
            logger.info(f"获取股票 {stock_code} 共 {len(df)} 天收盘价历史")
            return df['close'].tolist()
        else:
            logger.info(f"股票 {stock_code} 无收盘价历史")
            return []
    except Exception as e:
        logger.error(f"获取股票 {stock_code} 收盘价历史失败: {str(e)}")
        return []


# 增量更新函数
def incremental_update():
    """增量更新前一天的数据"""
    start_time = time.time()
    logger.info("=" * 50)
    logger.info("开始执行增量更新")

    # 计算前一天日期
    today = datetime.date.today()
    prev_day = today - datetime.timedelta(days=1)
    prev_day_str = prev_day.strftime('%Y%m%d')
    logger.info(f"更新日期: {prev_day_str}")

    # 获取所有股票代码
    stock_codes = get_stock_codes()
    if not stock_codes:
        logger.error("未获取到股票代码，终止更新")
        return

    total_count = len(stock_codes)
    success_count = 0
    skip_count = 0
    error_count = 0

    # 遍历所有股票
    for idx, code in enumerate(stock_codes):
        try:
            # 根据代码前缀选择交易所
            ts_code = f"{code}.SH" if code.startswith('6') else f"{code}.SZ"

            # 检查是否已存在该日数据
            check_query = f"""
                SELECT COUNT(*) 
                FROM {TABLE_NAME} 
                WHERE stock_code = '{code}' 
                AND trade_date = '{prev_day}'
            """
            with engine.connect() as conn:
                result = conn.execute(text(check_query))
                count = result.scalar()

            if count > 0:
                logger.info(f"股票 {code} 的 {prev_day} 数据已存在，跳过")
                skip_count += 1
                continue

            # 获取前一天数据
            logger.info(f"({idx + 1}/{total_count}) 处理股票 {code}...")
            df_new = ts.pro_bar(
                api=pro,
                ts_code=ts_code,
                adj='qfq',
                start_date=prev_day_str,
                end_date=prev_day_str,
                freq='D',
                asset='E',
                fields='ts_code,trade_date,open,high,low,close,vol,amount'
            )

            if df_new is None or df_new.empty:
                logger.info(f"股票 {code} 无 {prev_day} 数据，跳过")
                skip_count += 1
                continue

            # 处理数据格式
            df_new['trade_date'] = pd.to_datetime(df_new['trade_date'], format='%Y%m%d').dt.date
            df_new['stock_code'] = code

            # 获取最近90天历史数据（用于计算指标）
            df_hist = get_recent_data(code, days=90)

            # 合并历史数据和新数据
            if not df_hist.empty:
                # 保留历史数据中不包含新日期的部分
                df_hist = df_hist[df_hist['trade_date'] < prev_day]

                # 合并数据
                df_combined = pd.concat([df_hist, df_new], ignore_index=True)
            else:
                df_combined = df_new.copy()

            # 获取完整收盘价历史（用于TOPRANGE计算）
            full_close_history = get_full_close_history(code)

            # 计算指标
            df_combined = calculate_moving_averages(df_combined)
            df_combined = calculate_jd_indicators(df_combined)
            df_combined = calculate_top_range(df_combined, all_close=full_close_history)
            df_combined = calculate_madb_indicators(df_combined)

            # 只保留新日期的数据
            df_new = df_combined[df_combined['trade_date'] == prev_day].copy()

            if df_new.empty:
                logger.warning(f"股票 {code} 处理后无 {prev_day} 数据，跳过")
                skip_count += 1
                continue

            # 选择需要的列
            df_new = df_new[['stock_code', 'trade_date', 'open', 'close', 'high', 'low',
                             'vol', 'amount', 'MA5', 'MA10', 'MA20', 'MA60', 'MA89',
                             'JD5', 'JD10', 'JD20', 'JD60', 'JD4L', 'TOPRANGE',
                             'DB', 'DB2', 'HT']]
            df_new = df_new.rename(columns={'vol': 'volume'})

            # 存入数据库
            df_new.to_sql(
                name=TABLE_NAME,
                con=engine,
                if_exists='append',
                index=False,
                method='multi'
            )

            logger.info(f"成功写入 {code} 的 {prev_day} 数据")
            success_count += 1

            # 控制请求频率
            time.sleep(0.1)

        except Exception as e:
            error_count += 1
            logger.error(f"处理 {code} 时出错: {str(e)}")
            logger.error(traceback.format_exc())
            time.sleep(1)  # 出错后稍作等待

    # 统计信息
    elapsed = time.time() - start_time
    logger.info(f"更新完成! 总计: {total_count}, 成功: {success_count}, 跳过: {skip_count}, 失败: {error_count}")
    logger.info(f"耗时: {elapsed:.2f}秒")
    logger.info("=" * 50)


if __name__ == '__main__':
    try:
        incremental_update()
    except Exception as e:
        logger.error(f"增量更新执行失败: {str(e)}")
        logger.error(traceback.format_exc())
