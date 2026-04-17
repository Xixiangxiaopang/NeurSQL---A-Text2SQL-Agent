import click
from pathlib import Path
from NeurSQL.core.database_manager import DatabaseManager
from NeurSQL.core.rag.client import create_lightrag_client
from NeurSQL.config.settings import Settings
import asyncio


@click.group()
def rag():
    """LightRAG 管理命令"""
    pass


@rag.command()
def build():
    """为当前数据库构建 LightRAG 索引"""
    db_manager = DatabaseManager()
    db_url = db_manager.current_db()
    
    if not db_url:
        click.echo("请先设置当前数据库: NeurSQL db use <name>", err=True)
        return
    
    settings = Settings()
    settings.load()
    
    index_dir = settings.lightrag_working_dir / db_manager.current
    index_dir.mkdir(exist_ok=True, parents=True)
    
    click.echo(f"正在为数据库 '{db_manager.current}' 构建索引...")
    
    schema = db_manager.get_schema(db_url)
    
    rag_client = create_lightrag_client(index_dir, settings)
    
    async def build_index():
        await rag_client.initialize()
        await rag_client.index_schema(schema)
        await rag_client.finalize()
    
    asyncio.run(build_index())
    
    click.echo(f"索引构建完成: {index_dir}")


@rag.command()
def list():
    """列出已构建的索引"""
    settings = Settings()
    settings.load()
    
    index_dir = settings.lightrag_working_dir
    if not index_dir.exists():
        click.echo("暂无索引")
        return
    
    indexes = [d.name for d in index_dir.iterdir() if d.is_dir()]
    if indexes:
        click.echo("已构建的索引:")
        for name in indexes:
            click.echo(f"  - {name}")
    else:
        click.echo("暂无索引")


@rag.command()
def rebuild():
    """重新构建索引"""
    import shutil
    
    db_manager = DatabaseManager()
    db_url = db_manager.current_db()
    
    if not db_url:
        click.echo("请先设置当前数据库: NeurSQL db use <name>", err=True)
        return
    
    settings = Settings()
    settings.load()
    
    index_dir = settings.lightrag_working_dir / db_manager.current
    if index_dir.exists():
        shutil.rmtree(index_dir)
    
    build()
