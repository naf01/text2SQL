"""
Utility Functions Module
Common utility functions and helpers
- Logging configuration and structured logging
- Data type validation and conversion utilities
- Performance measurement and metrics collection
- Error handling utilities
- String processing and formatting helpers
- Database connection utilities
"""

import logging
import time
import functools
import json
from typing import Any, Dict, List, Optional, Union, Callable
from datetime import datetime, timedelta
import pandas as pd
import structlog
from pathlib import Path


def setup_logging(log_level: str = "INFO", log_format: str = "json") -> None:
    """
    Setup structured logging configuration
    
    Args:
        log_level: Logging level (DEBUG, INFO, WARNING, ERROR)
        log_format: Format type ('json' or 'console')
    """
    level = getattr(logging, log_level.upper(), logging.INFO)
    
    if log_format == "json":
        structlog.configure(
            processors=[
                structlog.stdlib.filter_by_level,
                structlog.stdlib.add_logger_name,
                structlog.stdlib.add_log_level,
                structlog.stdlib.PositionalArgumentsFormatter(),
                structlog.processors.TimeStamper(fmt="iso"),
                structlog.processors.StackInfoRenderer(),
                structlog.processors.format_exc_info,
                structlog.processors.UnicodeDecoder(),
                structlog.processors.JSONRenderer()
            ],
            context_class=dict,
            logger_factory=structlog.stdlib.LoggerFactory(),
            wrapper_class=structlog.stdlib.BoundLogger,
            cache_logger_on_first_use=True,
        )
    else:
        # Console format
        logging.basicConfig(
            level=level,
            format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
            datefmt='%Y-%m-%d %H:%M:%S'
        )


def get_logger(name: str) -> logging.Logger:
    """
    Get a logger instance with the given name
    
    Args:
        name: Logger name (usually __name__)
        
    Returns:
        logging.Logger: Configured logger instance
    """
    return structlog.get_logger(name)


def measure_execution_time(func: Callable) -> Callable:
    """
    Decorator to measure function execution time
    
    Args:
        func: Function to measure
        
    Returns:
        Callable: Wrapped function with timing
    """
    @functools.wraps(func)
    def wrapper(*args, **kwargs):
        start_time = time.time()
        try:
            result = func(*args, **kwargs)
            execution_time = time.time() - start_time
            logger = get_logger(func.__module__)
            logger.info(
                "Function executed",
                function=func.__name__,
                execution_time=round(execution_time, 4),
                success=True
            )
            return result
        except Exception as e:
            execution_time = time.time() - start_time
            logger = get_logger(func.__module__)
            logger.error(
                "Function failed",
                function=func.__name__,
                execution_time=round(execution_time, 4),
                error=str(e),
                success=False
            )
            raise
    
    return wrapper


def validate_data_types(data: Dict[str, Any], schema: Dict[str, type]) -> Dict[str, Any]:
    """
    Validate and convert data types according to schema
    
    Args:
        data: Data dictionary to validate
        schema: Schema dictionary with expected types
        
    Returns:
        Dict[str, Any]: Validated and converted data
        
    Raises:
        ValueError: If validation fails
    """
    validated_data = {}
    
    for key, expected_type in schema.items():
        if key not in data:
            continue
            
        value = data[key]
        
        try:
            if expected_type == int:
                validated_data[key] = int(value) if value is not None else None
            elif expected_type == float:
                validated_data[key] = float(value) if value is not None else None
            elif expected_type == str:
                validated_data[key] = str(value) if value is not None else None
            elif expected_type == bool:
                if isinstance(value, str):
                    validated_data[key] = value.lower() in ('true', '1', 'yes', 'on')
                else:
                    validated_data[key] = bool(value) if value is not None else None
            else:
                validated_data[key] = value
                
        except (ValueError, TypeError) as e:
            raise ValueError(f"Invalid type for {key}: expected {expected_type.__name__}, got {type(value).__name__}")
    
    return validated_data


def format_query_result(result: Any, format_type: str = "json") -> Union[str, Dict, List]:
    """
    Format query result for output
    
    Args:
        result: Query result (list, dict, DataFrame, etc.)
        format_type: Output format ('json', 'dict', 'list', 'csv')
        
    Returns:
        Union[str, Dict, List]: Formatted result
    """
    if isinstance(result, pd.DataFrame):
        if format_type == "json":
            return result.to_json(orient='records', date_format='iso')
        elif format_type == "dict":
            return result.to_dict(orient='records')
        elif format_type == "list":
            return result.values.tolist()
        elif format_type == "csv":
            return result.to_csv(index=False)
    
    elif isinstance(result, list):
        if format_type == "json":
            return json.dumps(result, default=str)
        else:
            return result
    
    elif isinstance(result, dict):
        if format_type == "json":
            return json.dumps(result, default=str)
        else:
            return result
    
    else:
        if format_type == "json":
            return json.dumps({"result": result}, default=str)
        else:
            return {"result": result}


def sanitize_string(text: str, max_length: int = 1000) -> str:
    """
    Sanitize string input for security
    
    Args:
        text: Input string
        max_length: Maximum allowed length
        
    Returns:
        str: Sanitized string
    """
    if not isinstance(text, str):
        text = str(text)
    
    # Remove null bytes and control characters
    text = ''.join(char for char in text if ord(char) >= 32 or char in '\t\n\r')
    
    # Limit length
    if len(text) > max_length:
        text = text[:max_length]
    
    return text.strip()


def calculate_accuracy_metrics(
    expected_results: List[Any],
    actual_results: List[Any],
    execution_times: List[float],
    query_qualities: List[Dict[str, float]]
) -> Dict[str, float]:
    """
    Calculate heuristic evaluation metrics for Text2SQL accuracy
    
    Args:
        expected_results: List of expected query results
        actual_results: List of actual query results
        execution_times: List of execution times in seconds
        query_qualities: List of query quality metric dictionaries
        
    Returns:
        Dict[str, float]: Calculated accuracy metrics
    """
    if not expected_results or len(expected_results) != len(actual_results):
        return {"accuracy_score": 0.0, "execution_success": 0.0, "result_match": 0.0, "query_quality": 0.0}
    
    # Execution accuracy (20%)
    execution_success = len([r for r in actual_results if r is not None]) / len(actual_results)
    
    # Result match (40%)
    matches = 0
    for expected, actual in zip(expected_results, actual_results):
        if actual is not None and _compare_results(expected, actual):
            matches += 1
    result_match = matches / len(expected_results)
    
    # Query quality score (40%)
    if query_qualities:
        quality_scores = []
        for quality in query_qualities:
            score = sum(quality.values()) / len(quality) if quality else 0
            quality_scores.append(score)
        query_quality = sum(quality_scores) / len(quality_scores)
    else:
        query_quality = 0.0
    
    # Final accuracy score
    accuracy_score = (
        0.20 * execution_success +
        0.40 * result_match +
        0.40 * query_quality
    )
    
    return {
        "accuracy_score": round(accuracy_score, 4),
        "execution_success": round(execution_success, 4),
        "result_match": round(result_match, 4),
        "query_quality": round(query_quality, 4),
        "avg_execution_time": round(sum(execution_times) / len(execution_times), 4) if execution_times else 0.0
    }


def _compare_results(expected: Any, actual: Any, tolerance: float = 0.01) -> bool:
    """
    Compare query results with tolerance for floating point numbers
    
    Args:
        expected: Expected result
        actual: Actual result
        tolerance: Tolerance for float comparison
        
    Returns:
        bool: True if results match within tolerance
    """
    if type(expected) != type(actual):
        return False
    
    if isinstance(expected, (int, float)) and isinstance(actual, (int, float)):
        return abs(expected - actual) <= tolerance
    
    elif isinstance(expected, list) and isinstance(actual, list):
        if len(expected) != len(actual):
            return False
        return all(_compare_results(e, a, tolerance) for e, a in zip(expected, actual))
    
    elif isinstance(expected, dict) and isinstance(actual, dict):
        if set(expected.keys()) != set(actual.keys()):
            return False
        return all(_compare_results(expected[k], actual[k], tolerance) for k in expected.keys())
    
    else:
        return expected == actual


def load_file_safely(file_path: Union[str, Path], encoding: str = 'utf-8') -> Optional[str]:
    """
    Safely load file content with error handling
    
    Args:
        file_path: Path to file
        encoding: File encoding
        
    Returns:
        Optional[str]: File content or None if error
    """
    try:
        path = Path(file_path)
        if not path.exists():
            logger = get_logger(__name__)
            logger.warning(f"File not found: {file_path}")
            return None
        
        with open(path, 'r', encoding=encoding) as f:
            return f.read()
            
    except Exception as e:
        logger = get_logger(__name__)
        logger.error(f"Error loading file {file_path}: {str(e)}")
        return None


def create_database_url(host: str, port: int, database: str, username: str, password: str) -> str:
    """
    Create PostgreSQL database URL
    
    Args:
        host: Database host
        port: Database port
        database: Database name
        username: Username
        password: Password
        
    Returns:
        str: Database URL
    """
    return f"postgresql://{username}:{password}@{host}:{port}/{database}"


def retry_with_backoff(max_retries: int = 3, backoff_factor: float = 1.0):
    """
    Decorator for retrying function with exponential backoff
    
    Args:
        max_retries: Maximum number of retry attempts
        backoff_factor: Backoff multiplier
        
    Returns:
        Callable: Decorator function
    """
    def decorator(func: Callable) -> Callable:
        @functools.wraps(func)
        def wrapper(*args, **kwargs):
            logger = get_logger(func.__module__)
            
            for attempt in range(max_retries + 1):
                try:
                    return func(*args, **kwargs)
                except Exception as e:
                    if attempt == max_retries:
                        logger.error(f"Function {func.__name__} failed after {max_retries} retries: {str(e)}")
                        raise
                    
                    wait_time = backoff_factor * (2 ** attempt)
                    logger.warning(f"Function {func.__name__} failed (attempt {attempt + 1}), retrying in {wait_time}s: {str(e)}")
                    time.sleep(wait_time)
            
        return wrapper
    return decorator


# Test Utility Functions for Accuracy Evaluation

def calculate_accuracy_metrics(expected_results: List[Any], actual_results: List[Any], 
                             execution_times: List[float], query_qualities: List[Dict]) -> Dict[str, float]:
    """
    Calculate comprehensive accuracy metrics following the project specification
    
    Formula from spec:
    accuracy_score = (
        0.20 * execution_success +    # Execution Accuracy: 20%
        0.40 * result_match +         # Result Match: 40%
        0.40 * query_quality          # Query Quality Score: 40%
    )
    
    Args:
        expected_results: Expected query results
        actual_results: Actual query results  
        execution_times: Query execution times
        query_qualities: Query quality scores with heuristic metrics
        
    Returns:
        Dict containing accuracy metrics following spec
    """
    total_queries = len(expected_results)
    if total_queries == 0:
        return {"accuracy_score": 0.0, "execution_success": 0.0, "result_match": 0.0}
    
    # 1. Execution Accuracy (20%): 1 if query executes without errors else 0
    successful_executions = sum(1 for result in actual_results if result is not None)
    execution_success = successful_executions / total_queries
    
    # 2. Result Match (40%): 1 if results match expected output else 0
    correct_results = 0
    for expected, actual in zip(expected_results, actual_results):
        if actual is not None:
            if isinstance(expected, (int, float)) and isinstance(actual, (int, float)):
                # Allow small floating point differences
                if abs(expected - actual) < 0.01:
                    correct_results += 1
            elif expected == actual:
                correct_results += 1
    
    result_match = correct_results / total_queries if total_queries > 0 else 0
    
    # 3. Query Quality Score (40%): Mean of quality metrics
    # quality_metrics = {
    #     'uses_proper_joins': 0/1,     # No cartesian products
    #     'has_necessary_where': 0/1,   # Proper filtering
    #     'correct_group_by': 0/1,      # Appropriate grouping
    #     'efficient_indexing': 0/1,    # Uses indexes effectively
    #     'execution_time': 0/1         # < 1 second
    # }
    
    total_quality_score = 0.0
    for quality_data in query_qualities:
        if isinstance(quality_data, dict) and "heuristic_metrics" in quality_data:
            # Use detailed heuristic metrics if available
            metrics = quality_data["heuristic_metrics"]
            quality_score = (
                metrics.get("uses_proper_joins", 0) +
                metrics.get("has_necessary_where", 0) +
                metrics.get("correct_group_by", 0) +
                metrics.get("efficient_indexing", 0) +
                metrics.get("execution_time", 0)
            ) / 5.0  # Average of 5 metrics
        else:
            # Fallback to simple score if detailed metrics not available
            quality_score = quality_data.get("score", 0) if isinstance(quality_data, dict) else 0
        
        total_quality_score += quality_score
    
    query_quality = total_quality_score / len(query_qualities) if query_qualities else 0
    
    # Final Accuracy Score according to spec (Listing 4)
    accuracy_score = (
        0.20 * execution_success +    # 20%
        0.40 * result_match +         # 40%
        0.40 * query_quality          # 40%
    )
    
    # Calculate additional metrics for reporting
    avg_execution_time = sum(execution_times) / len(execution_times) if execution_times else 0
    
    return {
        "accuracy_score": accuracy_score,
        "execution_success": execution_success,
        "result_match": result_match,
        "query_quality": query_quality,
        "avg_execution_time": avg_execution_time,
        # Keep these for backwards compatibility
        "avg_quality_score": query_quality,
        "time_score": max(0, min(1, (1.0 - avg_execution_time) / 1.0))  # < 1 second is good
    }


def calculate_query_heuristic_metrics(sql_query: str, execution_time: float, 
                                    expected_patterns: List[str] = None) -> Dict[str, float]:
    """
    Calculate heuristic quality metrics for a SQL query according to project spec
    
    Args:
        sql_query: The generated SQL query
        execution_time: Query execution time in seconds
        expected_patterns: Expected SQL patterns for this query type
        
    Returns:
        Dict with heuristic metrics (each 0 or 1)
    """
    if not sql_query:
        return {
            "uses_proper_joins": 0,
            "has_necessary_where": 0,
            "correct_group_by": 0,
            "efficient_indexing": 0,
            "execution_time": 0
        }
    
    sql_upper = sql_query.upper()
    metrics = {}
    
    # 1. uses_proper_joins: No cartesian products (0/1)
    if "JOIN" in sql_upper:
        # Has JOIN and ON clause - good
        if " ON " in sql_upper:
            metrics["uses_proper_joins"] = 1
        else:
            metrics["uses_proper_joins"] = 0
    elif "," in sql_query and "FROM" in sql_upper:
        # Old-style comma joins - bad (cartesian product risk)
        table_count = sql_query.count(",") + 1
        if table_count > 1:
            metrics["uses_proper_joins"] = 0
        else:
            metrics["uses_proper_joins"] = 1
    else:
        # Single table or no joins
        metrics["uses_proper_joins"] = 1
    
    # 2. has_necessary_where: Proper filtering (0/1)
    if "WHERE" in sql_upper:
        metrics["has_necessary_where"] = 1
    elif any(agg in sql_upper for agg in ["COUNT", "SUM", "AVG", "MAX", "MIN"]):
        # Aggregate queries might not need WHERE
        metrics["has_necessary_where"] = 1
    else:
        # SELECT without WHERE might return too many rows
        metrics["has_necessary_where"] = 0
    
    # 3. correct_group_by: Appropriate grouping (0/1)
    has_aggregation = any(agg in sql_upper for agg in ["COUNT", "SUM", "AVG", "MAX", "MIN"])
    has_group_by = "GROUP BY" in sql_upper
    
    if has_aggregation and has_group_by:
        metrics["correct_group_by"] = 1
    elif not has_aggregation and not has_group_by:
        metrics["correct_group_by"] = 1
    elif has_aggregation and not has_group_by:
        # Check if it's a simple aggregation (COUNT(*) without grouping is OK)
        if "COUNT(*)" in sql_upper or "COUNT(1)" in sql_upper:
            metrics["correct_group_by"] = 1
        else:
            metrics["correct_group_by"] = 0
    else:
        metrics["correct_group_by"] = 0
    
    # 4. efficient_indexing: Uses indexes effectively (0/1)
    # This is simplified - assumes queries with WHERE on key columns use indexes
    if "WHERE" in sql_upper:
        # Check for indexed columns (simplified heuristic)
        indexed_patterns = ["id", "customer_id", "product_id", "order_id", "employee_id"]
        has_indexed_column = any(pattern in sql_query.lower() for pattern in indexed_patterns)
        metrics["efficient_indexing"] = 1 if has_indexed_column else 0
    else:
        metrics["efficient_indexing"] = 1  # No WHERE clause, no indexing concern
    
    # 5. execution_time: < 1 second (0/1)
    metrics["execution_time"] = 1 if execution_time < 1.0 else 0
    
    return metrics


def evaluate_join_accuracy(expected_join: Dict, actual_join: Dict) -> float:
    """
    Evaluate accuracy of JOIN operations
    
    Args:
        expected_join: Expected JOIN structure
        actual_join: Actual JOIN structure
        
    Returns:
        Accuracy score between 0 and 1
    """
    score = 0.0
    
    # Check table inclusion (40% weight)
    expected_tables = set(expected_join.get("tables", []))
    actual_tables = set(actual_join.get("tables", []))
    
    if expected_tables:
        table_overlap = len(expected_tables.intersection(actual_tables))
        table_score = table_overlap / len(expected_tables)
        score += table_score * 0.4
    
    # Check JOIN type (30% weight)
    expected_type = expected_join.get("join_type", "").upper()
    actual_type = actual_join.get("join_type", "").upper()
    
    if expected_type == actual_type:
        score += 0.3
    elif expected_type in ["INNER", "LEFT", "RIGHT"] and actual_type in ["INNER", "LEFT", "RIGHT"]:
        score += 0.15  # Partial credit for similar JOIN types
    
    # Check if all expected tables are included (30% weight)
    if expected_tables.issubset(actual_tables):
        score += 0.3
    
    return min(1.0, score)


def evaluate_aggregation_accuracy(expected_agg: Dict, actual_agg: Dict) -> float:
    """
    Evaluate accuracy of aggregation operations
    
    Args:
        expected_agg: Expected aggregation structure
        actual_agg: Actual aggregation structure
        
    Returns:
        Accuracy score between 0 and 1
    """
    score = 0.0
    
    # Check aggregation function (40% weight)
    expected_func = expected_agg.get("function", "").upper()
    actual_func = actual_agg.get("function", "").upper()
    
    if expected_func == actual_func:
        score += 0.4
    elif expected_func in ["SUM", "AVG", "COUNT"] and actual_func in ["SUM", "AVG", "COUNT"]:
        score += 0.2  # Partial credit for similar functions
    
    # Check column accuracy (30% weight)
    expected_col = expected_agg.get("column", "")
    actual_col = actual_agg.get("column", "")
    
    if expected_col == actual_col:
        score += 0.3
    
    # Check GROUP BY accuracy (30% weight)
    expected_groups = set(expected_agg.get("group_by", []))
    actual_groups = set(actual_agg.get("group_by", []))
    
    if expected_groups == actual_groups:
        score += 0.3
    elif expected_groups.intersection(actual_groups):
        overlap_ratio = len(expected_groups.intersection(actual_groups)) / len(expected_groups)
        score += 0.3 * overlap_ratio
    
    return min(1.0, score)


def calculate_complex_query_accuracy(metrics: Dict[str, float]) -> float:
    """
    Calculate overall accuracy score for complex queries
    
    Args:
        metrics: Dictionary of accuracy metrics
        
    Returns:
        Overall accuracy score
    """
    weights = {
        "sql_structure_score": 0.25,
        "logic_correctness_score": 0.30,
        "performance_score": 0.15,
        "completeness_score": 0.20,
        "complexity_appropriateness": 0.10
    }
    
    total_score = 0.0
    total_weight = 0.0
    
    for metric, weight in weights.items():
        if metric in metrics:
            total_score += metrics[metric] * weight
            total_weight += weight
    
    return total_score / total_weight if total_weight > 0 else 0.0


def detect_sql_features(sql_query: str) -> List[str]:
    """
    Detect advanced SQL features in a query
    
    Args:
        sql_query: SQL query string
        
    Returns:
        List of detected features
    """
    features = []
    sql_upper = sql_query.upper()
    
    # Check for Common Table Expressions
    if "WITH" in sql_upper:
        features.append("CTE")
        
    # Check for recursive CTEs
    if "WITH RECURSIVE" in sql_upper or "RECURSIVE" in sql_upper:
        features.append("RECURSIVE")
    
    # Check for window functions
    window_keywords = ["OVER", "ROW_NUMBER", "RANK", "DENSE_RANK", "LAG", "LEAD", "FIRST_VALUE", "LAST_VALUE"]
    if any(keyword in sql_upper for keyword in window_keywords):
        features.append("WINDOW_FUNCTIONS")
    
    # Check for subqueries
    if sql_upper.count("SELECT") > 1:
        features.append("SUBQUERIES")
    
    # Check for JOINs
    join_keywords = ["JOIN", "INNER JOIN", "LEFT JOIN", "RIGHT JOIN", "FULL JOIN"]
    if any(keyword in sql_upper for keyword in join_keywords):
        features.append("JOINS")
    
    # Check for aggregation
    agg_keywords = ["GROUP BY", "HAVING", "SUM", "COUNT", "AVG", "MAX", "MIN"]
    if any(keyword in sql_upper for keyword in agg_keywords):
        features.append("AGGREGATION")
    
    # Check for advanced clauses
    if "CASE WHEN" in sql_upper:
        features.append("CONDITIONAL_LOGIC")
        
    if "UNION" in sql_upper:
        features.append("UNION")
        
    if "EXISTS" in sql_upper:
        features.append("EXISTS_CLAUSE")
    
    return features


def suggest_query_optimizations(sql_query: str) -> List[str]:
    """
    Suggest optimizations for SQL queries
    
    Args:
        sql_query: SQL query string
        
    Returns:
        List of optimization suggestions
    """
    suggestions = []
    sql_upper = sql_query.upper()
    
    # Check for comma-separated JOINs (old style)
    if "FROM" in sql_upper and "," in sql_query:
        table_count = sql_query.count(",") + 1
        if table_count > 1 and "JOIN" not in sql_upper:
            suggestions.append("Consider using explicit JOIN syntax instead of comma-separated tables for better readability and performance")
    
    # Check for SELECT *
    if "SELECT *" in sql_upper:
        suggestions.append("Consider selecting only the columns you need instead of using SELECT * for better performance")
    
    # Check for missing WHERE clauses on large tables
    if "FROM" in sql_upper and "WHERE" not in sql_upper and "GROUP BY" not in sql_upper:
        suggestions.append("Consider adding WHERE clauses to filter data and improve query performance")
    
    # Check for subqueries that could be JOINs
    if sql_upper.count("SELECT") > 2:  # Multiple subqueries
        suggestions.append("Consider whether some subqueries could be rewritten as JOINs for better performance")
    
    # Check for DISTINCT without ORDER BY
    if "DISTINCT" in sql_upper and "ORDER BY" not in sql_upper:
        suggestions.append("Consider adding ORDER BY when using DISTINCT for consistent results")
    
    # Check for potential indexing opportunities
    if "WHERE" in sql_upper:
        suggestions.append("Ensure appropriate indexes exist on columns used in WHERE clauses")
    
    return suggestions


# Initialize logging
setup_logging()


if __name__ == "__main__":
    # Test utilities
    logger = get_logger(__name__)
    logger.info("Testing utilities module")
    
    # Test data validation
    test_data = {"name": "test", "age": "25", "active": "true"}
    schema = {"name": str, "age": int, "active": bool}
    validated = validate_data_types(test_data, schema)
    print(f"Validated data: {validated}")
    
    # Test accuracy metrics
    expected = [1, 2, 3]
    actual = [1, 2, 3]
    times = [0.1, 0.2, 0.15]
    qualities = [{"score": 0.9}, {"score": 0.8}, {"score": 0.85}]
    metrics = calculate_accuracy_metrics(expected, actual, times, qualities)
    print(f"Accuracy metrics: {metrics}")