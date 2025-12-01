import akshare as ak
from openpyxl.worksheet.print_settings import PRINT_AREA_RE
import data_util
import datetime
stock_zh_a_spot_em_df = ak.stock_zh_a_spot_em()
print(stock_zh_a_spot_em_df)
codes = stock_zh_a_spot_em_df['代码']



for symbol in codes:
    print(symbol) ##将代码打印出
    year_5_ago = datetime.datetime(year=2020 , month=1, day=1)
    end_date = datetime.datetime(year=2020 , month=5, day=12)
    year_5_ago = year_5_ago.strftime('%Y%m%d')
    end_date = end_date.strftime('%Y%m%d') ##将日期格式转化为连续的字符串格式，AKshare的日期格式没有横杠，需为连续字符串
    try:
        data_util.get_data_and_save(symbol ,year_5_ago ,end_date )
    except:
        print(f'error: {year_5_ago} - {end_date} , insert error')
