import akshare as ak

stock_2 = ak.stock_zh_a_hist(symbol='000001',start_date='20250421' , end_date='20250425',adjust = 'qfq')

print(stock_2)

from sqlalchemy import create_engine
username = 'root'
password = '243111'
host = 'localhost'
port = 3306
database = 'stock'
engine = create_engine(f'mysql+mysqlconnector://{username}:{password}@{host}:{port}/{database}')

stock_2.columns = [
    'dealdate' , 'symbol','open_price','close_price','max_price','min_price','deal_count','deal_amount',
    'amplitude','Rise_fall','Rise_fall_amount','turnover_rate'
]

stock_2.to_sql('stock_2', engine, if_exists='append',index=False)