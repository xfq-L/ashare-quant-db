from sqlalchemy import create_engine
import pandas as pd
from flask import Flask, jsonify
from datetime import datetime

app = Flask(__name__)


@app.route('/api/data', methods=['GET'])
def get_data():
    try:
        # 数据库配置
        username = 'root'
        password = '243111'
        host = 'localhost'
        port = 3306
        database = 'stock'

        # 创建数据库连接
        engine = create_engine(
            f'mysql+mysqlconnector://{username}:{password}@{host}:{port}/{database}'
        )

        # 从数据库读取数据
        df = pd.read_sql(sql='SELECT * FROM stock_1', con=engine)

        # 处理日期类型列（如果存在）
        date_columns = df.select_dtypes(include=['datetime64']).columns
        for col in date_columns:
            df[col] = df[col].dt.strftime('%Y-%m-%d')

        # 转换为字典列表格式
        data = df.to_dict(orient='records')

        return jsonify({
            "status": "success",
            "data": data,
            "timestamp": datetime.now().isoformat(),
            "row_count": len(data)
        })

    except Exception as e:
        return jsonify({
            "status": "error",
            "message": str(e),
            "timestamp": datetime.now().isoformat()
        }), 500


if __name__ == '__main__':
    app.run(debug=True)