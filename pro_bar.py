import tushare as ts
import pandas as pd
from sqlalchemy import create_engine
from sqlalchemy import text
import time
import logging
import os
import platform
import sys

# 根据操作系统设置日志路径
if platform.system() == 'Windows':
    log_dir = os.path.join(os.getcwd(), 'logs')
    log_file = os.path.join(log_dir, 'stock_historical_update.log')
else:
    log_dir = '/var/log'
    log_file = '/var/log/stock_historical_update.log'

# 确保日志目录存在
if not os.path.exists(log_dir):
    try:
        os.makedirs(log_dir)
    except OSError as e:
        print(f"无法创建日志目录 {log_dir}: {e}")
        log_dir = os.getcwd()
        log_file = os.path.join(log_dir, 'stock_historical_update.log')

# 配置日志记录
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler(log_file),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)
logger.info(f"日志文件路径: {log_file}")

# 设置tushare token
ts.set_token('aa5388c77aa253d9a65fca973a0b79c9182b810b7f5ec7caa317a2a4')
pro = ts.pro_api(timeout=30)  # 增加超时时间


# 获取所有A股股票代码（六位字符串）
def get_stock_codes():
    try:
        df = pro.stock_basic(exchange='', list_status='L', fields='ts_code')
        df['stock_code'] = df['ts_code'].str.split('.').str[0]  # 提取六位代码（如"600000"）
        return df['stock_code'].tolist()
    except Exception as e:
        logger.error(f"获取股票代码失败: {str(e)}")
        return []


# 数据库配置
DB_HOST = '47.120.17.60'
DB_USER = 'test'
DB_PASSWORD = '123456'
DB_NAME = 'stock'
TABLE_NAME = 'stock_qfq'

# 创建数据库连接
try:
    engine = create_engine(
        f'mysql+mysqlconnector://{DB_USER}:{DB_PASSWORD}@{DB_HOST}/{DB_NAME}?charset=utf8'
    )
    logger.info("数据库连接成功")
except Exception as e:
    logger.error(f"数据库连接失败: {str(e)}")
    sys.exit(1)

# 创建表（如果不存在）
try:
    with engine.connect() as conn:
        conn.execute(text(f"""
            CREATE TABLE IF NOT EXISTS {TABLE_NAME} (
                stock_code VARCHAR(10) NOT NULL,
                trade_date DATE NOT NULL,
                open FLOAT,
                close FLOAT,
                high FLOAT,
                low FLOAT,
                volume FLOAT,
                PRIMARY KEY (stock_code, trade_date)
            )
        """))
        conn.commit()
    logger.info("数据库表已创建或确认存在")
except Exception as e:
    logger.error(f"数据库表创建失败: {str(e)}")


# 获取并存储数据
def fetch_and_save_data():
    stock_codes = get_stock_codes()
    if not stock_codes:
        logger.error("无法获取股票代码列表，终止执行")
        return

    total_stocks = len(stock_codes)
    processed = 0
    success_count = 0
    fail_count = 0
    skipped_count = 0

    logger.info(f"开始处理 {total_stocks} 只股票的历史数据 (2019-07-01 至 2020-01-02)")

    for code in stock_codes:
        processed += 1
        try:
            # 每处理100个股票记录一次进度
            if processed % 100 == 0:
                logger.info(f"处理进度: {processed}/{total_stocks} ({processed / total_stocks * 100:.1f}%)")

            # 根据代码前缀选择交易所
            ts_code = f"{code}.SH" if code.startswith('6') else f"{code}.SZ"

            # 使用 pro_bar 获取前复权日线数据
            df = ts.pro_bar(
                api=pro,
                ts_code=ts_code,
                adj='qfq',  # 前复权
                start_date='20190701',  # 2019年7月1日
                end_date='20200101',  # 2020年1月1日
                freq='D',  # 日线频率
                asset='E'  # 资产类型：股票
            )

            if df is not None and not df.empty:
                # 处理数据格式
                df['trade_date'] = pd.to_datetime(df['trade_date'], format='%Y%m%d')
                df['stock_code'] = code  # 使用六位代码
                df = df[['stock_code', 'trade_date', 'open', 'close', 'high', 'low', 'vol']]
                df = df.rename(columns={'vol': 'volume'})

                # 检查数据是否已存在 - 不再跳过，而是先删除旧数据再插入新数据
                try:
                    with engine.begin() as conn:  # 使用事务确保原子性
                        # 先删除该股票在指定日期范围内的所有数据
                        delete_sql = text(f"""
                            DELETE FROM {TABLE_NAME} 
                            WHERE stock_code = :stock_code 
                            AND trade_date BETWEEN :start_date AND :end_date
                        """)
                        result = conn.execute(delete_sql, {
                            'stock_code': code,
                            'start_date': '2019-07-01',
                            'end_date': '2020-01-02'
                        })
                        logger.info(f"删除 {code} 的旧数据，影响行数: {result.rowcount}")
                except Exception as e:
                    logger.error(f"删除 {code} 的旧数据时出错: {str(e)}")
                    fail_count += 1
                    continue

                # 存入数据库
                try:
                    # 使用 chunksize 和 method 参数优化插入性能
                    df.to_sql(
                        name=TABLE_NAME,
                        con=engine,
                        if_exists='append',
                        index=False,
                        chunksize=100,
                        method='multi'  # 使用多值插入
                    )
                    logger.info(f"已写入 {code} 的数据（{len(df)} 条）")
                    success_count += 1
                except Exception as e:
                    logger.error(f"插入 {code} 的数据时出错: {str(e)}")
                    fail_count += 1
            else:
                logger.info(f"跳过 {code}（无数据）")
                fail_count += 1

        except Exception as e:
            logger.error(f"处理 {code} 时出错: {str(e)}")
            fail_count += 1

        time.sleep(0.1)  # 控制请求频率

    logger.info(f"处理完成！成功: {success_count}, 失败: {fail_count}, 跳过: {skipped_count}, 总计: {total_stocks}")


if __name__ == '__main__':
    try:
        fetch_and_save_data()
    except Exception as e:
        logger.critical(f"程序执行失败: {str(e)}")
        sys.exit(1)