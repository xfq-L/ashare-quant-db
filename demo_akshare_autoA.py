

import akshare as ak

data = ak.stock_zh_a_hist(symbol='000001',start_date='20250421' , end_date='20250425')
#data = ak.stock_zh_a_hist(symbol='000001')

from sqlalchemy import create_engine
username = 'test'
password = '123456'
host = '47.120.17.60'
port = 3306
database = 'stock'
engine = create_engine(f'mysql+mysqlconnector://{username}:{password}@{host}:{port}/{database}')


# id varchar(20) ,
# open_price   decimal(10,2),
# close_price  decimal(10,2),
# high_price    decimal(10,2),
# low_price    decimal(10,2),
# deal_count   decimal(10,2),
# deal_amount  decimal(20,2),
# amolitude    decimal(10,2),
# Rise_fall    decimal(10,2),
# Rise_fall_amount decimal(10,2),
# turnover_rate      decimal(10,2),
# dealdate         date

#data.to_csv('data.csv')
data.columns = [
    'dealdate' , 'id','open_price','close_price','max_price','min_price','deal_count','deal_amount',
    'amolitude','Rise_fall','Rise_fall_amount','turnover_rate'
]

data['profit_rate'] = data['close_price']  /  data['open_price'].shift(1)
db_data = data[['dealdate','open_price','close_price','deal_amount','min_price','max_price','profit_rate']]
db_data.to_sql('stock_3', engine, if_exists='append',index=False)
#pip install sqlalchemy -i https://pypi.tuna.tsinghua.edu.cn/simple



