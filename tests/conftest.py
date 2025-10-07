"""
Pytest Configuration and Fixtures
Configuration validation and test environment setup
Shared test utilities and fixtures for all test modules
Mock configurations for Gemini API
Database connection setup for Northwind schema
"""

import pytest
import psycopg2
import os
import sys
import time
import pandas as pd
from pathlib import Path
from unittest.mock import Mock, patch
from typing import Generator, Dict, Any

# Add src to path
sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from config import DatabaseConfig, GeminiConfig, SecurityConfig, ApplicationConfig
from query_validator import QueryValidator
from utils import get_logger, setup_logging, validate_data_types, format_query_result, sanitize_string, calculate_accuracy_metrics, calculate_query_heuristic_metrics, load_file_safely, create_database_url, retry_with_backoff, _compare_results, evaluate_join_accuracy, evaluate_aggregation_accuracy, calculate_complex_query_accuracy, detect_sql_features, suggest_query_optimizations, measure_execution_time

logger = get_logger(__name__)


@pytest.fixture(scope="session")
def test_database_config():
    """Test database configuration"""
    # Create a basic DatabaseConfig instance and override test values
    config = DatabaseConfig()
    config.host = "localhost"
    config.port = 5432
    config.name = "test_northwind"
    config.user = "admin"
    config.password = "password"
    config.readonly_user = "test_readonly"
    config.readonly_password = "test_password"
    return config


@pytest.fixture(scope="session")
def test_gemini_config():
    """Mock Gemini configuration for testing"""
    config = GeminiConfig()
    config.api_key = "test_api_key"
    config.model = "gemini-pro"
    config.max_tokens = 1024
    config.temperature = 0.1
    return config


@pytest.fixture(scope="session")
def test_security_config():
    """Test security configuration"""
    config = SecurityConfig()
    config.query_timeout = 5
    config.max_result_rows = 100  # Smaller for tests
    config.allowed_operations = ["SELECT"]
    return config


@pytest.fixture
def mock_gemini_api():
    """Mock Gemini API for testing"""
    with patch('google.generativeai.configure') as mock_configure, \
         patch('google.generativeai.GenerativeModel') as mock_model:
        
        # Mock response
        mock_response = Mock()
        mock_response.text = "SELECT * FROM customers WHERE country = 'Germany';"
        
        # Mock model instance
        mock_model_instance = Mock()
        mock_model_instance.generate_content.return_value = mock_response
        mock_model.return_value = mock_model_instance
        
        yield {
            'configure': mock_configure,
            'model': mock_model,
            'model_instance': mock_model_instance,
            'response': mock_response
        }


@pytest.fixture
def test_database_connection(test_database_config):
    """Database connection for testing"""
    conn = None
    try:
        conn = psycopg2.connect(
            host=test_database_config.host,
            port=test_database_config.port,
            database=test_database_config.name,
            user=test_database_config.user,
            password=test_database_config.password
        )
        yield conn
    except psycopg2.Error:
        # If test database doesn't exist, yield None
        yield None
    finally:
        if conn:
            conn.close()


@pytest.fixture
def query_validator():
    """Query validator instance for testing"""
    return QueryValidator()


@pytest.fixture
def sample_valid_queries():
    """Sample valid SQL queries for testing"""
    return [
        "SELECT * FROM customers;",
        "SELECT name, email FROM customers WHERE country = 'Germany';",
        "SELECT COUNT(*) FROM orders WHERE order_date > '2023-01-01';",
        "SELECT c.company_name, COUNT(o.order_id) as order_count FROM customers c LEFT JOIN orders o ON c.customer_id = o.customer_id GROUP BY c.company_name;",
        "SELECT product_name, unit_price FROM products WHERE unit_price > (SELECT AVG(unit_price) FROM products);"
    ]


@pytest.fixture
def sample_invalid_queries():
    """Sample invalid SQL queries for testing"""
    return [
        "DROP TABLE customers;",
        "INSERT INTO customers VALUES ('test', 'test');",
        "UPDATE customers SET company_name = 'test';",
        "DELETE FROM customers WHERE customer_id = 'test';",
        "SELECT * FROM pg_tables;",
        "CREATE TABLE test (id int);",
        "SELECT * FROM customers; DROP TABLE orders;",
        "SELECT * FROM customers WHERE 1=1; --"
    ]


@pytest.fixture
def sample_natural_language_questions():
    """Sample natural language questions for testing"""
    return {
        "simple": [
            "How many customers are there?",
            "List all products",
            "What is the most expensive product?",
            "Show customers from Germany",
            "How many orders were placed in 1997?"
        ],
        "intermediate": [
            "What is the total revenue by category?",
            "Which employee has the most orders?",
            "Show monthly sales for 1997",
            "Top 5 customers by order value",
            "Average order value by country",
            "Which products are out of stock?",
            "Orders per shipping company",
            "Revenue by supplier",
            "Customers who ordered every quarter in 1997",
            "Average delivery time by shipper"
        ],
        "complex": [
            "Average order value by customer sorted by lifetime value",
            "Products with above-average margins ordered together",
            "Year-over-year sales growth by category",
            "Customers who ordered from all categories",
            "Most profitable month per employee"
        ]
    }


@pytest.fixture
def expected_query_results():
    """Expected results for accuracy testing"""
    return {
        "customer_count": 91,  # Adjust based on actual Northwind data
        "product_count": 77,
        "order_count": 830,
        "category_count": 8,
        "employee_count": 9
    }


@pytest.fixture(autouse=True)
def setup_test_environment(monkeypatch):
    """Setup test environment variables"""
    monkeypatch.setenv("DB_HOST", "localhost")
    monkeypatch.setenv("DB_PORT", "5432")
    monkeypatch.setenv("DB_NAME", "test_northwind")
    monkeypatch.setenv("DB_USER", "postgres")
    monkeypatch.setenv("DB_PASSWORD", "password")
    monkeypatch.setenv("GEMINI_API_KEY", "test_api_key")
    monkeypatch.setenv("DEBUG", "True")
    monkeypatch.setenv("LOG_LEVEL", "DEBUG")


class DatabaseTestHelper:
    """Helper class for database testing"""
    
    @staticmethod
    def create_test_table(connection, table_name: str, schema: str):
        """Create a test table"""
        with connection.cursor() as cur:
            cur.execute(f"DROP TABLE IF EXISTS {table_name};")
            cur.execute(schema)
            connection.commit()
    
    @staticmethod
    def insert_test_data(connection, table_name: str, data: list):
        """Insert test data"""
        with connection.cursor() as cur:
            for row in data:
                placeholders = ", ".join(["%s"] * len(row))
                cur.execute(f"INSERT INTO {table_name} VALUES ({placeholders});", row)
            connection.commit()
    
    @staticmethod
    def cleanup_test_table(connection, table_name: str):
        """Clean up test table"""
        with connection.cursor() as cur:
            cur.execute(f"DROP TABLE IF EXISTS {table_name};")
            connection.commit()


@pytest.fixture
def db_helper():
    """Database test helper"""
    return DatabaseTestHelper


# Pytest configuration
def pytest_configure(config):
    """Configure pytest"""
    config.addinivalue_line(
        "markers", "integration: mark test as integration test"
    )
    config.addinivalue_line(
        "markers", "accuracy: mark test as accuracy test"
    )
    config.addinivalue_line(
        "markers", "slow: mark test as slow running"
    )


def pytest_collection_modifyitems(config, items):
    """Modify test collection"""
    for item in items:
        # Add slow marker to accuracy tests
        if "accuracy" in item.keywords:
            item.add_marker(pytest.mark.slow)
        
        # Add integration marker to database tests
        if "database" in str(item.fspath) or "integration" in str(item.fspath):
            item.add_marker(pytest.mark.integration)


# ==================== UTILS.PY TEST CASES ====================

class TestUtilsDataValidation:
    """Test cases for data validation utilities"""
    
    def test_validate_data_types_basic(self):
        """Test basic data type validation"""
        data = {"name": "test", "age": "25", "active": "true"}
        schema = {"name": str, "age": int, "active": bool}
        result = validate_data_types(data, schema)
        
        assert result["name"] == "test"
        assert result["age"] == 25
        assert result["active"] is True
    
    def test_validate_data_types_none_values(self):
        """Test validation with None values"""
        data = {"name": None, "age": None, "active": None}
        schema = {"name": str, "age": int, "active": bool}
        result = validate_data_types(data, schema)
        
        assert result["name"] is None
        assert result["age"] is None
        assert result["active"] is None
    
    def test_validate_data_types_bool_strings(self):
        """Test boolean validation with different string values"""
        test_cases = [
            ("true", True), ("false", False), ("1", True), ("0", False),
            ("yes", True), ("no", False), ("on", True), ("off", False)
        ]
        schema = {"active": bool}
        
        for input_val, expected in test_cases:
            data = {"active": input_val}
            result = validate_data_types(data, schema)
            assert result["active"] == expected, f"Failed for {input_val}"
    
    def test_validate_data_types_invalid_type(self):
        """Test validation with invalid type conversion"""
        data = {"age": "invalid_number"}
        schema = {"age": int}
        
        with pytest.raises(ValueError, match="Invalid type for age"):
            validate_data_types(data, schema)
    
    def test_validate_data_types_missing_key(self):
        """Test validation with missing keys"""
        data = {"name": "test"}
        schema = {"name": str, "age": int}
        result = validate_data_types(data, schema)
        
        assert result["name"] == "test"
        assert "age" not in result


class TestUtilsFormatting:
    """Test cases for formatting utilities"""
    
    def test_format_query_result_dataframe_json(self):
        """Test DataFrame formatting to JSON"""
        import pandas as pd
        df = pd.DataFrame({"name": ["Alice", "Bob"], "age": [25, 30]})
        result = format_query_result(df, "json")
        
        assert isinstance(result, str)
        assert "Alice" in result
        assert "Bob" in result
    
    def test_format_query_result_dataframe_dict(self):
        """Test DataFrame formatting to dict"""
        import pandas as pd
        df = pd.DataFrame({"name": ["Alice", "Bob"], "age": [25, 30]})
        result = format_query_result(df, "dict")
        
        assert isinstance(result, list)
        assert len(result) == 2
        assert result[0]["name"] == "Alice"
    
    def test_format_query_result_list(self):
        """Test list formatting"""
        data = [{"name": "Alice"}, {"name": "Bob"}]
        result_json = format_query_result(data, "json")
        result_list = format_query_result(data, "list")
        
        assert isinstance(result_json, str)
        assert result_list == data
    
    def test_format_query_result_dict(self):
        """Test dict formatting"""
        data = {"name": "Alice", "age": 25}
        result_json = format_query_result(data, "json")
        result_dict = format_query_result(data, "dict")
        
        assert isinstance(result_json, str)
        assert result_dict == data
    
    def test_sanitize_string_basic(self):
        """Test basic string sanitization"""
        text = "  Hello World  "
        result = sanitize_string(text)
        assert result == "Hello World"
    
    def test_sanitize_string_length_limit(self):
        """Test string length limiting"""
        text = "a" * 1500
        result = sanitize_string(text, max_length=100)
        assert len(result) == 100
    
    def test_sanitize_string_control_chars(self):
        """Test removal of control characters"""
        text = "Hello\x00\x01World\x1f"
        result = sanitize_string(text)
        assert result == "HelloWorld"
    
    def test_sanitize_string_non_string_input(self):
        """Test sanitization with non-string input"""
        result = sanitize_string(123)
        assert result == "123"


class TestUtilsAccuracyMetrics:
    """Test cases for accuracy metric calculations"""
    
    def test_calculate_accuracy_metrics_perfect_match(self):
        """Test accuracy calculation with perfect matches"""
        expected = [1, 2, 3]
        actual = [1, 2, 3]
        times = [0.1, 0.2, 0.15]
        qualities = [{"score": 1.0}, {"score": 1.0}, {"score": 1.0}]
        
        result = calculate_accuracy_metrics(expected, actual, times, qualities)
        
        assert result["execution_success"] == 1.0
        assert result["result_match"] == 1.0
        assert result["query_quality"] == 1.0
        assert result["accuracy_score"] == 1.0
    
    def test_calculate_accuracy_metrics_partial_match(self):
        """Test accuracy calculation with partial matches"""
        expected = [1, 2, 3]
        actual = [1, None, 3]  # One failure
        times = [0.1, 0.2, 0.15]
        qualities = [{"score": 0.8}, {"score": 0.0}, {"score": 0.9}]
        
        result = calculate_accuracy_metrics(expected, actual, times, qualities)
        
        assert result["execution_success"] == 2/3  # 2 successful out of 3
        assert result["result_match"] == 2/3  # 2 matches out of 3
        assert abs(result["query_quality"] - 0.566667) < 0.01  # Average quality
    
    def test_calculate_accuracy_metrics_empty_input(self):
        """Test accuracy calculation with empty inputs"""
        result = calculate_accuracy_metrics([], [], [], [])
        
        assert result["accuracy_score"] == 0.0
        assert result["execution_success"] == 0.0
        assert result["result_match"] == 0.0
    
    def test_calculate_query_heuristic_metrics_basic(self):
        """Test heuristic metrics calculation"""
        sql = "SELECT * FROM customers WHERE customer_id = 'ALFKI'"
        execution_time = 0.5
        
        result = calculate_query_heuristic_metrics(sql, execution_time)
        
        assert "uses_proper_joins" in result
        assert "has_necessary_where" in result
        assert "correct_group_by" in result
        assert "efficient_indexing" in result
        assert "execution_time" in result
        
        assert result["has_necessary_where"] == 1  # Has WHERE clause
        assert result["execution_time"] == 1  # < 1 second
    
    def test_calculate_query_heuristic_metrics_joins(self):
        """Test heuristic metrics for JOIN queries"""
        sql = "SELECT * FROM customers c INNER JOIN orders o ON c.customer_id = o.customer_id"
        execution_time = 0.8
        
        result = calculate_query_heuristic_metrics(sql, execution_time)
        
        assert result["uses_proper_joins"] == 1  # Proper JOIN with ON
        assert result["execution_time"] == 1  # < 1 second
    
    def test_calculate_query_heuristic_metrics_aggregation(self):
        """Test heuristic metrics for aggregation queries"""
        sql = "SELECT COUNT(*) FROM customers"
        execution_time = 0.3
        
        result = calculate_query_heuristic_metrics(sql, execution_time)
        
        assert result["correct_group_by"] == 1  # COUNT(*) doesn't need GROUP BY
        assert result["has_necessary_where"] == 1  # Aggregation query


class TestUtilsFileOperations:
    """Test cases for file operation utilities"""
    
    def test_load_file_safely_success(self, tmp_path):
        """Test successful file loading"""
        test_file = tmp_path / "test.txt"
        test_content = "Hello World"
        test_file.write_text(test_content)
        
        result = load_file_safely(test_file)
        assert result == test_content
    
    def test_load_file_safely_not_found(self):
        """Test file loading with non-existent file"""
        result = load_file_safely("non_existent_file.txt")
        assert result is None
    
    def test_create_database_url(self):
        """Test database URL creation"""
        url = create_database_url("localhost", 5432, "testdb", "user", "pass")
        expected = "postgresql://user:pass@localhost:5432/testdb"
        assert url == expected


class TestUtilsComparisonFunctions:
    """Test cases for comparison utilities"""
    
    def test_compare_results_basic_types(self):
        """Test basic type comparison"""
        assert _compare_results(1, 1) is True
        assert _compare_results(1, 2) is False
        assert _compare_results("hello", "hello") is True
        assert _compare_results("hello", "world") is False
    
    def test_compare_results_float_tolerance(self):
        """Test float comparison with tolerance"""
        assert _compare_results(1.0, 1.005, tolerance=0.01) is True
        assert _compare_results(1.0, 1.05, tolerance=0.01) is False
    
    def test_compare_results_lists(self):
        """Test list comparison"""
        assert _compare_results([1, 2, 3], [1, 2, 3]) is True
        assert _compare_results([1, 2, 3], [1, 2, 4]) is False
        assert _compare_results([1, 2], [1, 2, 3]) is False
    
    def test_compare_results_dicts(self):
        """Test dictionary comparison"""
        dict1 = {"a": 1, "b": 2}
        dict2 = {"a": 1, "b": 2}
        dict3 = {"a": 1, "b": 3}
        dict4 = {"a": 1, "c": 2}
        
        assert _compare_results(dict1, dict2) is True
        assert _compare_results(dict1, dict3) is False
        assert _compare_results(dict1, dict4) is False


class TestUtilsJoinEvaluation:
    """Test cases for JOIN evaluation utilities"""
    
    def test_evaluate_join_accuracy_perfect(self):
        """Test perfect JOIN accuracy"""
        expected = {
            "tables": ["customers", "orders"],
            "join_type": "INNER"
        }
        actual = {
            "tables": ["customers", "orders"],
            "join_type": "INNER"
        }
        
        score = evaluate_join_accuracy(expected, actual)
        assert score == 1.0
    
    def test_evaluate_join_accuracy_partial(self):
        """Test partial JOIN accuracy"""
        expected = {
            "tables": ["customers", "orders"],
            "join_type": "INNER"
        }
        actual = {
            "tables": ["customers"],
            "join_type": "LEFT"
        }
        
        score = evaluate_join_accuracy(expected, actual)
        assert 0 < score < 1.0


class TestUtilsAggregationEvaluation:
    """Test cases for aggregation evaluation utilities"""
    
    def test_evaluate_aggregation_accuracy_perfect(self):
        """Test perfect aggregation accuracy"""
        expected = {
            "function": "SUM",
            "column": "amount",
            "group_by": ["category"]
        }
        actual = {
            "function": "SUM",
            "column": "amount",
            "group_by": ["category"]
        }
        
        score = evaluate_aggregation_accuracy(expected, actual)
        assert score == 1.0


class TestUtilsSQLFeatureDetection:
    """Test cases for SQL feature detection"""
    
    def test_detect_sql_features_basic(self):
        """Test basic SQL feature detection"""
        sql = "SELECT * FROM customers"
        features = detect_sql_features(sql)
        assert len(features) == 0  # No advanced features
    
    def test_detect_sql_features_with_joins(self):
        """Test feature detection with JOINs"""
        sql = "SELECT * FROM customers c INNER JOIN orders o ON c.id = o.customer_id"
        features = detect_sql_features(sql)
        assert "JOINS" in features
    
    def test_detect_sql_features_with_cte(self):
        """Test feature detection with CTEs"""
        sql = "WITH sales AS (SELECT * FROM orders) SELECT * FROM sales"
        features = detect_sql_features(sql)
        assert "CTE" in features
    
    def test_detect_sql_features_with_window_functions(self):
        """Test feature detection with window functions"""
        sql = "SELECT *, ROW_NUMBER() OVER (ORDER BY id) FROM customers"
        features = detect_sql_features(sql)
        assert "WINDOW_FUNCTIONS" in features
    
    def test_detect_sql_features_with_aggregation(self):
        """Test feature detection with aggregation"""
        sql = "SELECT COUNT(*) FROM customers GROUP BY country"
        features = detect_sql_features(sql)
        assert "AGGREGATION" in features


class TestUtilsQueryOptimization:
    """Test cases for query optimization suggestions"""
    
    def test_suggest_query_optimizations_select_star(self):
        """Test optimization suggestions for SELECT *"""
        sql = "SELECT * FROM customers"
        suggestions = suggest_query_optimizations(sql)
        
        assert any("SELECT *" in suggestion for suggestion in suggestions)
    
    def test_suggest_query_optimizations_comma_joins(self):
        """Test optimization suggestions for comma-separated JOINs"""
        sql = "SELECT * FROM customers c, orders o WHERE c.id = o.customer_id"
        suggestions = suggest_query_optimizations(sql)
        
        assert any("explicit JOIN" in suggestion for suggestion in suggestions)
    
    def test_suggest_query_optimizations_no_where(self):
        """Test optimization suggestions for missing WHERE clauses"""
        sql = "SELECT * FROM customers"
        suggestions = suggest_query_optimizations(sql)
        
        assert any("WHERE" in suggestion for suggestion in suggestions)


class TestUtilsComplexQueryAccuracy:
    """Test cases for complex query accuracy calculation"""
    
    def test_calculate_complex_query_accuracy(self):
        """Test complex query accuracy calculation"""
        metrics = {
            "sql_structure_score": 0.9,
            "logic_correctness_score": 0.8,
            "performance_score": 0.7,
            "completeness_score": 0.85,
            "complexity_appropriateness": 0.9
        }
        
        score = calculate_complex_query_accuracy(metrics)
        expected = (0.9 * 0.25 + 0.8 * 0.30 + 0.7 * 0.15 + 0.85 * 0.20 + 0.9 * 0.10)
        assert abs(score - expected) < 0.01
    
    def test_calculate_complex_query_accuracy_partial_metrics(self):
        """Test complex query accuracy with partial metrics"""
        metrics = {
            "sql_structure_score": 0.9,
            "logic_correctness_score": 0.8
        }
        
        score = calculate_complex_query_accuracy(metrics)
        assert 0 <= score <= 1.0


class TestUtilsRetryDecorator:
    """Test cases for retry decorator"""
    
    def test_retry_with_backoff_success(self):
        """Test retry decorator with successful function"""
        @retry_with_backoff(max_retries=2, backoff_factor=0.1)
        def success_function():
            return "success"
        
        result = success_function()
        assert result == "success"
    
    def test_retry_with_backoff_eventual_success(self):
        """Test retry decorator with eventual success"""
        call_count = 0
        
        @retry_with_backoff(max_retries=3, backoff_factor=0.01)
        def flaky_function():
            nonlocal call_count
            call_count += 1
            if call_count < 3:
                raise ValueError("Temporary failure")
            return "success"
        
        result = flaky_function()
        assert result == "success"
        assert call_count == 3
    
    def test_retry_with_backoff_final_failure(self):
        """Test retry decorator with final failure"""
        @retry_with_backoff(max_retries=2, backoff_factor=0.01)
        def failing_function():
            raise ValueError("Persistent failure")
        
        with pytest.raises(ValueError, match="Persistent failure"):
            failing_function()


# ==================== CONFIG.PY TEST CASES ====================

class TestConfigDataValidation:
    """Test cases for config module data validation"""
    
    def test_database_config_creation(self):
        """Test DatabaseConfig creation and validation"""
        config = DatabaseConfig()
        assert config is not None
        assert hasattr(config, 'host')
        assert hasattr(config, 'port')
        assert hasattr(config, 'name')
    
    def test_gemini_config_creation(self):
        """Test GeminiConfig creation and validation"""
        config = GeminiConfig()
        assert config is not None
        assert hasattr(config, 'api_key')
        assert hasattr(config, 'model')
        # Test API key validation
        assert config.validate_api_key() is True
    
    def test_security_config_creation(self):
        """Test SecurityConfig creation and validation"""
        config = SecurityConfig()
        assert config is not None
        assert hasattr(config, 'query_timeout')
        assert hasattr(config, 'max_result_rows')


class TestConfigAdditionalFunctions:
    """Test cases for additional config module functions"""
    
    def test_get_database_config(self):
        """Test get_database_config function"""
        from config import get_database_config
        db_config = get_database_config()
        assert isinstance(db_config, DatabaseConfig)
    
    def test_get_gemini_config(self):
        """Test get_gemini_config function"""
        from config import get_gemini_config
        gemini_config = get_gemini_config()
        assert isinstance(gemini_config, GeminiConfig)
    
    def test_get_security_config(self):
        """Test get_security_config function"""
        from config import get_security_config
        security_config = get_security_config()
        assert isinstance(security_config, SecurityConfig)
    
    def test_validate_configuration(self):
        """Test validate_configuration function"""
        from config import validate_configuration
        # Should not raise an exception
        validate_configuration()
    
    def test_print_configuration(self):
        """Test print_configuration function"""
        from config import print_configuration
        import io
        import sys
        
        # Capture stdout
        captured_output = io.StringIO()
        sys.stdout = captured_output
        
        try:
            print_configuration()
            output = captured_output.getvalue()
            # Check that it printed something
            assert len(output) > 0
            assert "CONFIGURATION" in output
        finally:
            sys.stdout = sys.__stdout__


class TestConfigEnvironmentOverrides:
    """Test cases for environment variable overrides"""
    
    def test_database_config_with_env_vars(self):
        """Test DatabaseConfig with environment variables"""
        import os
        
        # Test with custom environment variables
        old_host = os.environ.get('DB_HOST')
        old_port = os.environ.get('DB_PORT') 
        
        try:
            os.environ['DB_HOST'] = 'test_host'
            os.environ['DB_PORT'] = '9999'
            
            # Create new config instance
            config = DatabaseConfig()
            assert config.host == 'test_host'
            assert config.port == 9999
            
        finally:
            # Restore original values
            if old_host is not None:
                os.environ['DB_HOST'] = old_host
            else:
                os.environ.pop('DB_HOST', None)
            if old_port is not None:
                os.environ['DB_PORT'] = old_port
            else:
                os.environ.pop('DB_PORT', None)
    
    def test_application_config_debug_flag(self):
        """Test ApplicationConfig debug flag parsing"""
        import os
        
        old_debug = os.environ.get('DEBUG')
        
        try:
            # Test various debug values
            for debug_val in ['true', '1', 'yes', 'on']:
                os.environ['DEBUG'] = debug_val
                config = ApplicationConfig()
                assert config.debug is True
            
            for debug_val in ['false', '0', 'no', 'off']:
                os.environ['DEBUG'] = debug_val
                config = ApplicationConfig()
                assert config.debug is False
                
        finally:
            if old_debug is not None:
                os.environ['DEBUG'] = old_debug
            else:
                os.environ.pop('DEBUG', None)


# ==================== ADDITIONAL UTILS.PY TEST CASES ====================

class TestUtilsExecutionTimeDecorator:
    """Test cases for measure_execution_time decorator"""
    
    def test_measure_execution_time_success(self):
        """Test execution time decorator with successful function"""
        @measure_execution_time
        def test_func():
            time.sleep(0.01)
            return "success"
        
        result = test_func()
        assert result == "success"
    
    def test_measure_execution_time_with_exception(self):
        """Test execution time decorator with exception"""
        @measure_execution_time
        def test_func():
            time.sleep(0.01)
            raise ValueError("Test error")
        
        with pytest.raises(ValueError, match="Test error"):
            test_func()


class TestUtilsAdditionalFormatting:
    """Test cases for additional formatting scenarios"""
    
    def test_format_query_result_dataframe_list(self):
        """Test DataFrame formatting to list"""
        df = pd.DataFrame({"a": [1, 2], "b": [3, 4]})
        result = format_query_result(df, "list")
        expected = [[1, 3], [2, 4]]
        assert result == expected
    
    def test_format_query_result_dataframe_csv(self):
        """Test DataFrame formatting to CSV"""
        df = pd.DataFrame({"a": [1, 2], "b": [3, 4]})
        result = format_query_result(df, "csv")
        assert "a,b" in result
        assert "1,3" in result
        assert "2,4" in result
    
    def test_format_query_result_other_types_json(self):
        """Test formatting other types to JSON"""
        result = format_query_result("test_string", "json")
        expected = '{"result": "test_string"}'
        assert result == expected
    
    def test_format_query_result_other_types_dict(self):
        """Test formatting other types to dict"""
        result = format_query_result("test_string", "dict")
        expected = {"result": "test_string"}
        assert result == expected


class TestUtilsValidationAdditional:
    """Test cases for additional validation scenarios"""
    
    def test_validate_data_types_float_conversion(self):
        """Test float type conversion"""
        data = {"value": "3.14"}
        schema = {"value": float}
        result = validate_data_types(data, schema)
        assert result == {"value": 3.14}
    
    def test_validate_data_types_unknown_type(self):
        """Test unknown type handling"""
        data = {"value": "test"}
        schema = {"value": list}  # Unknown type handling
        result = validate_data_types(data, schema)
        assert result == {"value": "test"}


class TestUtilsQueryMetricsAdditional:
    """Test cases for additional query metrics scenarios"""
    
    def test_calculate_query_heuristic_metrics_empty_query(self):
        """Test heuristic metrics with empty query"""
        metrics = calculate_query_heuristic_metrics("", 0.5)
        expected = {
            "uses_proper_joins": 0,
            "has_necessary_where": 0,
            "correct_group_by": 0,
            "efficient_indexing": 0,
            "execution_time": 0
        }
        assert metrics == expected
    
    def test_calculate_query_heuristic_metrics_comma_joins(self):
        """Test comma joins detection"""
        query = "SELECT * FROM table1, table2 WHERE table1.id = table2.id"
        metrics = calculate_query_heuristic_metrics(query, 0.5)
        # Should detect comma joins as bad
        assert metrics["uses_proper_joins"] == 0
    
    def test_calculate_query_heuristic_metrics_join_without_on(self):
        """Test JOIN without ON clause"""
        query = "SELECT * FROM table1 JOIN table2"
        metrics = calculate_query_heuristic_metrics(query, 0.5)
        # Should detect missing ON clause
        assert metrics["uses_proper_joins"] == 0


class TestUtilsAccuracyMetricsAdditional:
    """Test cases for additional accuracy metrics scenarios"""
    
    def test_calculate_accuracy_metrics_with_heuristic_details(self):
        """Test accuracy calculation with detailed heuristic metrics"""
        expected_results = [[1, 2], [3, 4], [5, 6]]
        actual_results = [[1, 2], [3, 4], None]
        execution_times = [0.1, 0.2, 0.5]
        query_qualities = [
            {"heuristic_metrics": {
                "uses_proper_joins": 1,
                "has_necessary_where": 1,
                "correct_group_by": 0,
                "efficient_indexing": 1,
                "execution_time": 1
            }},
            {"score": 0.8},
            {"score": 0.5}
        ]
        
        result = calculate_accuracy_metrics(
            expected_results, actual_results, 
            execution_times, query_qualities
        )
        
        assert "accuracy_score" in result
        assert "execution_success" in result
    
    def test_calculate_accuracy_metrics_exact_match_fallback(self):
        """Test exact match fallback for result comparison"""
        expected_results = ["test"]
        actual_results = ["test"]
        execution_times = [0.1]
        query_qualities = [{"score": 0.8}]
        
        result = calculate_accuracy_metrics(
            expected_results, actual_results, 
            execution_times, query_qualities
        )
        
        assert result["result_match"] == 1.0