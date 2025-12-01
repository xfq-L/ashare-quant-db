import tushare as ts
import pandas as pd
from sqlalchemy import create_engine
from datetime import datetime, timedelta
import time
import random
from config import TUSHARE_TOKEN, DB_CONFIG

# 初始化Tushare
ts.set_token(TUSHARE_TOKEN)
pro = ts.pro_api()

# 数据库连接
engine = create_engine(
    f"mysql+mysqlconnector://{DB_CONFIG['user']}:{DB_CONFIG['password']}"
    f"@{DB_CONFIG['host']}:{DB_CONFIG['port']}/{DB_CONFIG['database']}"
)


def get_all_stocks():
    """获取全量A股代码"""
    df = pro.stock_basic(
        exchange='',
        list_status='L',
        fields="ts_code,symbol,name,list_date"
    )
    return df['ts_code'].tolist()  # 返回股票代码列表，如 ['000001.SZ', '600000.SH']


def save_to_db(df, table_name='historical_data'):
    """数据写入数据库"""
    # 去重处理
    existing = pd.read_sql(
        f"SELECT DISTINCT trade_date FROM {table_name}",
        engine
    )['trade_date'].tolist()

    new_data = df[~df['trade_date'].isin(existing)]

    if not new_data.empty:
        new_data.to_sql(
            table_name,
            engine,
            if_exists='append',
            index=False
        )
        print(f"写入 {len(new_data)} 条数据")
    else:
        print("无新数据")


def get_5years_data():
    """获取过去五年数据"""
    # 计算日期范围
    end_date = datetime.now().strftime("%Y%m%d")
    start_date = (datetime.now() - timedelta(days=5 * 365)).strftime("%Y%m%d")

    # 获取股票列表
    symbols = get_all_stocks()

    # 分批处理
    batch_size = 200  # 控制每批数量避免超限
    for i in range(0, len(symbols), batch_size):
        batch = symbols[i:i + batch_size]

        for ts_code in batch:
            try:
                # 获取日线数据
                df = pro.daily(
                    ts_code=ts_code,
                    start_date=start_date,
                    end_date=end_date
                )

                if not df.empty:
                    # 格式处理
                    df['trade_date'] = pd.to_datetime(df['trade_date'], format='%Y%m%d')
                    save_to_db(df)

                # 随机延迟（2-5秒）
                time.sleep(random.uniform(2, 5))

            except Exception as e:
                print(f"失败 {ts_code}: {str(e)}")
                time.sleep(60)  # 长暂停后继续


if __name__ == "__main__":
    get_5years_data()