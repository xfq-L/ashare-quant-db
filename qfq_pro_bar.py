import tushare as ts
import pandas as pd
from sqlalchemy import create_engine, text
from datetime import datetime, timedelta
import logging
import sys
import time

# 配置日志记录
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('/var/log/stock_daily_update.log'),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)

# 全局配置
CONFIG = {
    "tushare_token": "aa5388c77aa253d9a65fca973a0b79c9182b810b7f5ec7caa317a2a4",
    "db_host": "localhost",
    "db_user": "test",
    "db_pass": "123456",
    "db_name": "stock",
    "db_table": "stock_qfq"
}

# 初始化全局Tushare接口对象
try:
    ts.set_token(CONFIG["tushare_token"])
    pro = ts.pro_api(timeout=15)
except Exception as init_ex:
    logger.critical(f"Tushare初始化失败: {str(init_ex)}")
    sys.exit(1)


def get_previous_trade_date():
    """获取前一有效交易日（修复版）"""
    try:
        # 获取当前日期（确保使用本地时区）
        now = datetime.now()
        today_str = now.strftime("%Y%m%d")
        logger.info(f"当前系统时间: {now.strftime('%Y-%m-%d %H:%M:%S')}")

        # 动态确定查询范围（最近30天）
        start_date = (now - timedelta(days=30)).strftime("%Y%m%d")

        # 获取交易日历（包含今日状态）
        cal_df = pro.trade_cal(exchange='', start_date=start_date, end_date=today_str)

        # 筛选有效交易日并转换为日期字符串列表
        open_days = cal_df[cal_df['is_open'] == 1]['cal_date'].tolist()

        # 特殊情况处理：无交易日数据
        if not open_days:
            logger.warning("交易日历数据为空")
            return None

        # 核心修正：过滤掉今天及未来的日期
        past_days = [d for d in open_days if d < today_str]

        if not past_days:
            logger.warning(f"在{today_str}之前未找到有效交易日")
            return None

        # 返回最近的有效交易日
        last_trade_day = max(past_days)  # 确保获取最大日期
        logger.info(f"确定前一交易日为: {last_trade_day}")
        return last_trade_day

    except Exception as cal_ex:
        logger.error(f"交易日历获取失败: {str(cal_ex)}", exc_info=True)
        return None


def fetch_qfq_data(target_date):
    """获取指定日期的前复权市场数据（使用pro_bar）"""
    try:
        logger.info(f"开始获取 {target_date} 的前复权数据")

        # 获取股票列表
        stock_list = pro.stock_basic(exchange='', list_status='L', fields='ts_code,symbol')
        if stock_list.empty:
            logger.warning("股票列表为空")
            return None

        # 分批获取数据（避免一次性请求过大）
        batch_size = 500
        all_data = []
        total_stocks = len(stock_list)

        for i in range(0, total_stocks, batch_size):
            batch_codes = stock_list['ts_code'][i:i + batch_size].tolist()
            batch_num = i // batch_size + 1
            total_batches = (total_stocks + batch_size - 1) // batch_size
            logger.info(f"获取批次 {batch_num}/{total_batches}: {len(batch_codes)} 只股票")

            # 使用pro_bar获取前复权数据
            batch_data = pro.bar(
                ts_code=batch_codes,
                adj='qfq',  # 前复权
                freq='D',  # 日线
                start_date=target_date,
                end_date=target_date
            )

            if batch_data is not None and not batch_data.empty:
                all_data.append(batch_data)
                logger.info(f"本批次获取 {len(batch_data)} 条记录")

            # 避免请求过于频繁
            time.sleep(0.1)

        if not all_data:
            logger.info(f"{target_date} 无交易数据")
            return None

        # 合并所有批次数据
        full_data = pd.concat(all_data, ignore_index=True)
        logger.info(f"共获取 {len(full_data)} 条前复权数据")

        # 重命名列
        full_data.rename(columns={
            'ts_code': 'stock_code',
            'vol': 'volume'
        }, inplace=True)

        # 只保留需要的列
        final_df = full_data[['stock_code', 'trade_date', 'open', 'close', 'high', 'low', 'volume']]

        # 类型转换 - 确保与数据库表结构匹配
        float_cols = ['open', 'close', 'high', 'low', 'volume']
        final_df[float_cols] = final_df[float_cols].astype(float)

        # 将trade_date转换为日期对象 (YYYY-MM-DD)
        final_df['trade_date'] = pd.to_datetime(final_df['trade_date'], format='%Y%m%d').dt.date

        return final_df
    except Exception as fetch_ex:
        logger.error(f"前复权数据获取异常: {str(fetch_ex)}", exc_info=True)
        return None


def save_stock_data(data_frame):
    """安全存储数据到数据库（优化版）"""
    if data_frame is None or data_frame.empty:
        logger.warning("空数据框，跳过存储")
        return False

    try:
        # 创建数据库引擎（复用连接）
        engine = create_engine(
            f'mysql+mysqlconnector://{CONFIG["db_user"]}:{CONFIG["db_pass"]}'
            f'@{CONFIG["db_host"]}/{CONFIG["db_name"]}',
            pool_recycle=3600
        )

        with engine.begin() as conn:
            # 获取交易日期用于去重
            trade_date = data_frame['trade_date'].iloc[0]

            # 先删除可能存在的旧数据（使用主键约束）
            delete_sql = text(f"""
                DELETE FROM {CONFIG['db_table']} 
                WHERE trade_date = :trade_date
            """)
            result = conn.execute(delete_sql, {"trade_date": trade_date})
            logger.info(f"删除 {result.rowcount} 条旧数据")

            # 批量插入数据
            start_time = time.time()
            data_frame.to_sql(
                name=CONFIG["db_table"],
                con=conn,
                if_exists='append',
                index=False,
                chunksize=1000  # 增大块大小提高效率
            )
            elapsed = time.time() - start_time
            logger.info(f"插入 {len(data_frame)} 条数据耗时: {elapsed:.2f}秒")

        return True
    except Exception as db_ex:
        logger.error(f"数据库操作失败: {str(db_ex)}", exc_info=True)
        return False


def check_data_exists(trade_date_str):
    """检查数据库中是否已存在指定日期的数据"""
    try:
        # 将字符串日期转换为日期对象 (YYYY-MM-DD)
        trade_date = datetime.strptime(trade_date_str, '%Y%m%d').date()

        engine = create_engine(
            f'mysql+mysqlconnector://{CONFIG["db_user"]}:{CONFIG["db_pass"]}'
            f'@{CONFIG["db_host"]}/{CONFIG["db_name"]}'
        )

        with engine.connect() as conn:
            query = text(f"""
                SELECT COUNT(*) 
                FROM {CONFIG['db_table']} 
                WHERE trade_date = :trade_date
            """)
            result = conn.execute(query, {"trade_date": trade_date}).scalar()
            exists = result > 0
            logger.info(f"数据存在检查: {trade_date_str} - {'存在' if exists else '不存在'}")
            return exists

    except Exception as e:
        logger.error(f"数据检查失败: {str(e)}", exc_info=True)
        return False


def main():
    """主执行函数"""
    # 初始化执行时间
    start_time = time.time()

    try:
        logger.info(f"\n{'=' * 50}")
        logger.info(f"开始执行: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        logger.info(f"{'=' * 50}")

        # 获取前一交易日
        prev_trade_date = get_previous_trade_date()
        if not prev_trade_date:
            logger.info("今日无有效前一交易日")
            return 0

        logger.info(f"开始处理 {prev_trade_date} 的数据")

        # 检查是否已存在该日数据
        if check_data_exists(prev_trade_date):
            logger.info(f"{prev_trade_date} 数据已存在，跳过更新")
            return 0

        # 获取前复权数据
        stock_df = fetch_qfq_data(prev_trade_date)
        if stock_df is None or stock_df.empty:
            logger.info("无有效数据需要处理")
            return 0

        # 存储数据
        if save_stock_data(stock_df):
            logger.info(f"成功更新 {len(stock_df)} 条前复权记录")
            return 0
        else:
            logger.error("数据存储失败")
            return 1

    except Exception as main_ex:
        logger.critical(f"主程序异常: {str(main_ex)}", exc_info=True)
        return 1
    finally:
        end_time = time.time()
        elapsed = end_time - start_time
        logger.info(f"{'=' * 50}")
        logger.info(f"执行结束: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        logger.info(f"总耗时: {elapsed:.2f} 秒")
        logger.info(f"{'=' * 50}\n")

        # 确保函数返回整数
        return 0  # 默认返回0表示成功


if __name__ == "__main__":
    exit_code = main()
    sys.exit(exit_code)