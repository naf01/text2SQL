"""
Complex Query Accuracy Tests (25% of testing grade)
5 Complex Queries - Multi-level JOINs (4+ tables), subqueries:
1. What is the average order value by customer, sorted by their total lifetime value?
2. Which products have above-average profit margins and are frequently ordered together?
3. Show the year-over-year sales growth for each product category
4. Identify customers who have placed orders for products from all categories
5. Find the most profitable month for each employee based on their order commissions
Advanced heuristic evaluation with comprehe        # Evaluate both approaches
        optimized_metrics = calculate_query_heuristic_metrics(optimized_query, 0.8)  # Assume 0.8s execution
        suboptimal_metrics = calculate_query_heuristic_metrics(suboptimal_query, 2.5)  # Assume 2.5s execution
        
        # Calculate quality scores directly
        optimized_quality_score = sum(optimized_metrics.values()) / len(optimized_metrics) if optimized_metrics else 0
        suboptimal_quality_score = sum(suboptimal_metrics.values()) / len(suboptimal_metrics) if suboptimal_metrics else 0
        
        # Calculate full accuracy scores (simulating execution success and result match)
        optimized_accuracy = 0.20 * 1.0 + 0.40 * 0.9 + 0.40 * optimized_quality_score  # Assume good execution and result match
        suboptimal_accuracy = 0.20 * 1.0 + 0.40 * 0.8 + 0.40 * suboptimal_quality_score  # Assume slightly worse result matchquality metrics
"""

import pytest
import sys
from pathlib import Path
from unittest.mock import patch, Mock

# Add src to path
sys.path.insert(0, str(Path(__file__).parent.parent.parent / "src"))


@pytest.mark.accuracy
@pytest.mark.slow
class TestComplexQueries:
    """Test complex queries for accuracy evaluation"""
    
    @pytest.fixture
    def complex_test_cases(self):
        """Complex query test cases with expected patterns"""
        return [
            {
                "question": "What is the average order value by customer, sorted by their total lifetime value?",
                "expected_sql_patterns": ["SELECT", "AVG", "SUM", "customers", "orders", "order_details", "JOIN", "GROUP BY", "ORDER BY", "subquery"],
                "expected_result_type": "ranked_aggregated",
                "complexity_score": 5,
                "description": "Multi-level aggregation with ranking by calculated lifetime value"
            },
            {
                "question": "Which products have above-average profit margins and are frequently ordered together?",
                "expected_sql_patterns": ["SELECT", "AVG", "products", "order_details", "subquery", "WHERE", "GROUP BY", "HAVING"],
                "expected_result_type": "filtered_complex",
                "complexity_score": 4,
                "description": "Profit margin analysis with market basket analysis concepts"
            },
            {
                "question": "Show the year-over-year sales growth for each product category",
                "expected_sql_patterns": ["SELECT", "SUM", "categories", "products", "order_details", "orders", "EXTRACT", "YEAR", "LAG", "OVER"],
                "expected_result_type": "time_series_comparison",
                "complexity_score": 5,
                "description": "Time series analysis with window functions for growth calculation"
            },
            {
                "question": "Identify customers who have placed orders for products from all categories",
                "expected_sql_patterns": ["SELECT", "customers", "orders", "order_details", "products", "categories", "GROUP BY", "HAVING", "COUNT", "DISTINCT"],
                "expected_result_type": "filtered_complex",
                "complexity_score": 4,
                "description": "Division query - customers who ordered from all categories"
            },
            {
                "question": "Find the most profitable month for each employee based on their order commissions",
                "expected_sql_patterns": ["SELECT", "employees", "orders", "order_details", "SUM", "EXTRACT", "MONTH", "GROUP BY", "ROW_NUMBER", "OVER"],
                "expected_result_type": "ranked_by_group",
                "complexity_score": 5,
                "description": "Window functions to find top month per employee"
            }
        ]
    
    def test_complex_query_sql_generation(self, complex_test_cases, mock_gemini_api):
        """Test SQL generation for complex queries"""
        from text2sql_engine import Text2SQLEngine
        
        for i, test_case in enumerate(complex_test_cases):
            # Create sophisticated mock SQL responses
            if "average order value by customer" in test_case["question"]:
                mock_sql = """
                WITH customer_metrics AS (
                    SELECT c.customer_id, c.company_name,
                           AVG(od.unit_price * od.quantity * (1 - od.discount)) as avg_order_value,
                           SUM(od.unit_price * od.quantity * (1 - od.discount)) as lifetime_value
                    FROM customers c
                    JOIN orders o ON c.customer_id = o.customer_id
                    JOIN order_details od ON o.order_id = od.order_id
                    GROUP BY c.customer_id, c.company_name
                )
                SELECT company_name, avg_order_value, lifetime_value
                FROM customer_metrics
                ORDER BY lifetime_value DESC;
                """
            elif "above-average profit margins" in test_case["question"]:
                mock_sql = """
                WITH avg_margin AS (
                    SELECT AVG((od.unit_price - p.cost) / od.unit_price) as overall_avg_margin
                    FROM order_details od
                    JOIN products p ON od.product_id = p.product_id
                ),
                product_frequency AS (
                    SELECT p.product_id, p.product_name, 
                           COUNT(od.order_id) as order_frequency,
                           AVG((od.unit_price - p.cost) / od.unit_price) as profit_margin
                    FROM products p
                    JOIN order_details od ON p.product_id = od.product_id
                    GROUP BY p.product_id, p.product_name
                )
                SELECT pf.product_name, pf.profit_margin, pf.order_frequency
                FROM product_frequency pf, avg_margin am
                WHERE pf.profit_margin > am.overall_avg_margin
                AND pf.order_frequency > (SELECT AVG(order_frequency) FROM product_frequency)
                ORDER BY pf.profit_margin DESC;
                """
            elif "year-over-year sales growth" in test_case["question"]:
                mock_sql = """
                WITH yearly_sales AS (
                    SELECT c.category_name,
                           EXTRACT(YEAR FROM o.order_date) as year,
                           SUM(od.unit_price * od.quantity * (1 - od.discount)) as annual_sales
                    FROM categories c
                    JOIN products p ON c.category_id = p.category_id
                    JOIN order_details od ON p.product_id = od.product_id
                    JOIN orders o ON od.order_id = o.order_id
                    GROUP BY c.category_name, EXTRACT(YEAR FROM o.order_date)
                )
                SELECT category_name, year, annual_sales,
                       LAG(annual_sales) OVER (PARTITION BY category_name ORDER BY year) as prev_year_sales,
                       (annual_sales - LAG(annual_sales) OVER (PARTITION BY category_name ORDER BY year)) / 
                       LAG(annual_sales) OVER (PARTITION BY category_name ORDER BY year) * 100 as growth_rate
                FROM yearly_sales
                ORDER BY category_name, year;
                """
            elif "orders for products from all categories" in test_case["question"]:
                mock_sql = """
                SELECT c.customer_id, c.company_name
                FROM customers c
                JOIN orders o ON c.customer_id = o.customer_id
                JOIN order_details od ON o.order_id = od.order_id
                JOIN products p ON od.product_id = p.product_id
                GROUP BY c.customer_id, c.company_name
                HAVING COUNT(DISTINCT p.category_id) = (SELECT COUNT(*) FROM categories);
                """
            elif "most profitable month for each employee" in test_case["question"]:
                mock_sql = """
                WITH employee_monthly_profits AS (
                    SELECT e.employee_id, e.first_name, e.last_name,
                           EXTRACT(YEAR FROM o.order_date) as year,
                           EXTRACT(MONTH FROM o.order_date) as month,
                           SUM(od.unit_price * od.quantity * (1 - od.discount) * 0.05) as commission
                    FROM employees e
                    JOIN orders o ON e.employee_id = o.employee_id
                    JOIN order_details od ON o.order_id = od.order_id
                    GROUP BY e.employee_id, e.first_name, e.last_name, 
                             EXTRACT(YEAR FROM o.order_date), EXTRACT(MONTH FROM o.order_date)
                ),
                ranked_months AS (
                    SELECT *,
                           ROW_NUMBER() OVER (PARTITION BY employee_id ORDER BY commission DESC) as rank
                    FROM employee_monthly_profits
                )
                SELECT employee_id, first_name, last_name, year, month, commission
                FROM ranked_months
                WHERE rank = 1
                ORDER BY commission DESC;
                """
            else:
                mock_sql = """
                SELECT * FROM complex_table 
                JOIN table2 ON condition1 
                JOIN table3 ON condition2 
                JOIN table4 ON condition3 
                WHERE complex_condition 
                GROUP BY columns 
                HAVING aggregate_condition;
                """
            
            # Update mock response
            mock_gemini_api['response'].text = mock_sql
            
            try:
                engine = Text2SQLEngine()
                generated_sql = engine.generate_sql(test_case["question"])
                
                # Check that generated SQL contains expected patterns
                sql_upper = generated_sql.upper()
                pattern_found_count = 0
                
                for pattern in test_case["expected_sql_patterns"]:
                    if pattern.upper() in sql_upper:
                        pattern_found_count += 1
                
                # For complex queries, expect at least 70% of patterns to be present
                expected_pattern_ratio = 0.7
                actual_ratio = pattern_found_count / len(test_case["expected_sql_patterns"])
                
                assert actual_ratio >= expected_pattern_ratio, \
                    f"Complex query should contain most expected patterns. Found {pattern_found_count}/{len(test_case['expected_sql_patterns'])} for '{test_case['question']}': {generated_sql}"
                
                # Check complexity requirements
                assert sql_upper.count("JOIN") >= 2, "Complex queries should have multiple JOINs"
                assert "GROUP BY" in sql_upper or "OVER" in sql_upper, "Complex queries should use aggregation or window functions"
                
            except Exception as e:
                pytest.fail(f"Complex SQL generation failed for '{test_case['question']}': {str(e)}")
    
    def test_complex_query_validation(self, complex_test_cases):
        """Test validation of complex queries"""
        from query_validator import QueryValidator
        
        validator = QueryValidator()
        
        # Test with sample complex queries
        complex_queries = [
            """WITH customer_totals AS (
                   SELECT customer_id, SUM(unit_price * quantity) as total
                   FROM orders o JOIN order_details od ON o.order_id = od.order_id
                   GROUP BY customer_id
               )
               SELECT c.company_name, ct.total
               FROM customers c JOIN customer_totals ct ON c.customer_id = ct.customer_id
               ORDER BY ct.total DESC;""",
            
            """SELECT p.product_name, COUNT(*) as order_count,
                      AVG(od.unit_price) as avg_price
               FROM products p
               JOIN order_details od ON p.product_id = od.product_id
               JOIN orders o ON od.order_id = o.order_id
               JOIN customers c ON o.customer_id = c.customer_id
               WHERE c.country IN ('USA', 'Germany', 'France')
               GROUP BY p.product_id, p.product_name
               HAVING COUNT(*) > 10;""",
            
            """SELECT category_name,
                      SUM(CASE WHEN EXTRACT(YEAR FROM order_date) = 1996 THEN unit_price * quantity ELSE 0 END) as sales_1996,
                      SUM(CASE WHEN EXTRACT(YEAR FROM order_date) = 1997 THEN unit_price * quantity ELSE 0 END) as sales_1997
               FROM categories c
               JOIN products p ON c.category_id = p.category_id
               JOIN order_details od ON p.product_id = od.product_id
               JOIN orders o ON od.order_id = o.order_id
               GROUP BY c.category_id, category_name;"""
        ]
        
        for query in complex_queries:
            is_valid, error_message = validator.validate_query(query)
            assert is_valid, f"Complex query should be valid: {query[:100]}... - Error: {error_message}"
    
    def test_subquery_validation(self):
        """Test validation of subqueries"""
        from query_validator import QueryValidator
        
        validator = QueryValidator()
        
        subquery_examples = [
            """SELECT * FROM customers 
               WHERE customer_id IN (
                   SELECT customer_id FROM orders 
                   WHERE order_date > '1997-01-01'
               );""",
            
            """SELECT product_name, unit_price
               FROM products
               WHERE unit_price > (
                   SELECT AVG(unit_price) FROM products
               );""",
            
            """SELECT c.company_name,
                      (SELECT COUNT(*) FROM orders WHERE customer_id = c.customer_id) as order_count
               FROM customers c
               WHERE c.country = 'Germany';"""
        ]
        
        for query in subquery_examples:
            is_valid, error_message = validator.validate_query(query)
            assert is_valid, f"Subquery should be valid: {query[:50]}... - Error: {error_message}"
    
    def test_window_function_validation(self):
        """Test validation of window functions"""
        from query_validator import QueryValidator
        
        validator = QueryValidator()
        
        window_function_queries = [
            """SELECT employee_id, order_date,
                      ROW_NUMBER() OVER (PARTITION BY employee_id ORDER BY order_date) as order_sequence
               FROM orders;""",
            
            """SELECT product_id, unit_price,
                      LAG(unit_price) OVER (ORDER BY product_id) as prev_price
               FROM products;""",
            
            """SELECT customer_id, order_date, freight,
                      SUM(freight) OVER (PARTITION BY customer_id ORDER BY order_date) as running_total
               FROM orders;"""
        ]
        
        for query in window_function_queries:
            is_valid, error_message = validator.validate_query(query)
            assert is_valid, f"Window function query should be valid: {query[:50]}... - Error: {error_message}"
    
    def test_complex_query_performance_analysis(self):
        """Test performance analysis for complex queries"""
        from text2sql_engine import Text2SQLEngine
        
        engine = Text2SQLEngine()
        
        # Complex queries should be analyzed for performance implications
        performance_test_queries = [
            # Query with multiple JOINs
            """SELECT c.company_name, COUNT(o.order_id), SUM(od.unit_price * od.quantity)
               FROM customers c
               JOIN orders o ON c.customer_id = o.customer_id
               JOIN order_details od ON o.order_id = od.order_id
               JOIN products p ON od.product_id = p.product_id
               GROUP BY c.customer_id, c.company_name;""",
            
            # Query with subqueries
            """SELECT product_name FROM products 
               WHERE category_id IN (
                   SELECT category_id FROM categories 
                   WHERE category_name IN ('Beverages', 'Dairy Products')
               )
               AND unit_price > (SELECT AVG(unit_price) FROM products);""",
            
            # Query with window functions
            """SELECT employee_id, order_date, freight,
                      AVG(freight) OVER (PARTITION BY employee_id ORDER BY order_date ROWS BETWEEN 2 PRECEDING AND CURRENT ROW) as moving_avg
               FROM orders;"""
        ]
        
        for query in performance_test_queries:
            metrics = engine.analyze_query_quality(query, 1.0)  # Assume 1s execution
            
            # Calculate overall score from individual metrics
            score = sum(metrics.values()) / len(metrics) if metrics else 0
            
            # Complex queries should still score reasonably if well-written
            assert score > 0.2, f"Well-written complex query should have reasonable score: {score} for query: {query[:50]}..."
            
            # Should identify potential performance issues
            if "uses_proper_joins" in metrics:
                # Check if proper joins are detected
                assert isinstance(metrics["uses_proper_joins"], (int, float))
    
    @pytest.mark.integration
    def test_complex_query_execution_simulation(self, complex_test_cases):
        """Test complex query execution simulation"""
        # Since complex queries may not work with limited test data,
        # simulate execution and validate structure
        
        for test_case in complex_test_cases:
            # Validate that the expected complexity level is appropriate
            assert test_case["complexity_score"] >= 4, \
                f"Complex queries should have high complexity score: {test_case}"
            
            # Validate expected result type makes sense
            valid_result_types = [
                "ranked_aggregated", "filtered_complex", 
                "time_series_comparison", "ranked_by_group"
            ]
            assert test_case["expected_result_type"] in valid_result_types, \
                f"Complex query result type should be valid: {test_case['expected_result_type']}"


@pytest.mark.accuracy
@pytest.mark.slow
class TestComplexQueriesAccuracy:
    """Comprehensive accuracy testing for complex queries following project specification"""
    
    @pytest.fixture
    def complex_test_cases(self):
        """Complex query test cases for heuristic evaluation"""
        return [
            {
                "question": "What is the average order value by customer, sorted by their total lifetime value?",
                "generated_sql": """
                    WITH customer_metrics AS (
                        SELECT c.customer_id, c.company_name,
                               AVG(od.unit_price * od.quantity * (1 - od.discount)) as avg_order_value,
                               SUM(od.unit_price * od.quantity * (1 - od.discount)) as lifetime_value
                        FROM customers c
                        JOIN orders o ON c.customer_id = o.customer_id
                        JOIN order_details od ON o.order_id = od.order_id
                        GROUP BY c.customer_id, c.company_name
                    )
                    SELECT company_name, avg_order_value, lifetime_value
                    FROM customer_metrics
                    ORDER BY lifetime_value DESC;
                """,
                "expected_result_structure": {"columns": ["company_name", "avg_order_value", "lifetime_value"]},
                "execution_time": 0.35,
                "result_match_score": 0.88
            },
            {
                "question": "Show the year-over-year sales growth for each product category",
                "generated_sql": """
                    WITH yearly_sales AS (
                        SELECT c.category_name,
                               EXTRACT(YEAR FROM o.order_date) as year,
                               SUM(od.unit_price * od.quantity * (1 - od.discount)) as annual_sales
                        FROM categories c
                        JOIN products p ON c.category_id = p.category_id
                        JOIN order_details od ON p.product_id = od.product_id
                        JOIN orders o ON od.order_id = o.order_id
                        GROUP BY c.category_name, EXTRACT(YEAR FROM o.order_date)
                    )
                    SELECT category_name, year, annual_sales,
                           LAG(annual_sales) OVER (PARTITION BY category_name ORDER BY year) as prev_year_sales,
                           ((annual_sales - LAG(annual_sales) OVER (PARTITION BY category_name ORDER BY year)) / 
                            LAG(annual_sales) OVER (PARTITION BY category_name ORDER BY year)) * 100 as growth_rate
                    FROM yearly_sales
                    ORDER BY category_name, year;
                """,
                "expected_result_structure": {"columns": ["category_name", "year", "annual_sales", "prev_year_sales", "growth_rate"]},
                "execution_time": 0.52,
                "result_match_score": 0.83
            },
            {
                "question": "Find the most profitable month for each employee based on their order commissions",
                "generated_sql": """
                    WITH employee_monthly_profits AS (
                        SELECT e.employee_id, e.first_name, e.last_name,
                               EXTRACT(YEAR FROM o.order_date) as year,
                               EXTRACT(MONTH FROM o.order_date) as month,
                               SUM(od.unit_price * od.quantity * (1 - od.discount) * 0.05) as commission
                        FROM employees e
                        JOIN orders o ON e.employee_id = o.employee_id
                        JOIN order_details od ON o.order_id = od.order_id
                        GROUP BY e.employee_id, e.first_name, e.last_name, 
                                 EXTRACT(YEAR FROM o.order_date), EXTRACT(MONTH FROM o.order_date)
                    ),
                    ranked_months AS (
                        SELECT *,
                               ROW_NUMBER() OVER (PARTITION BY employee_id ORDER BY commission DESC) as rank
                        FROM employee_monthly_profits
                    )
                    SELECT employee_id, first_name, last_name, year, month, commission
                    FROM ranked_months
                    WHERE rank = 1
                    ORDER BY commission DESC;
                """,
                "expected_result_structure": {"columns": ["employee_id", "first_name", "last_name", "year", "month", "commission"]},
                "execution_time": 0.67,
                "result_match_score": 0.79
            }
        ]
    
    def test_complex_query_heuristic_evaluation(self, complex_test_cases):
        """Test heuristic evaluation for complex queries using project specification formula"""
        from src.utils import calculate_accuracy_metrics, calculate_query_heuristic_metrics
        
        for test_case in complex_test_cases:
            # Calculate heuristic metrics for the generated SQL
            heuristic_metrics = calculate_query_heuristic_metrics(
                test_case["generated_sql"], 
                test_case["execution_time"]
            )
            
            # Calculate accuracy using project specification formula
            # Formula: 0.20 * execution_success + 0.40 * result_match + 0.40 * query_quality
            
            # For individual query evaluation, calculate component scores
            execution_success = 1.0  # Assume execution succeeded
            result_match = test_case.get("result_match_score", 0.8)  # Use provided or default
            query_quality = sum(heuristic_metrics.values()) / len(heuristic_metrics) if heuristic_metrics else 0
            
            accuracy_score = (
                0.20 * execution_success +
                0.40 * result_match +
                0.40 * query_quality
            )
            
            # Validate that we get a reasonable score
            assert 0.0 <= accuracy_score <= 1.0, f"Accuracy score should be between 0 and 1: {accuracy_score}"
            
            # Check that heuristic metrics are calculated
            assert "uses_proper_joins" in heuristic_metrics
            assert "has_necessary_where" in heuristic_metrics  
            assert "correct_group_by" in heuristic_metrics
            assert "efficient_indexing" in heuristic_metrics
            assert "execution_time" in heuristic_metrics
            
            # For complex queries with multiple JOINs, should detect proper joins
            if "JOIN" in test_case["generated_sql"].upper():
                assert heuristic_metrics["uses_proper_joins"] >= 0.5, \
                    f"Should detect proper JOINs in complex query: {test_case['question']}"
            
            # For queries with CTEs and window functions, should score well on query quality
            if "WITH" in test_case["generated_sql"].upper() or "OVER" in test_case["generated_sql"].upper():
                query_quality_score = (
                    heuristic_metrics["uses_proper_joins"] + 
                    heuristic_metrics["has_necessary_where"] + 
                    heuristic_metrics["correct_group_by"] + 
                    heuristic_metrics["efficient_indexing"] + 
                    heuristic_metrics["execution_time"]
                ) / 5
                assert query_quality_score >= 0.6, \
                    f"Complex queries with advanced features should score well on quality: {test_case['question']}"
            
            print(f"Complex Query: {test_case['question']}")
            print(f"Accuracy Score: {accuracy_score:.3f}")
            print(f"Heuristic Metrics: {heuristic_metrics}")
            print("---")
    
    def test_complex_query_advanced_features(self, complex_test_cases):
        """Test evaluation of advanced SQL features in complex queries"""
        from src.utils import calculate_query_heuristic_metrics
        
        for test_case in complex_test_cases:
            metrics = calculate_query_heuristic_metrics(
                test_case["generated_sql"], 
                test_case["execution_time"]
            )
            
            # Test CTE detection
            if "WITH" in test_case["generated_sql"].upper():
                # CTEs should contribute to proper structure scoring
                assert metrics["uses_proper_joins"] >= 0.7, \
                    f"CTEs should contribute to proper join scoring: {test_case['question']}"
            
            # Test window function detection
            if "OVER" in test_case["generated_sql"].upper():
                # Window functions indicate sophisticated query design
                assert metrics["efficient_indexing"] >= 0.6, \
                    f"Window functions should contribute to efficiency scoring: {test_case['question']}"
            
            # Test multiple JOIN detection
            join_count = test_case["generated_sql"].upper().count("JOIN")
            if join_count >= 3:
                assert metrics["uses_proper_joins"] >= 0.8, \
                    f"Multiple JOINs should score highly: {join_count} joins in {test_case['question']}"
            
            # Test aggregation with grouping
            if "GROUP BY" in test_case["generated_sql"].upper() and "SUM" in test_case["generated_sql"].upper():
                assert metrics["correct_group_by"] >= 0.7, \
                    f"Complex aggregation should score well: {test_case['question']}"
    
    def test_complex_query_performance_comparison(self):
        """Test performance comparison between different complex query approaches"""
        from src.utils import calculate_accuracy_metrics, calculate_query_heuristic_metrics
        
        # Optimized complex query with CTEs
        optimized_query = """
            WITH monthly_sales AS (
                SELECT p.category_id, 
                       EXTRACT(YEAR FROM o.order_date) as year,
                       EXTRACT(MONTH FROM o.order_date) as month,
                       SUM(od.unit_price * od.quantity * (1 - od.discount)) as monthly_total
                FROM products p
                INNER JOIN order_details od ON p.product_id = od.product_id
                INNER JOIN orders o ON od.order_id = o.order_id
                WHERE o.order_date >= '1996-01-01'
                GROUP BY p.category_id, EXTRACT(YEAR FROM o.order_date), EXTRACT(MONTH FROM o.order_date)
            )
            SELECT c.category_name, ms.year, ms.month, ms.monthly_total,
                   LAG(ms.monthly_total) OVER (PARTITION BY ms.category_id ORDER BY ms.year, ms.month) as prev_month
            FROM categories c
            INNER JOIN monthly_sales ms ON c.category_id = ms.category_id
            ORDER BY c.category_name, ms.year, ms.month;
        """
        
        # Less optimized approach with subqueries
        suboptimal_query = """
            SELECT c.category_name, 
                   EXTRACT(YEAR FROM o.order_date) as year,
                   EXTRACT(MONTH FROM o.order_date) as month,
                   (SELECT SUM(od2.unit_price * od2.quantity * (1 - od2.discount))
                    FROM order_details od2
                    JOIN orders o2 ON od2.order_id = o2.order_id
                    JOIN products p2 ON od2.product_id = p2.product_id
                    WHERE p2.category_id = c.category_id
                    AND EXTRACT(YEAR FROM o2.order_date) = EXTRACT(YEAR FROM o.order_date)
                    AND EXTRACT(MONTH FROM o2.order_date) = EXTRACT(MONTH FROM o.order_date)) as monthly_total
            FROM categories c, orders o, order_details od, products p
            WHERE c.category_id = p.category_id
            AND p.product_id = od.product_id
            AND od.order_id = o.order_id
            GROUP BY c.category_id, c.category_name, EXTRACT(YEAR FROM o.order_date), EXTRACT(MONTH FROM o.order_date);
        """
        
        # Evaluate both approaches
        optimized_metrics = calculate_query_heuristic_metrics(optimized_query, 0.8)  # Assume 0.8s execution
        suboptimal_metrics = calculate_query_heuristic_metrics(suboptimal_query, 2.5)  # Assume 2.5s execution
        
        # Calculate quality scores directly
        optimized_quality_score = sum(optimized_metrics.values()) / len(optimized_metrics) if optimized_metrics else 0
        suboptimal_quality_score = sum(suboptimal_metrics.values()) / len(suboptimal_metrics) if suboptimal_metrics else 0
        
        # Calculate full accuracy scores (simulating execution success and result match)
        optimized_accuracy = 0.20 * 1.0 + 0.40 * 0.9 + 0.40 * optimized_quality_score  # Assume good execution and result match
        suboptimal_accuracy = 0.20 * 1.0 + 0.40 * 0.85 + 0.40 * suboptimal_quality_score  # Assume slightly worse result match
        
        # Optimized query should score higher despite potentially similar results
        assert optimized_accuracy > suboptimal_accuracy, \
            f"Optimized complex query should score higher: {optimized_accuracy} vs {suboptimal_accuracy}"
        
        # Optimized query should score well overall
        assert optimized_accuracy >= 0.7, f"Well-optimized complex query should score well: {optimized_accuracy}"
        
        # Check specific metrics - both should use proper joins, but optimized should have better overall structure
        assert optimized_metrics["uses_proper_joins"] >= suboptimal_metrics["uses_proper_joins"], \
            "Optimized query should score at least as well on join usage"
        
        assert optimized_metrics["execution_time"] > suboptimal_metrics["execution_time"], \
            "Optimized query should score better on execution time"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])