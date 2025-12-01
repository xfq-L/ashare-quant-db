import tushare as ts
import pandas as pd
import time
import random
import os

# ========================
# 配置参数（需要修改部分）
# ========================
TOKEN = "eece659edfa5d21fc3327d579530ef69e17dcac5ebda1054dd1223cf"
START_DATE = "20200101"
END_DATE = "20200514"
OUTPUT_FILE = "stock_data_6digits.csv"
BATCH_SIZE = 200  # 每批处理股票数量
MAX_RETRIES = 5  # 单只股票最大重试次数
SLEEP_BASE = 1  # 基础请求间隔（秒）

# ========================
# Tushare初始化
# ========================
ts.set_token(TOKEN)
pro = ts.pro_api()


def get_all_stocks():
    """获取全量A股6位代码列表（过滤已退市）"""
    df = pro.stock_basic(
        exchange='',
        list_status='L',
        fields='ts_code'
    )
    # 提取纯数字代码并去重
    df['symbol'] = df['ts_code'].str.split('.').str[0]
    return df['symbol'].unique().tolist()  # 返回格式：['000001', '600000', ...]


def format_dataframe(df):
    """数据格式转换和字段处理"""
    if df.empty:
        return df

    # 转换股票代码为6位数字
    df['symbol'] = df['ts_code'].str.split('.').str[0]

    # 字段重命名和选择
    df = df.rename(columns={
        'vol': 'volume',
        'low': 'low_price',
        'high': 'high_price',
        'open': 'open_price',
        'close': 'close_price'
    })

    # 按指定顺序选择字段
    df = df[[
        'symbol',
        'trade_date',
        'open_price',
        'close_price',
        'volume',
        'low_price',
        'high_price'
    ]].rename(columns={'symbol': 'stock_code'})

    # 日期格式转换
    df['trade_date'] = pd.to_datetime(df['trade_date'], format='%Y%m%d').dt.date

    # 类型转换确保数据库兼容性（保留前导零）
    df['stock_code'] = df['stock_code'].astype(str).str.zfill(6)
    df['open_price'] = df['open_price'].astype(float)
    df['close_price'] = df['close_price'].astype(float)
    df['volume'] = df['volume'].astype(float)

    return df


def save_to_csv(df, filename):
    """追加保存到CSV并去重"""
    # 首次写入带表头
    write_header = not os.path.exists(filename)

    # 去重处理
    if write_header:
        df.to_csv(filename, index=False, mode='w')
    else:
        existing = pd.read_csv(filename, dtype={'stock_code': str})
        combined = pd.concat([existing, df])
        combined.drop_duplicates(
            subset=['stock_code', 'trade_date'],
            keep='last',
            inplace=True
        )
        combined.to_csv(filename, index=False, mode='w')


def get_stock_data(symbol):
    """带重试机制的数据获取"""
    ts_code = f"{symbol}.SZ"  # 自动补全深市代码
    for attempt in range(MAX_RETRIES):
        try:
            # 先尝试深市代码
            df = pro.daily(
                ts_code=ts_code,
                start_date=START_DATE,
                end_date=END_DATE,
                fields='ts_code,trade_date,open,high,low,close,vol'
            )
            if df.empty:
                # 尝试沪市代码
                ts_code = f"{symbol}.SH"
                df = pro.daily(
                    ts_code=ts_code,
                    start_date=START_DATE,
                    end_date=END_DATE,
                    fields='ts_code,trade_date,open,high,low,close,vol'
                )
            return format_dataframe(df)
        except Exception as e:
            wait = (2 ** attempt) + random.random()
            print(f"{symbol} 第{attempt + 1}次重试，等待{wait:.1f}秒")
            time.sleep(wait)
    return pd.DataFrame()


def main():
    all_stocks = get_all_stocks()
    print(f"共获取到{len(all_stocks)}只上市股票")

    total = len(all_stocks)
    processed = 0

    # 分批次处理
    for i in range(0, len(all_stocks), BATCH_SIZE):
        batch = all_stocks[i:i + BATCH_SIZE]
        batch_dfs = []

        for symbol in batch:
            processed += 1
            print(f"进度 [{processed}/{total}] {symbol}")

            df = get_stock_data(symbol)
            if not df.empty:
                batch_dfs.append(df)

            # 动态间隔控制
            time.sleep(SLEEP_BASE * (1 + random.random()))

        # 合并批次数据
        if batch_dfs:
            merged = pd.concat(batch_dfs)
            save_to_csv(merged, OUTPUT_FILE)
            print(f"已写入{len(merged)}条数据到{OUTPUT_FILE}")

        # 批次间隔防止封禁
        time.sleep(10 + 5 * random.random())


if __name__ == "__main__":
    main()
    print(f"数据导出完成！文件路径：{os.path.abspath(OUTPUT_FILE)}")