import akshare as ak
from sqlalchemy import create_engine
import datetime

def get_data_and_save(symbol,start_date,end_date):

    data = ak.stock_zh_a_hist(symbol=symbol,start_date=start_date , end_date=end_date)
    print(data)
    if len(data) == 0:
        return  ##通过数据的字符数量判断股票数否为空，如果是空的，比如有些股票没有数据，通过判断检查，发挥空值
    #data = ak.stock_zh_a_hist(symbol=symbol,start_date='20250421' , end_date='20250425')

    username = 'test'
    password = '123456'
    host = '47.120.17.60'
    port = 3306
    database = 'stock'
    engine = create_engine(f'mysql+mysqlconnector://{username}:{password}@{host}:{port}/{database}', pool_pre_ping=True)


    data.columns = [
        'trade_date' , 'stock_code','open_price','close_price','high_price','low_price','deal_count','volume',
        'amolitude','Rise_fall','Rise_fall_amount','turnover_rate'
    ]


    db_data = data[['stock_code','trade_date','open_price','close_price','volume','low_price','high_price']]
    db_data.to_sql(f'stock', engine, if_exists='append',index=False)
    #pip install sqlalchemy -i https://pypi.tuna.tsinghua.edu.cn/simple
