import tushare as ts
import pandas as pd
from sqlalchemy import create_engine
from sqlalchemy import text
import time
import numpy as np
import math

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
TABLE_NAME = 'MAJD_qfq'

# 创建数据库连接
engine = create_engine(
    f'mysql+mysqlconnector://{DB_USER}:{DB_PASSWORD}@{DB_HOST}/{DB_NAME}?charset=utf8'
)

# 创建新表（添加所有需要的列）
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
            amount FLOAT,
            MA5 FLOAT,
            MA10 FLOAT,
            MA20 FLOAT,
            MA60 FLOAT,
            MA89 FLOAT,
            JD5 FLOAT,
            JD10 FLOAT,
            JD20 FLOAT,
            JD60 FLOAT,
            JD4L FLOAT,
            PRIMARY KEY (stock_code, trade_date)
        )
    """))
    conn.commit()


# 计算移动平均线
def calculate_moving_averages(df):
    # 确保按日期升序排列
    df = df.sort_values('trade_date')

    # 计算各周期移动平均
    df['MA5'] = df['close'].rolling(window=5, min_periods=1).mean()
    df['MA10'] = df['close'].rolling(window=10, min_periods=1).mean()
    df['MA20'] = df['close'].rolling(window=20, min_periods=1).mean()
    df['MA60'] = df['close'].rolling(window=60, min_periods=1).mean()
    df['MA89'] = df['close'].rolling(window=89, min_periods=1).mean()

    return df


# 计算角度指标JD
def calculate_jd_indicators(df):
    # 确保按日期升序排列
    df = df.sort_values('trade_date')

    # 计算各JD指标
    for period in [5, 10, 20, 60]:
        ma_col = f'MA{period}'
        jd_col = f'JD{period}'

        # 计算MA的变化率
        # 注意：这里使用shift(1)获取前一天的MA值
        df['prev_ma'] = df[ma_col].shift(1)

        # 计算变化率：(当前MA / 前一日MA - 1) * 100
        df['ma_change_rate'] = (df[ma_col] / df['prev_ma'] - 1) * 100

        # 计算角度：arctan(变化率) * (180/π)
        # 使用math.atan计算反正切，注意处理NaN值
        df[jd_col] = df['ma_change_rate'].apply(
            lambda x: math.atan(x) * (180 / math.pi) if not pd.isna(x) else np.nan
        )

    # 计算JD4L = JD5 + JD10 + JD20 + JD60
    df['JD4L'] = df['JD5'] + df['JD10'] + df['JD20'] + df['JD60']

    # 清理临时列
    df = df.drop(columns=['prev_ma', 'ma_change_rate'])

    return df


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
                start_date='20200101',
                end_date='20250618',
                freq='D',  # 日线频率
                asset='E',  # 资产类型：股票
                # 添加成交额字段
                fields='ts_code,trade_date,open,high,low,close,vol,amount'
            )

            if df is not None and not df.empty:
                # 处理数据格式
                df['trade_date'] = pd.to_datetime(df['trade_date'], format='%Y%m%d')
                df['stock_code'] = code  # 使用六位代码

                # 计算移动平均线
                df = calculate_moving_averages(df)

                # 计算角度指标JD
                df = calculate_jd_indicators(df)

                # 选择需要的列
                df = df[['stock_code', 'trade_date', 'open', 'close', 'high', 'low',
                         'vol', 'amount', 'MA5', 'MA10', 'MA20', 'MA60', 'MA89',
                         'JD5', 'JD10', 'JD20', 'JD60', 'JD4L']]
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