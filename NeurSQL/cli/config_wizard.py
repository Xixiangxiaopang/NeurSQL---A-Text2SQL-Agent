import click
from pathlib import Path
import yaml
import questionary
from NeurSQL.config.settings import Settings


API_PROVIDERS = {
    "OpenAI": {
        "base_url": "https://api.openai.com/v1",
        "models": ["gpt-4o", "gpt-4o-mini", "gpt-4-turbo", "gpt-3.5-turbo"],
        "default_model": "gpt-4o-mini",
        "embedding_models": ["text-embedding-3-small", "text-embedding-3-large"],
        "default_embedding": "text-embedding-3-small"
    },
    "DeepSeek": {
        "base_url": "https://api.deepseek.com",
        "models": ["deepseek-chat", "deepseek-coder"],
        "default_model": "deepseek-chat",
        "embedding_models": ["text-embedding-3-small"],
        "default_embedding": "text-embedding-3-small"
    },
    "智谱 AI (GLM)": {
        "base_url": "https://open.bigmodel.cn/api/paas/v4",
        "models": ["glm-4", "glm-4-flash", "glm-3-turbo"],
        "default_model": "glm-4-flash",
        "embedding_models": ["embedding-2"],
        "default_embedding": "embedding-2"
    },
    "阿里云 (通义千问)": {
        "base_url": "https://dashscope.aliyuncs.com/compatible-mode/v1",
        "models": ["qwen-turbo", "qwen-plus", "qwen-max"],
        "default_model": "qwen-turbo",
        "embedding_models": ["text-embedding-v2"],
        "default_embedding": "text-embedding-v2"
    },
    "Moonshot (Kimi)": {
        "base_url": "https://api.moonshot.cn/v1",
        "models": ["moonshot-v1-8k", "moonshot-v1-32k", "moonshot-v1-128k"],
        "default_model": "moonshot-v1-8k",
        "embedding_models": ["text-embedding-3-small"],
        "default_embedding": "text-embedding-3-small"
    },
    "自定义": {
        "base_url": "",
        "models": [],
        "default_model": "",
        "embedding_models": [],
        "default_embedding": ""
    }
}


@click.command()
def config():
    """交互式配置向导"""
    click.echo("NeurSQL 配置向导")
    click.echo("=" * 50)
    
    settings = Settings()
    
    provider_name = questionary.select(
        "选择 LLM API 提供商",
        choices=list(API_PROVIDERS.keys()),
        default="OpenAI"
    ).ask()
    
    provider = API_PROVIDERS[provider_name]
    
    openai_api_key = questionary.password(
        f"{provider_name} API Key",
        default=settings.openai_api_key or ""
    ).ask()
    
    if provider["base_url"]:
        openai_api_base = questionary.text(
            "API Base URL (回车使用默认)",
            default=provider["base_url"]
        ).ask()
    else:
        openai_api_base = questionary.text(
            "API Base URL",
            default=settings.openai_api_base
        ).ask()
    
    if provider["models"]:
        model_choices = provider["models"] + ["自定义模型..."]
        llm_model = questionary.select(
            "选择 LLM 模型",
            choices=model_choices,
            default=provider["default_model"]
        ).ask()
        
        if llm_model == "自定义模型...":
            llm_model = questionary.text(
                "输入模型名称",
                default=settings.llm_model
            ).ask()
    else:
        llm_model = questionary.text(
            "输入 LLM 模型名称",
            default=settings.llm_model
        ).ask()
    
    if provider["embedding_models"]:
        embedding_choices = provider["embedding_models"] + ["自定义模型..."]
        embedding_model = questionary.select(
            "选择 Embedding 模型",
            choices=embedding_choices,
            default=provider["default_embedding"]
        ).ask()
        
        if embedding_model == "自定义模型...":
            embedding_model = questionary.text(
                "输入 Embedding 模型名称",
                default=settings.embedding_model
            ).ask()
    else:
        embedding_model = questionary.text(
            "输入 Embedding 模型名称",
            default=settings.embedding_model
        ).ask()
    
    database_url = questionary.text(
        "默认数据库 URL",
        default=settings.database_url
    ).ask()
    
    lightrag_enabled = questionary.confirm(
        "启用 LightRAG",
        default=settings.lightrag_enabled
    ).ask()
    
    api_host = questionary.text(
        "API 服务主机",
        default=settings.api_host
    ).ask()
    
    api_port = questionary.text(
        "API 服务端口",
        default=str(settings.api_port)
    ).ask()
    
    web_host = questionary.text(
        "Web UI 主机",
        default=settings.web_host
    ).ask()
    
    web_port = questionary.text(
        "Web UI 端口",
        default=str(settings.web_port)
    ).ask()
    
    settings.openai_api_key = openai_api_key if openai_api_key else None
    settings.openai_api_base = openai_api_base
    settings.llm_model = llm_model
    settings.embedding_model = embedding_model
    settings.database_url = database_url
    settings.lightrag_enabled = lightrag_enabled
    settings.api_host = api_host
    settings.api_port = int(api_port)
    settings.web_host = web_host
    settings.web_port = int(web_port)
    
    settings.save()
    
    click.echo("\n" + "=" * 50)
    click.echo("配置已保存到 ~/.NeurSQL/config.yaml")
    click.echo(f"API 提供商: {provider_name}")
    click.echo(f"API Base: {openai_api_base}")
    click.echo(f"LLM 模型: {llm_model}")
    click.echo(f"Embedding 模型: {embedding_model}")
    click.echo("=" * 50)
    click.echo("配置向导完成。")
