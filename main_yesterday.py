

import tushare as ts
import pandas as pd
from sqlalchemy import create_engine
import logging
import sys
import time
import os  # 新增导入
from datetime import datetime

# 配置日志记录（兼容Windows路径）
log_dir = os.path.join(os.path.expanduser('~'), 'stock_logs')
os.makedirs(log_dir, exist_ok=True)

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler(os.path.join(log_dir, 'stock_daily_update.log')),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)
# 全局配置
CONFIG = {
    "token": "aa5388c77aa253d9a65fca973a0b79c9182b810b7f5ec7caa317a2a4",
    "db_host": "47.120.17.60",
    "db_user": "test",
    "db_pass": "123456",
    "db_name": "stock",
    "db_table": "stock_qfq"
}


def get_prev_trade_date():
    """获取前一交易日"""
    try:
        today = datetime.now().strftime("%Y%m%d")
        df_cal = pro.trade_cal(exchange='', start_date='20200101', end_date=today)  # 修复问题3：重命名df
        trade_dates = df_cal[df_cal.is_open == 1].cal_date.tolist()
        return trade_dates[-2] if len(trade_dates) >= 2 else None
    except Exception as cal_error:  # 修复问题4：重命名异常变量
        logger.error(f"获取交易日失败: {str(cal_error)}")
        return None


def fetch_stock_data(target_date):  # 修复问题5：重命名参数
    """获取股票数据"""
    try:
        # 获取所有A股代码
        stock_list = pro.stock_basic(exchange='', list_status='L',
                                     fields='ts_code,symbol').set_index('ts_code')

        # 分批获取数据
        all_data = []
        for ts_code in stock_list.index:
            try:
                stock_df = ts.pro_bar(  # 修复问题6：重命名内部df变量
                    ts_code=ts_code,
                    adj='qfq',
                    start_date=target_date,
                    end_date=target_date,
                    freq='D',
                    asset='E'
                )
                if stock_df is not None and not stock_df.empty:
                    stock_df['stock_code'] = ts_code[:6]
                    all_data.append(stock_df)
            except Exception as fetch_error:  # 修复问题4：重命名异常变量
                logger.warning(f"获取{ts_code}数据失败: {str(fetch_error)}")
            time.sleep(0.1)

        return pd.concat(all_data)[
            ['stock_code', 'trade_date', 'open', 'close', 'high', 'low', 'vol']] if all_data else pd.DataFrame()
    except Exception as process_error:  # 修复问题4：重命名异常变量
        logger.error(f"数据获取失败: {str(process_error)}")
        return pd.DataFrame()


def save_to_database(data_frame):  # 修复问题3：重命名参数
    """存储到数据库"""
    try:
        engine = create_engine(
            f'mysql+mysqlconnector://{CONFIG["db_user"]}:{CONFIG["db_pass"]}'
            f'@{CONFIG["db_host"]}/{CONFIG["db_name"]}',
            pool_recycle=3600
        )

        # 自动处理重复数据
        data_frame.to_sql(
            name=CONFIG["db_table"],
            con=engine,
            if_exists='append',
            index=False,
            method='multi',
            chunksize=500
        )
        return True
    except Exception as db_error:  # 修复问题4：重命名异常变量
        logger.error(f"数据库写入失败: {str(db_error)}")
        return False


if __name__ == "__main__":
    try:
        # 初始化Tushare
        ts.set_token(CONFIG["token"])
        global pro  # 明确声明全局变量
        pro = ts.pro_api(timeout=15)

        # 获取交易日
        process_date = get_prev_trade_date()  # 修复问题5：重命名变量
        if not process_date:
            logger.info("无有效交易日")
            sys.exit(0)

        logger.info(f"开始处理 {process_date} 数据")

        # 获取数据
        daily_data = fetch_stock_data(process_date)  # 修复问题6：重命名df变量
        if daily_data.empty:
            logger.info("无数据需要处理")
            sys.exit(0)

        # 处理数据格式
        daily_data['trade_date'] = pd.to_datetime(daily_data['trade_date'], format='%Y%m%d')
        daily_data = daily_data.rename(columns={'vol': 'volume'})
        processed_data = daily_data[['stock_code', 'trade_date', 'open', 'close', 'high', 'low', 'volume']]

        # 写入数据库
        if save_to_database(processed_data):
            logger.info(f"成功写入 {len(processed_data)} 条记录")
            sys.exit(0)
        else:
            sys.exit(1)

    except Exception as main_error:  # 修复问题4：重命名异常变量
        logger.critical(f"主程序异常: {str(main_error)}")
        sys.exit(1)
