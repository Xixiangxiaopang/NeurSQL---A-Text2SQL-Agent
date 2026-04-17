from pathlib import Path
from typing import Dict, List, Tuple, Optional

import yaml
from sqlalchemy import create_engine, inspect, Engine


class DatabaseManager:
    config_path: Path = Path.home() / ".NeurSQL" / "databases.yaml"
    databases: Dict[str, str] = {}
    current: str = "default"

    def __init__(self):
        self._load()

    def _load(self):
        """加载数据库配置"""
        if self.config_path.exists():
            with open(self.config_path, 'r', encoding='utf-8') as f:
                data = yaml.safe_load(f)
                if data:
                    self.databases = data.get('databases', {})
                    self.current = data.get('current', 'default')
        
        if not self.databases:
            from NeurSQL.config.settings import Settings
            settings = Settings()
            settings.load()
            if settings.database_url:
                self.databases['default'] = settings.database_url
                self.current = 'default'

    def _save(self):
        """保存数据库配置"""
        config_dir = self.config_path.parent
        config_dir.mkdir(exist_ok=True, parents=True)
        
        data = {
            'databases': self.databases,
            'current': self.current
        }
        
        with open(self.config_path, 'w', encoding='utf-8') as f:
            yaml.dump(data, f, default_flow_style=False, allow_unicode=True)

    def add(self, name: str, url: str):
        """添加数据库连接"""
        self.databases[name] = url
        if not self.current or self.current == "default":
            self.current = name
        self._save()

    def remove(self, name: str):
        """删除数据库连接"""
        if name in self.databases:
            del self.databases[name]
            if self.current == name:
                self.current = next(iter(self.databases.keys()), "default")
            self._save()

    def list(self) -> List[Tuple[str, str]]:
        """返回所有数据库连接"""
        return list(self.databases.items())

    def use(self, name: str):
        """切换当前数据库"""
        if name in self.databases:
            self.current = name
            self._save()

    def current_db(self) -> Optional[str]:
        """返回当前数据库 URL"""
        return self.databases.get(self.current)

    def get_engine(self, db_url: Optional[str] = None) -> Engine:
        """返回 SQLAlchemy 引擎"""
        if db_url is None:
            db_url = self.current_db()
        if db_url is None:
            raise ValueError("No database URL provided and no current database set")
        return create_engine(db_url)

    def get_schema(self, db_url: Optional[str] = None) -> str:
        """返回数据库表结构描述"""
        engine = self.get_engine(db_url)
        inspector = inspect(engine)
        tables = inspector.get_table_names()
        
        schema_lines = []
        for table in tables:
            columns = inspector.get_columns(table)
            column_descriptions = []
            for column in columns:
                column_name = column['name']
                column_type = str(column['type'])
                column_descriptions.append(f"{column_name} ({column_type})")
            table_description = f"{table}: {', '.join(column_descriptions)}"
            schema_lines.append(table_description)
        
        return '\n'.join(schema_lines)
