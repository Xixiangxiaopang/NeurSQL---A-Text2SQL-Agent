import click
from tabulate import tabulate
from NeurSQL.core.database_manager import DatabaseManager


@click.group()
def db():
    """数据库管理命令"""
    pass


@db.command()
@click.argument('name')
@click.argument('url')
def add(name: str, url: str):
    """添加数据库连接"""
    db_manager = DatabaseManager()
    db_manager.add(name, url)
    click.echo(f"数据库 '{name}' 已添加")


@db.command()
def list():
    """列出所有数据库连接"""
    db_manager = DatabaseManager()
    databases = db_manager.list()
    if databases:
        table = []
        current_db = db_manager.current
        for name, url in databases:
            status = "*" if name == current_db else ""
            table.append([status, name, url])
        click.echo(tabulate(table, headers=["", "名称", "URL"], tablefmt="simple"))
    else:
        click.echo("暂无数据库连接")


@db.command()
@click.argument('name')
def use(name: str):
    """切换当前数据库"""
    db_manager = DatabaseManager()
    db_manager.use(name)
    click.echo(f"已切换到数据库 '{name}'")


@db.command()
@click.argument('name')
def remove(name: str):
    """删除数据库连接"""
    db_manager = DatabaseManager()
    db_manager.remove(name)
    click.echo(f"数据库 '{name}' 已删除")


@db.command()
def current():
    """显示当前数据库"""
    db_manager = DatabaseManager()
    current_name = db_manager.current
    current_url = db_manager.current_db()
    if current_url:
        click.echo(f"当前数据库: {current_name}")
        click.echo(f"URL: {current_url}")
    else:
        click.echo("当前无数据库连接")
