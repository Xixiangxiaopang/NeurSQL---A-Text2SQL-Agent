from pathlib import Path
from typing import Optional
from pydantic_settings import BaseSettings
import yaml


def _load_default_config() -> dict:
    default_config_path = Path(__file__).parent / "default_config.yaml"
    if default_config_path.exists():
        with open(default_config_path, 'r', encoding='utf-8') as f:
            return yaml.safe_load(f) or {}
    return {}


def _load_user_config() -> dict:
    config_path = Path.home() / ".NeurSQL" / "config.yaml"
    if config_path.exists():
        with open(config_path, 'r', encoding='utf-8') as f:
            return yaml.safe_load(f) or {}
    return {}


class Settings(BaseSettings):
    database_url: str = "sqlite:///./example.db"
    openai_api_key: Optional[str] = None
    openai_api_base: str = "https://api.openai.com/v1"
    llm_model: str = "gpt-3.5-turbo"
    embedding_api_key: Optional[str] = None
    embedding_api_base: str = "https://api.openai.com/v1"
    embedding_model: str = "text-embedding-3-small"
    embedding_dim: int = 1536
    lightrag_enabled: bool = True
    lightrag_working_dir: Path = Path.home() / ".NeurSQL" / "lightrag"
    api_host: str = "127.0.0.1"
    api_port: int = 8000
    web_host: str = "127.0.0.1"
    web_port: int = 8501
    sql_fixer_enabled: bool = True
    sql_fixer_max_retries: int = 3
    multi_step_enabled: bool = True
    multi_step_max_steps: int = 5
    multi_step_max_parallel: int = 3
    analytics_enabled: bool = True
    analytics_sensitivity: float = 2.0
    analytics_prediction_periods: int = 3
    analytics_max_insights: int = 5
    react_enabled: bool = True
    react_max_iterations: int = 5
    react_enable_self_correction: bool = True
    structured_output_enabled: bool = True
    structured_output_include_reasoning: bool = True
    structured_output_include_alternatives: bool = True
    schema_linker_enabled: bool = True
    schema_linker_max_tables: int = 5
    schema_linker_max_columns: int = 20
    schema_linker_table_threshold: float = 0.3
    schema_linker_column_threshold: float = 0.4
    schema_linker_use_embedding: bool = True
    schema_linker_use_keyword: bool = True
    cache_enabled: bool = True
    cache_ttl_seconds: int = 86400
    cache_max_entries: int = 1000
    fewshot_enabled: bool = True
    fewshot_max_examples: int = 3
    fewshot_min_similarity: float = 0.5
    fewshot_auto_learn: bool = False
    validator_enabled: bool = True
    validator_check_tables: bool = True
    validator_check_columns: bool = True
    validator_check_performance: bool = True
    validator_fail_on_warnings: bool = False
    ux_execution_preview: bool = True
    ux_query_suggestions: bool = True
    ux_enhanced_explanation: bool = True
    ux_max_insights: int = 3

    class Config:
        env_prefix = "NeurSQL_"
        env_file = ".env"
        env_file_encoding = "utf-8"

    def __init__(self, **kwargs):
        default_config = _load_default_config()
        user_config = _load_user_config()
        
        merged_config = default_config.copy()
        for key, value in user_config.items():
            if value is not None and not (isinstance(value, str) and value.strip() == ""):
                merged_config[key] = value
        
        if "lightrag_working_dir" in merged_config and isinstance(merged_config["lightrag_working_dir"], str):
            merged_config["lightrag_working_dir"] = Path(merged_config["lightrag_working_dir"].replace("~", str(Path.home())))
        
        super().__init__(**merged_config)

    def load(self):
        pass

    def save(self):
        config_path = Path.home() / ".NeurSQL"
        config_path.mkdir(exist_ok=True, parents=True)
        config_file = config_path / "config.yaml"
        
        config_data = {
            "database_url": self.database_url,
            "openai_api_key": self.openai_api_key,
            "openai_api_base": self.openai_api_base,
            "llm_model": self.llm_model,
            "embedding_api_key": self.embedding_api_key,
            "embedding_api_base": self.embedding_api_base,
            "embedding_model": self.embedding_model,
            "embedding_dim": self.embedding_dim,
            "lightrag_enabled": self.lightrag_enabled,
            "lightrag_working_dir": str(self.lightrag_working_dir),
            "api_host": self.api_host,
            "api_port": self.api_port,
            "web_host": self.web_host,
            "web_port": self.web_port,
            "sql_fixer_enabled": self.sql_fixer_enabled,
            "sql_fixer_max_retries": self.sql_fixer_max_retries,
            "multi_step_enabled": self.multi_step_enabled,
            "multi_step_max_steps": self.multi_step_max_steps,
            "multi_step_max_parallel": self.multi_step_max_parallel,
            "analytics_enabled": self.analytics_enabled,
            "analytics_sensitivity": self.analytics_sensitivity,
            "analytics_prediction_periods": self.analytics_prediction_periods,
            "analytics_max_insights": self.analytics_max_insights,
            "react_enabled": self.react_enabled,
            "react_max_iterations": self.react_max_iterations,
            "react_enable_self_correction": self.react_enable_self_correction,
            "structured_output_enabled": self.structured_output_enabled,
            "structured_output_include_reasoning": self.structured_output_include_reasoning,
            "structured_output_include_alternatives": self.structured_output_include_alternatives,
            "schema_linker_enabled": self.schema_linker_enabled,
            "schema_linker_max_tables": self.schema_linker_max_tables,
            "schema_linker_max_columns": self.schema_linker_max_columns,
            "schema_linker_table_threshold": self.schema_linker_table_threshold,
            "schema_linker_column_threshold": self.schema_linker_column_threshold,
            "schema_linker_use_embedding": self.schema_linker_use_embedding,
            "schema_linker_use_keyword": self.schema_linker_use_keyword,
            "cache_enabled": self.cache_enabled,
            "cache_ttl_seconds": self.cache_ttl_seconds,
            "cache_max_entries": self.cache_max_entries,
            "fewshot_enabled": self.fewshot_enabled,
            "fewshot_max_examples": self.fewshot_max_examples,
            "fewshot_min_similarity": self.fewshot_min_similarity,
            "fewshot_auto_learn": self.fewshot_auto_learn,
            "validator_enabled": self.validator_enabled,
            "validator_check_tables": self.validator_check_tables,
            "validator_check_columns": self.validator_check_columns,
            "validator_check_performance": self.validator_check_performance,
            "validator_fail_on_warnings": self.validator_fail_on_warnings,
            "ux_execution_preview": self.ux_execution_preview,
            "ux_query_suggestions": self.ux_query_suggestions,
            "ux_enhanced_explanation": self.ux_enhanced_explanation,
            "ux_max_insights": self.ux_max_insights
        }
        
        with open(config_file, 'w', encoding='utf-8') as f:
            yaml.dump(config_data, f, default_flow_style=False, allow_unicode=True)
