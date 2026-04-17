from dataclasses import dataclass, field
from typing import Optional, List
from enum import Enum
import time
from loguru import logger


class RetryStrategy(Enum):
    FIXED = "fixed"
    EXPONENTIAL = "exponential"
    ADAPTIVE = "adaptive"


@dataclass
class RetryConfig:
    max_retries: int = 3
    strategy: RetryStrategy = RetryStrategy.FIXED
    base_delay_ms: int = 100
    max_delay_ms: int = 5000
    retryable_errors: List[str] = field(default_factory=lambda: [
        "column_not_found",
        "table_not_found",
        "syntax_error",
        "type_mismatch"
    ])


@dataclass
class RetryRecord:
    attempt: int
    sql: str
    error: str
    correction: str
    success: bool
    time_ms: int


class RetryPolicy:
    """
    重试策略管理器
    
    职责：
    1. 判断错误是否可重试
    2. 计算重试延迟
    3. 记录重试历史
    """
    
    def __init__(self, config: Optional[RetryConfig] = None):
        self.config = config or RetryConfig()
        self._history: List[RetryRecord] = []
    
    def should_retry(self, error_type: str, attempt: int) -> bool:
        if attempt >= self.config.max_retries:
            logger.info(f"[RetryPolicy] 已达最大重试次数 {self.config.max_retries}")
            return False
        
        if error_type.lower() not in [e.lower() for e in self.config.retryable_errors]:
            logger.info(f"[RetryPolicy] 错误类型 '{error_type}' 不可重试")
            return False
        
        return True
    
    def get_delay(self, attempt: int) -> int:
        if self.config.strategy == RetryStrategy.FIXED:
            return self.config.base_delay_ms
        
        elif self.config.strategy == RetryStrategy.EXPONENTIAL:
            delay = self.config.base_delay_ms * (2 ** attempt)
            return min(delay, self.config.max_delay_ms)
        
        elif self.config.strategy == RetryStrategy.ADAPTIVE:
            base = self.config.base_delay_ms * (attempt + 1)
            return min(base, self.config.max_delay_ms)
        
        return self.config.base_delay_ms
    
    def record_attempt(
        self, 
        sql: str, 
        error: str, 
        correction: str,
        success: bool,
        time_ms: int
    ):
        record = RetryRecord(
            attempt=len(self._history) + 1,
            sql=sql,
            error=error,
            correction=correction,
            success=success,
            time_ms=time_ms
        )
        self._history.append(record)
        logger.debug(f"[RetryPolicy] 记录尝试 #{record.attempt}, 成功: {success}")
    
    def get_history(self) -> List[RetryRecord]:
        return self._history.copy()
    
    def clear_history(self):
        self._history.clear()
    
    def get_statistics(self) -> dict:
        if not self._history:
            return {
                "total_attempts": 0,
                "successful_attempts": 0,
                "failed_attempts": 0,
                "success_rate": 0.0
            }
        
        successful = sum(1 for r in self._history if r.success)
        total = len(self._history)
        
        return {
            "total_attempts": total,
            "successful_attempts": successful,
            "failed_attempts": total - successful,
            "success_rate": successful / total if total > 0 else 0.0
        }
    
    async def wait(self, attempt: int):
        import asyncio
        delay_ms = self.get_delay(attempt)
        if delay_ms > 0:
            logger.debug(f"[RetryPolicy] 等待 {delay_ms}ms 后重试")
            await asyncio.sleep(delay_ms / 1000.0)
