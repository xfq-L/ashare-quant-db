import tushare as ts
import pandas as pd
from sqlalchemy import create_engine
from sqlalchemy import text
import time
import numpy as np

# 设置tushare token
ts.set_token('aa5388c77aa253d9a65fca973a0b79c9182b810b7f5ec7caa317a2a4')
pro = ts.pro_api()


# 获取所有A股股票代码（六位字符串）
def get_stock_codes():
    df = pro.stock_basic(exchange='', list_status='L', fields='ts_code')
    df['stock_code'] = df['ts_code'].str[:6]  # 提取六位代码（如"600000"）
    return df['stock_code'].tolist()


# 数据库配置
DB_HOST = '47.120.17.60'
DB_USER = 'test'
DB_PASSWORD = '123456'
DB_NAME = 'stock'
TABLE_NAME = 'stock_qfq'

# 创建数据库连接
engine = create_engine(
    f'mysql+mysqlconnector://{DB_USER}:{DB_PASSWORD}@{DB_HOST}/{DB_NAME}?charset=utf8'
)

# 创建新表（添加amount和移动平均列）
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




# 获取并存储数据
def fetch_and_save_data():
    stock_codes = get_stock_codes()

    for code in stock_codes:
        try:
            # 根据代码前缀选择交易所
            ts_code = f"{code}.SH" if code.startswith('6') else f"{code}.SZ"

            # 使用 pro_bar 获取前复权日线数据，包含成交额(amount)
            df = ts.pro_bar(
                api=pro,
                ts_code=ts_code,
                adj='qfq',  # 前复权
                start_date='20190701',
                end_date='20250821',
                freq='D',  # 日线频率
                asset='E',  # 资产类型：股票
                fields='ts_code,trade_date,open,high,low,close,vol'
            )

            if df is not None and not df.empty:
                # 处理数据格式
                df['trade_date'] = pd.to_datetime(df['trade_date'], format='%Y%m%d')
                df['stock_code'] = code  # 使用六位代码


                # 选择需要的列
                df = df[['stock_code', 'trade_date', 'open', 'close', 'high', 'low','vol']]
                df = df.rename(columns={'vol': 'volume'})

                # 存入数据库
                df.to_sql(
                    name=TABLE_NAME,
                    con=engine,
                    if_exists='append',
                    index=False,
                    method='multi'
                )
                print(f"已写入 {code} 的数据（{len(df)} 条）")
            else:
                print(f"跳过 {code}（无数据或接口未返回数据）")

        except Exception as e:
            print(f"处理 {code} 时出错: {str(e)}")
            # 打印具体错误信息以便调试
            import traceback
            traceback.print_exc()

        time.sleep(1)  # 控制请求频率


if __name__ == '__main__':
    fetch_and_save_data()