import tushare as ts
import pandas as pd
from sqlalchemy import create_engine, text
import datetime
import time
import numpy as np
import math
import logging
import sys

# 设置日志记录
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('daily_base_update.log'),
        logging.StreamHandler(sys.stdout)
    ]
)
logger = logging.getLogger()

# 设置tushare token
ts.set_token('aa5388c77aa253d9a65fca973a0b79c9182b810b7f5ec7caa317a2a4')
pro = ts.pro_api()

# 数据库配置
DB_HOST = 'localhost'
DB_USER = 'test'
DB_PASSWORD = '123456'
DB_NAME = 'stock'
TABLE_NAME = 'MADB_qfq'

# 创建数据库连接
engine = create_engine(
    f'mysql+mysqlconnector://{DB_USER}:{DB_PASSWORD}@{DB_HOST}/{DB_NAME}?charset=utf8',
    pool_recycle=3600
)

# 全局常量
MIN_START_DATE = '20200102'
MAX_RETRIES = 3
BATCH_SIZE = 100
LOOKBACK_DAYS = 90


def get_all_stock_codes():
    """获取所有A股股票代码"""
    for attempt in range(MAX_RETRIES):
        try:
            df = pro.stock_basic(exchange='', list_status='L', fields='ts_code')
            df['stock_code'] = df['ts_code'].str[:6]
            logger.info(f"成功获取 {len(df)} 只股票代码")
            return df['stock_code'].tolist()
        except Exception as e:
            logger.warning(f"获取股票代码失败(尝试 {attempt + 1}/{MAX_RETRIES}): {str(e)}")
            time.sleep(5)
    logger.error("无法获取股票代码列表")
    return []


def get_trade_dates(start_date, end_date):
    """获取交易日列表"""
    for attempt in range(MAX_RETRIES):
        try:
            df = pro.trade_cal(exchange='', start_date=start_date, end_date=end_date, is_open='1')
            if not df.empty:
                return sorted(df['cal_date'].tolist())
            return []
        except Exception as e:
            logger.warning(f"获取交易日历失败(尝试 {attempt + 1}/{MAX_RETRIES}): {str(e)}")
            time.sleep(3)
    logger.error(f"无法获取 {start_date} 到 {end_date} 的交易日历")
    return []


def get_last_trade_date():
    """获取最近一个交易日"""
    today = datetime.datetime.now().strftime('%Y%m%d')
    dates = get_trade_dates(today, today)
    if dates:
        return dates[0]

    dates = get_trade_dates((datetime.datetime.now() - datetime.timedelta(days=7)).strftime('%Y%m%d'), today)
    return dates[-1] if dates else (datetime.datetime.now() - datetime.timedelta(days=1)).strftime('%Y%m%d')


def get_max_trade_date(stock_code):
    """获取数据库中最大交易日期"""
    try:
        with engine.connect() as conn:
            result = conn.execute(
                text(f"SELECT MAX(trade_date) AS max_date FROM {TABLE_NAME} WHERE stock_code = :stock_code"),
                {'stock_code': stock_code}
            )
            row = result.fetchone()
            return row[0] if row and row[0] else MIN_START_DATE
    except Exception as e:
        logger.error(f"获取最大交易日期失败({stock_code}): {str(e)}")
        return MIN_START_DATE


def calculate_moving_averages(df):
    """计算移动平均线"""
    if df.empty:
        return df

    df = df.sort_values('trade_date')

    df['MA5'] = df['close'].rolling(window=5, min_periods=1).mean()
    df['MA10'] = df['close'].rolling(window=10, min_periods=1).mean()
    df['MA20'] = df['close'].rolling(window=20, min_periods=1).mean()
    df['MA60'] = df['close'].rolling(window=60, min_periods=1).mean()
    df['MA89'] = df['close'].rolling(window=89, min_periods=1).mean()
    df['MA5_amount'] = df['amount'].rolling(window=5, min_periods=1).mean()

    return df


def calculate_jd_indicators(df):
    """计算角度指标JD"""
    if df.empty:
        return df

    df = df.sort_values('trade_date')

    for period in [5, 10, 20, 60]:
        ma_col = f'MA{period}'
        jd_col = f'JD{period}'

        df['prev_ma'] = df[ma_col].shift(1)
        df['ma_change_rate'] = np.where(
            (df['prev_ma'] != 0) & (~df['prev_ma'].isna()),
            (df[ma_col] / df['prev_ma'] - 1) * 100,
            np.nan
        )
        df[jd_col] = df['ma_change_rate'].apply(
            lambda x: math.atan(x) * (180 / math.pi) if not pd.isna(x) else np.nan
        )

    df['JD4L'] = df['JD5'] + df['JD10'] + df['JD20'] + df['JD60']
    df = df.drop(columns=['prev_ma', 'ma_change_rate'])

    return df


def calculate_madb_indicators(df):
    """计算DB、DB2和HT指标"""
    if df.empty:
        return df

    df = df.sort_values('trade_date')

    df['prev_MA5_amount'] = df['MA5_amount'].shift(1)
    df['DB'] = np.where(
        (df['prev_MA5_amount'] != 0) & (~df['prev_MA5_amount'].isna()),
        df['amount'] / df['prev_MA5_amount'],
        np.nan
    )
    df['prev_DB'] = df['DB'].shift(1)
    df['DB2'] = np.maximum(df['DB'], df['prev_DB'])
    df['HHV_H2'] = df['high'].rolling(window=2, min_periods=1).max()
    df['HT'] = (df['HHV_H2'] / df['close']) - 1
    df = df.drop(columns=['prev_MA5_amount', 'prev_DB', 'HHV_H2', 'MA5_amount'])

    return df


def fetch_stock_data(stock_code, start_date, end_date):
    """获取股票数据（带重试机制）"""
    ts_code = f"{stock_code}.SH" if stock_code.startswith('6') else f"{stock_code}.SZ"

    for attempt in range(MAX_RETRIES):
        try:
            df = ts.pro_bar(
                api=pro,
                ts_code=ts_code,
                adj='qfq',
                start_date=start_date,
                end_date=end_date,
                freq='D',
                asset='E',
                fields='ts_code,trade_date,open,high,low,close,vol,amount'
            )

            if df is not None and not df.empty:
                df['trade_date'] = pd.to_datetime(df['trade_date'], format='%Y%m%d')
                df['stock_code'] = stock_code
                return df

            logger.info(f"股票 {stock_code} 无数据 ({start_date} 到 {end_date})")
            return pd.DataFrame()
        except Exception as e:
            logger.warning(f"获取股票数据失败({stock_code}, 尝试 {attempt + 1}/{MAX_RETRIES}): {str(e)}")
            time.sleep(2)

    logger.error(f"无法获取股票 {stock_code} 的数据")
    return pd.DataFrame()


def update_stock_data(stock_code):
    """增量更新单只股票基础数据"""
    try:
        last_date_in_db = get_max_trade_date(stock_code)

        if isinstance(last_date_in_db, str):
            last_date = pd.to_datetime(last_date_in_db)
        else:
            last_date = last_date_in_db

        today = datetime.datetime.now().date()
        if last_date.date() >= today:
            logger.info(f"股票 {stock_code} 今日数据已存在，跳过更新")
            return True

        start_date = (last_date + datetime.timedelta(days=1)).strftime('%Y%m%d')
        end_date = get_last_trade_date()

        if start_date > end_date:
            logger.info(f"股票 {stock_code} 无新数据可更新")
            return True

        df_incremental = fetch_stock_data(stock_code, start_date, end_date)
        if df_incremental.empty:
            return True

        with engine.connect() as conn:
            hist_start_date = (last_date - datetime.timedelta(days=LOOKBACK_DAYS)).strftime('%Y-%m-%d')
            hist_df = pd.read_sql(
                text(f"""
                    SELECT * FROM {TABLE_NAME} 
                    WHERE stock_code = :stock_code 
                    AND trade_date >= :hist_start_date
                    ORDER BY trade_date
                """),
                conn,
                params={'stock_code': stock_code, 'hist_start_date': hist_start_date}
            )

        if not hist_df.empty:
            df_combined = pd.concat([hist_df, df_incremental], ignore_index=True)
        else:
            df_combined = df_incremental.copy()

        df_combined = df_combined.sort_values('trade_date')
        df_combined = df_combined.drop_duplicates(subset=['trade_date'], keep='last')

        df_combined = calculate_moving_averages(df_combined)
        df_combined = calculate_jd_indicators(df_combined)
        df_combined = calculate_madb_indicators(df_combined)

        df_new_data = df_combined[df_combined['trade_date'] > last_date]
        if df_new_data.empty:
            logger.info(f"股票 {stock_code} 无新数据可写入")
            return True

        df_new_data = df_new_data[[
            'stock_code', 'trade_date', 'open', 'close', 'high', 'low',
            'volume', 'amount', 'MA5', 'MA10', 'MA20', 'MA60', 'MA89',
            'JD5', 'JD10', 'JD20', 'JD60', 'JD4L',
            'DB', 'DB2', 'HT'
        ]]

        df_new_data.to_sql(
            name=TABLE_NAME,
            con=engine,
            if_exists='append',
            index=False,
            method='multi'
        )

        logger.info(f"股票 {stock_code} 基础数据更新成功，新增 {len(df_new_data)} 条")
        return True
    except Exception as e:
        logger.error(f"更新股票 {stock_code} 基础数据失败: {str(e)}")
        import traceback
        logger.error(traceback.format_exc())
        return False


def daily_base_update():
    """每日基础数据更新任务"""
    logger.info("=" * 50)
    logger.info("开始每日基础数据增量更新")
    start_time = time.time()

    stock_codes = get_all_stock_codes()
    if not stock_codes:
        logger.error("无法获取股票代码列表，更新终止")
        return

    logger.info(f"共获取 {len(stock_codes)} 只股票代码")

    success_count = 0
    fail_count = 0

    for i, code in enumerate(stock_codes):
        try:
            if update_stock_data(code):
                success_count += 1
            else:
                fail_count += 1

            if (i + 1) % 100 == 0:
                time.sleep(60)
                logger.info(f"已处理 {i + 1}/{len(stock_codes)} 只股票")
            else:
                time.sleep(1)

        except Exception as e:
            logger.error(f"处理股票 {code} 时发生错误: {str(e)}")
            fail_count += 1

    elapsed_time = time.time() - start_time
    logger.info(f"基础数据更新完成! 成功: {success_count}, 失败: {fail_count}, 耗时: {elapsed_time:.2f}秒")
    logger.info("=" * 50)


if __name__ == '__main__':
    daily_base_update()