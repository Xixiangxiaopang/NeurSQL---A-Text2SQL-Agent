from typing import Dict, Any, List, Optional
import asyncio
import re
import time
from loguru import logger

from NeurSQL.core.planner.models import ExecutionPlan, ExecutionStep, StepResult
from NeurSQL.core.executor import execute_sql
from NeurSQL.core.safety import is_readonly


class StepExecutor:
    """
    步骤执行器
    
    职责：
    1. 按依赖顺序执行步骤
    2. 管理步骤间的变量传递
    3. 支持并行执行独立步骤
    """
    
    def __init__(self, db_url: str, max_parallel: int = 3):
        self.db_url = db_url
        self.max_parallel = max_parallel
        self.variables: Dict[str, Any] = {}
        self.results: Dict[int, StepResult] = {}
    
    async def execute_plan(self, plan: ExecutionPlan) -> List[StepResult]:
        if not plan.steps:
            return []
        
        self.variables = {}
        self.results = {}
        
        execution_order = self._get_execution_order(plan)
        
        all_results = []
        
        for level in execution_order:
            if len(level) == 1:
                result = await self.execute_step(level[0])
                all_results.append(result)
            else:
                level_results = await self._execute_parallel(level)
                all_results.extend(level_results)
        
        return all_results
    
    async def execute_step(self, step: ExecutionStep) -> StepResult:
        start_time = time.time()
        
        logger.info(f"[StepExecutor] 执行步骤 {step.step_id}: {step.description}")
        
        resolved_sql = self._resolve_variables(step.sql)
        
        if not is_readonly(resolved_sql):
            return StepResult(
                step_id=step.step_id,
                success=False,
                sql=resolved_sql,
                result={},
                error="只允许执行只读查询（SELECT）",
                execution_time_ms=0
            )
        
        try:
            result = execute_sql(self.db_url, resolved_sql)
            
            execution_time_ms = int((time.time() - start_time) * 1000)
            
            if result["success"]:
                self._extract_variables_from_result(result, step)
                
                step_result = StepResult(
                    step_id=step.step_id,
                    success=True,
                    sql=resolved_sql,
                    result=result,
                    execution_time_ms=execution_time_ms,
                    extracted_values=self._get_extracted_values(step.step_id)
                )
                
                self.results[step.step_id] = step_result
                step.status = "completed"
                step.result = result
                step.execution_time_ms = execution_time_ms
                
                logger.info(f"[StepExecutor] 步骤 {step.step_id} 完成，耗时 {execution_time_ms}ms")
                
                return step_result
            else:
                step_result = StepResult(
                    step_id=step.step_id,
                    success=False,
                    sql=resolved_sql,
                    result={},
                    error=result.get("error", "未知错误"),
                    execution_time_ms=execution_time_ms
                )
                
                self.results[step.step_id] = step_result
                step.status = "failed"
                
                logger.error(f"[StepExecutor] 步骤 {step.step_id} 失败: {result.get('error')}")
                
                return step_result
                
        except Exception as e:
            execution_time_ms = int((time.time() - start_time) * 1000)
            
            step_result = StepResult(
                step_id=step.step_id,
                success=False,
                sql=resolved_sql,
                result={},
                error=str(e),
                execution_time_ms=execution_time_ms
            )
            
            self.results[step.step_id] = step_result
            step.status = "failed"
            
            logger.error(f"[StepExecutor] 步骤 {step.step_id} 异常: {e}")
            
            return step_result
    
    def _resolve_variables(self, sql: str) -> str:
        pattern = r'\{\{step_(\d+)\.result\.rows\[0\]\.(\w+)\}\}'
        
        def replace_var(match):
            step_id = int(match.group(1))
            field = match.group(2)
            
            if step_id in self.results:
                result = self.results[step_id].result
                if result.get("rows") and len(result["rows"]) > 0:
                    row = result["rows"][0]
                    if isinstance(row, dict):
                        return str(row.get(field, ""))
                    elif hasattr(row, field):
                        return str(getattr(row, field))
            
            var_key = f"step_{step_id}_{field}"
            if var_key in self.variables:
                return str(self.variables[var_key])
            
            return match.group(0)
        
        resolved = re.sub(pattern, replace_var, sql)
        
        for var_name, var_value in self.variables.items():
            placeholder = f"{{{{{var_name}}}}}"
            if placeholder in resolved:
                resolved = resolved.replace(placeholder, str(var_value))
        
        return resolved
    
    def _extract_variables_from_result(self, result: Dict, step: ExecutionStep):
        if not result.get("rows"):
            return
        
        first_row = result["rows"][0]
        
        if isinstance(first_row, dict):
            for key, value in first_row.items():
                var_name = f"step_{step.step_id}_{key}"
                self.variables[var_name] = value
        
        if step.variables:
            for var_name, path in step.variables.items():
                value = self._extract_value_by_path(result, path)
                if value is not None:
                    self.variables[var_name] = value
    
    def _extract_value_by_path(self, result: Dict, path: str) -> Any:
        try:
            if path.startswith("step_"):
                parts = path.split(".")
                if len(parts) >= 4:
                    step_id = int(parts[0].replace("step_", ""))
                    if parts[1] == "result" and parts[2] == "rows":
                        row_idx = int(parts[3].replace("[", "").replace("]", ""))
                        if len(parts) >= 5:
                            field = parts[4]
                            rows = result.get("rows", [])
                            if row_idx < len(rows):
                                row = rows[row_idx]
                                if isinstance(row, dict):
                                    return row.get(field)
        except Exception as e:
            logger.warning(f"[StepExecutor] 提取变量失败: {e}")
        
        return None
    
    def _get_extracted_values(self, step_id: int) -> dict:
        prefix = f"step_{step_id}_"
        return {
            k.replace(prefix, ""): v 
            for k, v in self.variables.items() 
            if k.startswith(prefix)
        }
    
    async def _execute_parallel(self, steps: List[ExecutionStep]) -> List[StepResult]:
        semaphore = asyncio.Semaphore(self.max_parallel)
        
        async def execute_with_semaphore(step: ExecutionStep) -> StepResult:
            async with semaphore:
                return await self.execute_step(step)
        
        tasks = [execute_with_semaphore(step) for step in steps]
        results = await asyncio.gather(*tasks)
        
        return list(results)
    
    def _get_execution_order(self, plan: ExecutionPlan) -> List[List[ExecutionStep]]:
        if not plan.steps:
            return []
        
        step_map = {s.step_id: s for s in plan.steps}
        in_degree = {s.step_id: 0 for s in plan.steps}
        
        for step in plan.steps:
            for dep in step.dependencies:
                if dep in in_degree:
                    in_degree[step.step_id] += 1
        
        levels = []
        remaining = set(step_map.keys())
        
        while remaining:
            current_level = [
                step_map[sid] 
                for sid in remaining 
                if in_degree[sid] == 0
            ]
            
            if not current_level:
                logger.warning("[StepExecutor] 检测到循环依赖，强制执行剩余步骤")
                current_level = [step_map[sid] for sid in remaining]
            
            levels.append(current_level)
            
            for step in current_level:
                remaining.remove(step.step_id)
                
                for other_step in plan.steps:
                    if step.step_id in other_step.dependencies:
                        in_degree[other_step.step_id] -= 1
        
        return levels
    
    def get_variable(self, name: str) -> Any:
        return self.variables.get(name)
    
    def set_variable(self, name: str, value: Any):
        self.variables[name] = value
    
    def get_step_result(self, step_id: int) -> Optional[StepResult]:
        return self.results.get(step_id)
