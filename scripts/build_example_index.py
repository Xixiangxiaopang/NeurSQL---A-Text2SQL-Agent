#!/usr/bin/env python3
"""构建示例数据库"""
import sqlite3
from pathlib import Path
from NeurSQL.core.database_manager import DatabaseManager
from NeurSQL.core.rag.client import create_lightrag_client
from NeurSQL.config.settings import Settings


def create_example_db(db_path):
    """创建示例数据库"""
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS products (
        id INTEGER PRIMARY KEY,
        name TEXT,
        category TEXT,
        price REAL
    )
    ''')
    
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS sales (
        id INTEGER PRIMARY KEY,
        product_id INTEGER,
        quantity INTEGER,
        sale_date DATE,
        FOREIGN KEY (product_id) REFERENCES products(id)
    )
    ''')
    
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS customers (
        id INTEGER PRIMARY KEY,
        name TEXT,
        city TEXT
    )
    ''')
    
    cursor.execute('DELETE FROM products')
    cursor.execute('DELETE FROM sales')
    cursor.execute('DELETE FROM customers')
    
    products = [
        (1, '手机', '电子产品', 3999.99),
        (2, '笔记本电脑', '电子产品', 5999.99),
        (3, '平板电脑', '电子产品', 2999.99),
        (4, '智能手表', '可穿戴设备', 1999.99),
        (5, '耳机', '音频设备', 999.99)
    ]
    cursor.executemany('INSERT INTO products VALUES (?, ?, ?, ?)', products)
    
    sales = [
        (1, 1, 2, '2024-01-01'),
        (2, 2, 1, '2024-01-02'),
        (3, 3, 3, '2024-01-03'),
        (4, 4, 1, '2024-01-04'),
        (5, 5, 2, '2024-01-05'),
        (6, 1, 1, '2024-01-06'),
        (7, 2, 1, '2024-01-07'),
        (8, 3, 2, '2024-01-08')
    ]
    cursor.executemany('INSERT INTO sales VALUES (?, ?, ?, ?)', sales)
    
    customers = [
        (1, '张三', '北京'),
        (2, '李四', '上海'),
        (3, '王五', '广州'),
        (4, '赵六', '深圳')
    ]
    cursor.executemany('INSERT INTO customers VALUES (?, ?, ?)', customers)
    
    conn.commit()
    conn.close()


def main():
    project_root = Path(__file__).parent.parent
    
    db_path = project_root / "NeurSQL" / "data" / "example.db"
    db_path.parent.mkdir(exist_ok=True, parents=True)
    
    print(f"创建示例数据库: {db_path}")
    create_example_db(db_path)
    
    index_path = project_root / "NeurSQL" / "data" / "lightrag_index"
    index_path.mkdir(exist_ok=True, parents=True)
    
    settings = Settings()
    settings.lightrag_working_dir = index_path
    
    db_manager = DatabaseManager()
    db_url = f"sqlite:///{db_path}"
    
    print("获取数据库 schema...")
    schema = db_manager.get_schema(db_url)
    print("Schema:")
    print(schema)
    
    print("初始化 LightRAG 客户端...")
    rag_client = create_lightrag_client(index_path, settings)
    
    print("初始化存储...")
    import asyncio
    asyncio.run(rag_client.initialize())
    
    print("索引数据库 schema...")
    asyncio.run(rag_client.index_schema(schema))
    
    print("索引业务术语...")
    business_terms = """产品分类：电子产品、可穿戴设备、音频设备
销售统计：按产品统计销量、按日期统计销售额
客户分布：按城市统计客户数量"""
    asyncio.run(rag_client.index_schema(business_terms))
    
    print("销毁存储...")
    asyncio.run(rag_client.finalize())
    
    print("示例数据构建完成！")
    print(f"索引保存到: {index_path}")


if __name__ == "__main__":
    main()
