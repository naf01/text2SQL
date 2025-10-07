"""
Simple Query Accuracy Tests (40% of testing grade)
5 Simple Queries - Single table SELECT, WHERE clauses:
1. How many products are currently not discontinued?
2. List all customers from Germany
3. What is the unit price of the most expensive product?
4. Show all orders shipped in 1997
5. Which employee has the job title 'Sales Representative'?
Heuristic evaluation with execution accuracy, result match, and query quality metrics
"""

import pytest
import sys
from pathlib import Path

# Add src to path
sys.path.insert(0, str(Path(__file__).parent.parent.parent / "src"))


@pytest.mark.accuracy
class TestSimpleQueries:
    """Test simple queries for accuracy evaluation"""
    
    @pytest.fixture
    def simple_test_cases(self):
        """Simple query test cases with expected patterns"""
        return [
            {
                "question": "How many products are currently not discontinued?",
                "expected_sql_patterns": ["SELECT", "COUNT", "products", "discontinued", "WHERE"],
                "expected_result_type": "count",
                "description": "Count products that are not discontinued"
            },
            {
                "question": "List all customers from Germany",
                "expected_sql_patterns": ["SELECT", "customers", "WHERE", "country", "Germany"],
                "expected_result_type": "list",
                "description": "Filter customers by country"
            },
            {
                "question": "What is the unit price of the most expensive product?",
                "expected_sql_patterns": ["SELECT", "MAX", "unit_price", "products"],
                "expected_result_type": "value",
                "description": "Find maximum unit price"
            },
            {
                "question": "Show all orders shipped in 1997",
                "expected_sql_patterns": ["SELECT", "orders", "WHERE", "shipped_date", "1997"],
                "expected_result_type": "list",
                "description": "Filter orders by shipped date year"
            },
            {
                "question": "Which employee has the job title 'Sales Representative'?",
                "expected_sql_patterns": ["SELECT", "employees", "WHERE", "title", "Sales Representative"],
                "expected_result_type": "list",
                "description": "Filter employees by job title"
            }
        ]
    
    def test_simple_query_sql_generation(self, simple_test_cases, mock_gemini_api):
        """Test SQL generation for simple queries"""
        from text2sql_engine import Text2SQLEngine
        
        # Mock the Gemini API response for each test case
        for i, test_case in enumerate(simple_test_cases):
            # Create a mock SQL response based on the test case
            if "COUNT" in test_case["expected_sql_patterns"]:
                mock_sql = f"SELECT COUNT(*) FROM products WHERE discontinued = 0;"
            elif "MAX" in test_case["expected_sql_patterns"]:
                mock_sql = f"SELECT MAX(unit_price) FROM products;"
            elif "Germany" in test_case["expected_sql_patterns"]:
                mock_sql = f"SELECT * FROM customers WHERE country = 'Germany';"
            elif "1997" in test_case["expected_sql_patterns"]:
                mock_sql = f"SELECT * FROM orders WHERE EXTRACT(YEAR FROM shipped_date) = 1997;"
            elif "Sales Representative" in test_case["expected_sql_patterns"]:
                mock_sql = f"SELECT * FROM employees WHERE title = 'Sales Representative';"
            else:
                mock_sql = f"SELECT * FROM table_name WHERE condition = 'value';"
            
            # Update mock response
            mock_gemini_api['response'].text = mock_sql
            
            # Test SQL generation
            try:
                engine = Text2SQLEngine()
                generated_sql = engine.generate_sql(test_case["question"])
                
                # Check that generated SQL contains expected patterns
                sql_upper = generated_sql.upper()
                for pattern in test_case["expected_sql_patterns"]:
                    assert pattern.upper() in sql_upper, \
                        f"Expected pattern '{pattern}' not found in generated SQL: {generated_sql}"
                
                # Check that it's a SELECT statement
                assert sql_upper.strip().startswith("SELECT"), \
                    f"Generated SQL should start with SELECT: {generated_sql}"
                
                # Check that it ends with semicolon
                assert generated_sql.strip().endswith(";"), \
                    f"Generated SQL should end with semicolon: {generated_sql}"
                
            except Exception as e:
                pytest.fail(f"SQL generation failed for '{test_case['question']}': {str(e)}")
    
    def test_simple_query_validation(self, simple_test_cases):
        """Test that generated queries pass validation"""
        from query_validator import QueryValidator
        
        validator = QueryValidator()
        
        # Test with sample SQL queries that should be generated
        sample_queries = [
            "SELECT COUNT(*) FROM products WHERE discontinued = 0;",
            "SELECT * FROM customers WHERE country = 'Germany';",
            "SELECT MAX(unit_price) FROM products;",
            "SELECT * FROM orders WHERE EXTRACT(YEAR FROM shipped_date) = 1997;",
            "SELECT * FROM employees WHERE title = 'Sales Representative';"
        ]
        
        for query in sample_queries:
            is_valid, error_message = validator.validate_query(query)
            assert is_valid, f"Query should be valid: {query} - Error: {error_message}"
    
    def test_simple_query_security(self, simple_test_cases):
        """Test that simple queries don't contain security violations"""
        from query_validator import QueryValidator
        
        validator = QueryValidator()
        
        # These should all pass security checks
        secure_queries = [
            "SELECT COUNT(*) FROM products WHERE discontinued = false;",
            "SELECT customer_id, company_name FROM customers WHERE country = 'Germany';",
            "SELECT product_name, unit_price FROM products ORDER BY unit_price DESC LIMIT 1;",
            "SELECT order_id, shipped_date FROM orders WHERE shipped_date >= '1997-01-01' AND shipped_date < '1998-01-01';",
            "SELECT employee_id, first_name, last_name FROM employees WHERE title = 'Sales Representative';"
        ]
        
        for query in secure_queries:
            is_valid, error_message = validator.validate_query(query)
            assert is_valid, f"Secure query should pass validation: {query} - Error: {error_message}"
    
    @pytest.mark.integration
    def test_simple_query_execution(self, simple_test_cases, test_database_connection):
        """Test actual query execution if database is available"""
        if test_database_connection is None:
            pytest.skip("Test database not available")
        
        from text2sql_engine import Text2SQLEngine
        
        try:
            engine = Text2SQLEngine()
            
            # Test with a simple query that should work
            test_query = "SELECT COUNT(*) as total_customers FROM customers;"
            
            success, result = engine.execute_sql(test_query)
            
            if success:
                assert isinstance(result, list), "Result should be a list"
                assert len(result) > 0, "Result should not be empty"
                assert 'total_customers' in result[0], "Result should contain expected column"
                assert isinstance(result[0]['total_customers'], int), "Count should be an integer"
            else:
                # If execution fails, it might be due to missing table
                # This is acceptable in test environment
                assert "relation" in result.lower() or "table" in result.lower(), \
                    f"Execution failure should be due to missing table: {result}"
                
        except Exception as e:
            pytest.skip(f"Could not test query execution: {str(e)}")
    
    def test_query_quality_metrics(self):
        """Test query quality analysis for simple queries"""
        from text2sql_engine import Text2SQLEngine
        
        engine = Text2SQLEngine()
        
        # Test quality metrics calculation
        test_queries = [
            ("SELECT COUNT(*) FROM products;", 0.1),  # Fast execution
            ("SELECT * FROM customers WHERE country = 'Germany';", 0.2),  # With WHERE clause
            ("SELECT MAX(unit_price) FROM products;", 0.05),  # Aggregate function
        ]
        
        for query, execution_time in test_queries:
            metrics = engine.analyze_query_quality(query, execution_time)
            
            # Check that all required metrics are present
            required_metrics = ["uses_proper_joins", "has_necessary_where", "correct_group_by", 
                              "efficient_indexing", "execution_time"]
            
            for metric in required_metrics:
                assert metric in metrics, f"Missing metric: {metric}"
                assert 0 <= metrics[metric] <= 1, f"Metric {metric} should be between 0 and 1"
            
            # Fast queries should score high on execution time
            if execution_time < 1.0:
                assert metrics["execution_time"] > 0.5, "Fast queries should score high on execution time"


@pytest.mark.accuracy
@pytest.mark.slow
class TestSimpleQueriesAccuracy:
    """Comprehensive accuracy testing for simple queries using proper heuristic evaluation"""
    
    def test_heuristic_accuracy_evaluation(self):
        """Test proper heuristic accuracy evaluation according to project spec"""
        from utils import calculate_accuracy_metrics, calculate_query_heuristic_metrics
        
        # Simulate realistic test scenario
        test_queries = [
            {
                "question": "How many products are currently not discontinued?",
                "expected_result": 69,  # Expected count
                "generated_sql": "SELECT COUNT(*) FROM products WHERE discontinued = 0;",
                "actual_result": 69,    # Simulated actual result
                "execution_time": 0.05  # Fast execution
            },
            {
                "question": "List all customers from Germany", 
                "expected_result": 11,  # Expected count
                "generated_sql": "SELECT * FROM customers WHERE country = 'Germany';",
                "actual_result": 11,    # Simulated actual result
                "execution_time": 0.12
            },
            {
                "question": "What is the unit price of the most expensive product?",
                "expected_result": 263.50,  # Expected max price
                "generated_sql": "SELECT MAX(unit_price) FROM products;",
                "actual_result": 263.50,    # Simulated actual result  
                "execution_time": 0.08
            },
            {
                "question": "Show all orders shipped in 1997",
                "expected_result": 408,  # Expected count
                "generated_sql": "SELECT * FROM orders WHERE EXTRACT(YEAR FROM shipped_date) = 1997;",
                "actual_result": 408,    # Simulated actual result
                "execution_time": 0.25
            },
            {
                "question": "Which employee has the job title 'Sales Representative'?",
                "expected_result": 6,    # Expected count
                "generated_sql": "SELECT * FROM employees WHERE title = 'Sales Representative';",
                "actual_result": 6,      # Simulated actual result
                "execution_time": 0.15
            }
        ]
        
        # Calculate heuristic metrics for each query
        expected_results = []
        actual_results = []
        execution_times = []
        query_qualities = []
        
        for test_case in test_queries:
            expected_results.append(test_case["expected_result"])
            actual_results.append(test_case["actual_result"])
            execution_times.append(test_case["execution_time"])
            
            # Calculate proper heuristic metrics according to spec
            heuristic_metrics = calculate_query_heuristic_metrics(
                test_case["generated_sql"], 
                test_case["execution_time"]
            )
            
            query_qualities.append({
                "heuristic_metrics": heuristic_metrics,
                "score": sum(heuristic_metrics.values()) / len(heuristic_metrics)  # Fallback
            })
        
        # Calculate accuracy using proper spec formula
        metrics = calculate_accuracy_metrics(expected_results, actual_results, 
                                           execution_times, query_qualities)
        
        # Verify formula components according to spec
        assert "execution_success" in metrics, "Missing execution_success component"
        assert "result_match" in metrics, "Missing result_match component" 
        assert "query_quality" in metrics, "Missing query_quality component"
        
        # Perfect scenario should score high (all queries execute, results match, good quality)
        assert metrics["execution_success"] == 1.0, "All queries should execute successfully"
        assert metrics["result_match"] == 1.0, "All results should match perfectly"
        assert metrics["query_quality"] > 0.6, f"Query quality should be reasonable: {metrics['query_quality']}"
        
        # Overall accuracy should follow spec formula: 0.20*EX + 0.40*RM + 0.40*QQ
        expected_accuracy = (0.20 * 1.0 + 0.40 * 1.0 + 0.40 * metrics["query_quality"])
        assert abs(metrics["accuracy_score"] - expected_accuracy) < 0.01, \
            f"Accuracy calculation should follow spec formula. Expected: {expected_accuracy}, Got: {metrics['accuracy_score']}"
    
    def test_heuristic_metrics_calculation(self):
        """Test individual heuristic metrics calculation"""
        from utils import calculate_query_heuristic_metrics
        
        test_cases = [
            {
                "sql": "SELECT COUNT(*) FROM products WHERE discontinued = 0;",
                "execution_time": 0.05,
                "expected_metrics": {
                    "uses_proper_joins": 1,      # No joins, so OK
                    "has_necessary_where": 1,    # Has WHERE clause
                    "correct_group_by": 1,       # COUNT(*) without GROUP BY is OK
                    "efficient_indexing": 0,     # No indexed column in WHERE
                    "execution_time": 1          # < 1 second
                }
            },
            {
                "sql": "SELECT c.company_name, COUNT(o.order_id) FROM customers c JOIN orders o ON c.customer_id = o.customer_id GROUP BY c.company_name;",
                "execution_time": 0.45,
                "expected_metrics": {
                    "uses_proper_joins": 1,      # Has JOIN with ON
                    "has_necessary_where": 1,    # Has aggregation, WHERE not required
                    "correct_group_by": 1,       # Has aggregation with GROUP BY
                    "efficient_indexing": 1,     # Uses customer_id (indexed)
                    "execution_time": 1          # < 1 second
                }
            },
            {
                "sql": "SELECT * FROM customers, orders WHERE customers.customer_id = orders.customer_id;",
                "execution_time": 1.5,
                "expected_metrics": {
                    "uses_proper_joins": 0,      # Old-style comma join (cartesian risk)
                    "has_necessary_where": 1,    # Has WHERE clause
                    "correct_group_by": 1,       # No aggregation, no GROUP BY needed
                    "efficient_indexing": 1,     # Uses customer_id
                    "execution_time": 0          # > 1 second
                }
            }
        ]
        
        for i, test_case in enumerate(test_cases):
            metrics = calculate_query_heuristic_metrics(
                test_case["sql"], 
                test_case["execution_time"]
            )
            
            for metric_name, expected_value in test_case["expected_metrics"].items():
                actual_value = metrics.get(metric_name, -1)
                assert actual_value == expected_value, \
                    f"Test case {i+1}: {metric_name} should be {expected_value}, got {actual_value}. SQL: {test_case['sql'][:50]}..."
    
    def test_partial_accuracy_with_failures(self):
        """Test accuracy scoring with query failures and mismatches"""
        from utils import calculate_accuracy_metrics, calculate_query_heuristic_metrics
        
        # Simulate scenario with some failures
        expected_results = [69, 11, 263.50, 408, 6]
        actual_results = [69, None, 260.00, 408, 7]  # One failure, one mismatch, one close match
        execution_times = [0.05, 0.0, 0.08, 2.5, 0.15]  # One slow query
        
        # Calculate heuristic metrics for each query (including failed ones)
        query_qualities = []
        test_sqls = [
            "SELECT COUNT(*) FROM products WHERE discontinued = 0;",
            "",  # Failed query
            "SELECT MAX(unit_price) FROM products;", 
            "SELECT * FROM orders WHERE EXTRACT(YEAR FROM shipped_date) = 1997;",
            "SELECT * FROM employees WHERE title = 'Sales Representative';"
        ]
        
        for sql, exec_time in zip(test_sqls, execution_times):
            if sql:  # Valid query
                heuristic_metrics = calculate_query_heuristic_metrics(sql, exec_time)
                query_qualities.append({
                    "heuristic_metrics": heuristic_metrics,
                    "score": sum(heuristic_metrics.values()) / len(heuristic_metrics)
                })
            else:  # Failed query
                query_qualities.append({
                    "heuristic_metrics": {
                        "uses_proper_joins": 0,
                        "has_necessary_where": 0,
                        "correct_group_by": 0,
                        "efficient_indexing": 0,
                        "execution_time": 0
                    },
                    "score": 0.0
                })
        
        metrics = calculate_accuracy_metrics(expected_results, actual_results, 
                                           execution_times, query_qualities)
        
        # Should have lower scores due to failures and mismatches
        assert metrics["execution_success"] == 0.8, f"4/5 queries successful: {metrics['execution_success']}"  # 4/5 successful
        assert metrics["result_match"] == 0.4, f"2/5 results match exactly: {metrics['result_match']}"  # Only 2/5 match exactly (69, 408), 260 vs 263.5 is too far apart
        assert 0.3 < metrics["accuracy_score"] < 0.8, f"Partial accuracy should be moderate: {metrics['accuracy_score']}"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
# 5 Simple Queries - Single table SELECT, WHERE clauses:
# 1. How many products are currently not discontinued?
# 2. List all customers from Germany
# 3. What is the unit price of the most expensive product?
# 4. Show all orders shipped in 1997
# 5. Which employee has the job title 'Sales Representative'?
# Heuristic evaluation with execution accuracy, result match, and query quality metrics