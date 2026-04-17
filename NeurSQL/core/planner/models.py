from dataclasses import dataclass, field
from typing import List, Optional
from enum import Enum


class QueryComplexity(Enum):
    SIMPLE = "simple"
    MODERATE = "moderate"
    COMPLEX = "complex"
    VERY_COMPLEX = "very_complex"


@dataclass
class ExecutionStep:
    step_id: int
    description: str
    sql: str
    dependencies: List[int] = field(default_factory=list)
    expected_output: str = ""
    variables: dict = field(default_factory=dict)
    status: str = "pending"
    result: Optional[dict] = None
    execution_time_ms: int = 0


@dataclass
class ExecutionPlan:
    plan_id: str
    question: str
    complexity: QueryComplexity
    steps: List[ExecutionStep] = field(default_factory=list)
    estimated_time_ms: int = 0
    requires_merge: bool = False
    merge_strategy: str = "sequential"


@dataclass
class StepResult:
    step_id: int
    success: bool
    sql: str
    result: dict
    error: str = ""
    execution_time_ms: int = 0
    extracted_values: dict = field(default_factory=dict)
