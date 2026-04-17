import click
import requests
import subprocess
import sys
from .db_commands import db
from .rag_commands import rag
from .config_wizard import config


@click.group()
def cli():
    """NeurSQL - 自然语言 SQL 查询代理"""
    pass


cli.add_command(db)
cli.add_command(rag)
cli.add_command(config)


@cli.command()
@click.argument('question')
@click.option('--db', '-d', 'db_name', help='指定数据库名称')
@click.option('--no-rag', is_flag=True, help='禁用 RAG 增强')
@click.option('--api-url', default='http://127.0.0.1:8000', help='API 服务地址')
@click.option('--json', 'output_json', is_flag=True, help='输出 JSON 格式')
def query(question: str, db_name: str, no_rag: bool, api_url: str, output_json: bool):
    """执行自然语言查询"""
    payload = {
        "question": question,
        "db_name": db_name,
        "use_rag": not no_rag
    }
    
    try:
        response = requests.post(f"{api_url}/query", json=payload)
        response.raise_for_status()
        result = response.json()
        
        if output_json:
            import json
            click.echo(json.dumps(result, ensure_ascii=False, indent=2))
            return
        
        if result["success"]:
            click.echo(f"SQL: {result['sql']}")
            click.echo("\n结果:")
            if result["result"] and result["result"]["rows"]:
                from tabulate import tabulate
                click.echo(tabulate(
                    result["result"]["rows"],
                    headers=result["result"]["columns"],
                    tablefmt="simple"
                ))
                click.echo(f"\n共 {len(result['result']['rows'])} 条记录")
            else:
                click.echo("无数据")
            if result["explanation"]:
                click.echo(f"\n解释: {result['explanation']}")
        else:
            click.echo(f"错误: {result['error']}", err=True)
            if result.get("error_code"):
                click.echo(f"错误码: {result['error_code']}", err=True)
            sys.exit(1)
    except requests.exceptions.ConnectionError:
        click.echo("无法连接到 API 服务，请先启动 NeurSQL api", err=True)
        sys.exit(1)
    except Exception as e:
        click.echo(f"查询失败: {str(e)}", err=True)
        sys.exit(1)


@cli.command()
@click.option('--host', default='127.0.0.1', help='API 服务主机')
@click.option('--port', default=8000, help='API 服务端口')
def api(host: str, port: int):
    """启动 API 服务"""
    import uvicorn
    uvicorn.run("NeurSQL.api.app:app", host=host, port=port)


@cli.command()
@click.option('--host', default='127.0.0.1', help='Web UI 主机')
@click.option('--port', default=8501, help='Web UI 端口')
def web(host: str, port: int):
    """启动 Web UI"""
    subprocess.run([
        sys.executable, "-m", "streamlit", "run",
        "NeurSQL/web/streamlit_app.py",
        "--server.address", host,
        "--server.port", str(port)
    ])


if __name__ == '__main__':
    cli()
