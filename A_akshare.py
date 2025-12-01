import akshare as ak


##df = ak.stock_zh_a_spot_em() ##实时行情数据
stock_zh_a_hist_df = ak.stock_zh_a_hist(symbol=symbol,start_date=tart_date, end_date=end_date,)
print(stock_zh_a_hist_df)

##print(df)



##df.to_csv('df.csv')