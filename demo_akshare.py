
import math
import akshare as ak
# n = 1 +1
#
# print(math.log(n))
## A股的历史行情数据
data = ak.stock_zh_a_hist(symbol='000001',start_date='20250421' , end_date='20250425')
#data = ak.stock_zh_a_hist(symbol='000001')

print(data)


data.to_csv('data.csv')





