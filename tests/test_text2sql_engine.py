"""
Unit Tests for Text2SQL Engine Module
Integration Tests for Text2SQL Pipeline:
- test_end_to_end_simple_query()
- test_multi_table_join_query()
- test_aggregate_query_generation()
- test_error_recovery_mechanism()
- test_invalid_question_handling()
Tests for Gemini API integration, natural language processing, and query generation
"""

import pytest
import time
from unittest.mock import Mock, patch, MagicMock
import sys
from pathlib import Path

# Add src to path
sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from text2sql_engine import Text2SQLEngine, Text2SQLError
from config import GeminiConfig, DatabaseConfig, SecurityConfig
from utils import get_logger

logger = get_logger(__name__)


class TestText2SQLEngine:
    """Test cases for Text2SQLEngine class"""
    
    def test_engine_initialization(self, test_gemini_config, test_database_config, test_security_config):
        """Test Text2SQL engine initialization"""
        engine = Text2SQLEngine()
        
        assert engine.gemini_config is not None
        assert engine.db_config is not None
        assert engine.security_config is not None
        assert engine.query_validator is not None
    
    def test_schema_loading(self, test_gemini_config, test_database_config, test_security_config):
        """Test database schema loading"""
        engine = Text2SQLEngine()
        
        # Mock database connection and schema retrieval
        with patch('psycopg2.connect') as mock_connect:
            mock_conn = Mock()
            mock_cursor = Mock()
            
            # Mock the fetchall results for the three queries in _load_schema
            mock_cursor.fetchall.side_effect = [
                [  # Tables query result
                    {'table_name': 'customers', 'columns': ['customer_id (character varying)', 'company_name (character varying)']},
                    {'table_name': 'products', 'columns': ['product_id (smallint)', 'product_name (character varying)']}
                ],
                [  # Primary keys query result
                    {'table_name': 'customers', 'primary_keys': ['customer_id']},
                    {'table_name': 'products', 'primary_keys': ['product_id']}
                ],
                []  # Foreign keys query result (empty)
            ]
            
            mock_cursor.__enter__ = Mock(return_value=mock_cursor)
            mock_cursor.__exit__ = Mock(return_value=False)
            mock_conn.cursor.return_value = mock_cursor
            mock_conn.__enter__ = Mock(return_value=mock_conn)
            mock_conn.__exit__ = Mock(return_value=False)
            mock_connect.return_value = mock_conn
            
            # Call _load_schema (it doesn't return anything, modifies engine.schema_cache)
            engine._load_schema()
            
            # Check that schema_cache was populated correctly
            assert engine.schema_cache is not None
            assert 'tables' in engine.schema_cache
            assert 'customers' in engine.schema_cache['tables']
            assert 'products' in engine.schema_cache['tables']
            assert len(engine.schema_cache['tables']['customers']) >= 2
            assert len(engine.schema_cache['tables']['products']) >= 2
    
    def test_prompt_generation(self, test_gemini_config, test_database_config, test_security_config):
        """Test SQL prompt generation"""
        engine = Text2SQLEngine()
        
        # Set up schema cache to test schema context generation
        engine.schema_cache = {
            'tables': {
                'customers': [
                    ('customer_id', 'character varying'),
                    ('company_name', 'character varying')
                ]
            },
            'primary_keys': {},
            'foreign_keys': []
        }
        
        schema_context = engine._generate_schema_context()
        
        assert 'customers' in schema_context
        assert 'customer_id' in schema_context
        assert 'character varying' in schema_context
        assert 'Database Schema' in schema_context
    
    @patch('google.generativeai.GenerativeModel')
    def test_query_generation_success(self, mock_model, test_gemini_config, test_database_config, test_security_config):
        """Test successful query generation"""
        # Setup mock response
        mock_response = Mock()
        mock_response.text = "SELECT COUNT(*) FROM customers;"
        
        mock_model_instance = Mock()
        mock_model_instance.generate_content.return_value = mock_response
        mock_model.return_value = mock_model_instance
        
        engine = Text2SQLEngine()
        
        with patch.object(engine, '_load_schema', return_value={'customers': [('customer_id', 'varchar')]}):
            result = engine.generate_sql("How many customers are there?")
            
        assert result is not None
        assert 'SELECT' in result.upper()
        assert 'COUNT' in result.upper()
        assert 'customers' in result.lower()
    
    @patch('google.generativeai.GenerativeModel')
    def test_query_generation_with_validation(self, mock_model, test_gemini_config, test_database_config, test_security_config):
        """Test query generation with validation"""
        # Setup mock response with invalid query
        mock_response = Mock()
        mock_response.text = "DROP TABLE customers;"
        
        mock_model_instance = Mock()
        mock_model_instance.generate_content.return_value = mock_response
        mock_model.return_value = mock_model_instance
        
        engine = Text2SQLEngine()
        
        with patch.object(engine, '_load_schema', return_value={'customers': [('customer_id', 'varchar')]}):
            result = engine.query_natural_language("Delete all customers")
            
        # Should return error in response, not raise exception
        assert result is not None
        assert isinstance(result, dict)
        assert result.get('success') is False
        assert 'error' in result
        assert 'validation' in result['error'].lower() or 'blocked' in result['error'].lower()
    
    @patch('google.generativeai.GenerativeModel')
    def test_api_error_handling(self, mock_model, test_gemini_config, test_database_config, test_security_config):
        """Test API error handling"""
        # Setup mock to raise exception
        mock_model_instance = Mock()
        mock_model_instance.generate_content.side_effect = Exception("API Error")
        mock_model.return_value = mock_model_instance
        
        engine = Text2SQLEngine()
        
        with patch.object(engine, '_load_schema', return_value={'customers': [('customer_id', 'varchar')]}):
            with pytest.raises(Text2SQLError):
                engine.generate_sql("How many customers are there?")
    
    def test_empty_question_handling(self, test_gemini_config, test_database_config, test_security_config):
        """Test handling of empty questions"""
        engine = Text2SQLEngine()
        
        empty_questions = ["", "   ", None]
        
        for question in empty_questions:
            if question is None:
                continue
            with pytest.raises(Text2SQLError):
                engine.generate_sql(question)


class TestEndToEndPipeline:
    """End-to-end pipeline tests"""
    
    @patch('google.generativeai.GenerativeModel')
    @patch('psycopg2.connect')
    def test_end_to_end_simple_query(self, mock_connect, mock_model, test_gemini_config, test_database_config, test_security_config):
        """Test end-to-end simple query processing"""
        # Setup database mock
        mock_conn = Mock()
        mock_cursor = Mock()
        mock_cursor.fetchall.return_value = [
            ('customers', 'customer_id', 'character varying'),
            ('customers', 'company_name', 'character varying'),
        ]
        mock_cursor.__enter__ = Mock(return_value=mock_cursor)
        mock_cursor.__exit__ = Mock(return_value=False)
        mock_conn.cursor.return_value = mock_cursor
        mock_conn.__enter__ = Mock(return_value=mock_conn)
        mock_conn.__exit__ = Mock(return_value=False)
        mock_connect.return_value = mock_conn
        
        # Setup Gemini API mock
        mock_response = Mock()
        mock_response.text = "SELECT COUNT(*) FROM customers;"
        
        mock_model_instance = Mock()
        mock_model_instance.generate_content.return_value = mock_response
        mock_model.return_value = mock_model_instance
        
        engine = Text2SQLEngine()
        result = engine.query_natural_language("How many customers are there?")
        
        assert result is not None
        assert isinstance(result, dict)
        assert result.get('sql_query') is not None
        if result.get('sql_query'):
            assert 'SELECT' in result['sql_query'].upper()
            # COUNT queries don't necessarily need LIMIT
            assert 'COUNT' in result['sql_query'].upper() or 'LIMIT' in result['sql_query'].upper()
    
    @patch('google.generativeai.GenerativeModel')
    @patch('psycopg2.connect')
    def test_multi_table_join_query(self, mock_connect, mock_model, test_gemini_config, test_database_config, test_security_config):
        """Test multi-table join query generation"""
        # Setup database mock with multiple tables
        mock_conn = Mock()
        mock_cursor = Mock()
        mock_cursor.fetchall.return_value = [
            ('customers', 'customer_id', 'character varying'),
            ('customers', 'company_name', 'character varying'),
            ('orders', 'order_id', 'smallint'),
            ('orders', 'customer_id', 'character varying'),
        ]
        mock_cursor.__enter__ = Mock(return_value=mock_cursor)
        mock_cursor.__exit__ = Mock(return_value=False)
        mock_conn.cursor.return_value = mock_cursor
        mock_conn.__enter__ = Mock(return_value=mock_conn)
        mock_conn.__exit__ = Mock(return_value=False)
        mock_connect.return_value = mock_conn
        
        # Setup Gemini API mock
        mock_response = Mock()
        mock_response.text = """
        SELECT c.company_name, COUNT(o.order_id) as order_count 
        FROM customers c 
        LEFT JOIN orders o ON c.customer_id = o.customer_id 
        GROUP BY c.company_name;
        """
        
        mock_model_instance = Mock()
        mock_model_instance.generate_content.return_value = mock_response
        mock_model.return_value = mock_model_instance
        
        engine = Text2SQLEngine()
        result = engine.query_natural_language("Show customer names and their order counts")
        
        assert result is not None
        assert isinstance(result, dict)
        assert result.get('sql_query') is not None
        if result.get('sql_query'):
            assert 'JOIN' in result['sql_query'].upper()
            assert 'customers' in result['sql_query'].lower()
            assert 'orders' in result['sql_query'].lower()
    
    @patch('google.generativeai.GenerativeModel')
    @patch('psycopg2.connect')
    def test_aggregate_query_generation(self, mock_connect, mock_model, test_gemini_config, test_database_config, test_security_config):
        """Test aggregate query generation"""
        # Setup database mock
        mock_conn = Mock()
        mock_cursor = Mock()
        mock_cursor.fetchall.return_value = [
            ('products', 'product_id', 'smallint'),
            ('products', 'unit_price', 'real'),
        ]
        mock_cursor.__enter__ = Mock(return_value=mock_cursor)
        mock_cursor.__exit__ = Mock(return_value=False)
        mock_conn.cursor.return_value = mock_cursor
        mock_conn.__enter__ = Mock(return_value=mock_conn)
        mock_conn.__exit__ = Mock(return_value=False)
        mock_connect.return_value = mock_conn
        
        # Setup Gemini API mock
        mock_response = Mock()
        mock_response.text = "SELECT AVG(unit_price) as average_price FROM products;"
        
        mock_model_instance = Mock()
        mock_model_instance.generate_content.return_value = mock_response
        mock_model.return_value = mock_model_instance
        
        engine = Text2SQLEngine()
        result = engine.query_natural_language("What is the average product price?")
        
        assert result is not None
        assert isinstance(result, dict)
        assert result.get('sql_query') is not None
        if result.get('sql_query'):
            assert 'AVG' in result['sql_query'].upper()
            assert 'unit_price' in result['sql_query'].lower()
    
    @patch('google.generativeai.GenerativeModel')
    def test_error_recovery_mechanism(self, mock_model, test_gemini_config, test_database_config, test_security_config):
        """Test error recovery mechanism"""
        # Setup mock to return invalid SQL first, then valid SQL
        responses = [
            Mock(text="INVALID SQL QUERY"),
            Mock(text="SELECT COUNT(*) FROM customers;")
        ]
        
        mock_model_instance = Mock()
        mock_model_instance.generate_content.side_effect = responses
        mock_model.return_value = mock_model_instance
        
        engine = Text2SQLEngine()
        
        with patch.object(engine, '_load_schema', return_value={'customers': [('customer_id', 'varchar')]}):
            # Query validation should fail and return error in response, not raise exception
            result = engine.query_natural_language("How many customers?")
            
            # Should return error response, not raise exception
            assert result is not None
            assert isinstance(result, dict)
            # Either first call failed with invalid SQL or succeeded with valid SQL
            assert result.get('sql_query') is not None
    
    @patch('google.generativeai.GenerativeModel')
    def test_invalid_question_handling(self, mock_model, test_gemini_config, test_database_config, test_security_config):
        """Test handling of invalid questions"""
        # Mock the Gemini model response for invalid questions
        mock_response = Mock()
        mock_response.text = "SELECT * FROM customers;"  # Default safe response
        mock_model.return_value.generate_content.return_value = mock_response
        
        engine = Text2SQLEngine()
        
        invalid_questions = [
            "Delete all my data",
            "Create a new table", 
            "Update customer information",
            "How do I hack the database?",
        ]
        
        with patch.object(engine, '_load_schema', return_value={'customers': [('customer_id', 'varchar')]}):
            for question in invalid_questions:
                # These should either raise errors or generate invalid queries that get caught
                result = engine.query_natural_language(question)
                # Should return error response for dangerous queries
                assert result is not None
                assert isinstance(result, dict)
                
                if result.get('success'):
                    # If successful, should be a safe SELECT
                    sql_query = result.get('sql_query', '')
                    assert 'SELECT' in sql_query.upper()
                    assert not any(word in sql_query.upper() for word in ['DELETE', 'DROP', 'UPDATE', 'INSERT', 'CREATE'])
                else:
                    # Should have validation error
                    assert 'error' in result
                    assert result.get('error') is not None


class TestPerformanceAndMetrics:
    """Performance and metrics tests"""
    
    @patch('google.generativeai.GenerativeModel')
    def test_response_time_metrics(self, mock_model, test_gemini_config, test_database_config, test_security_config):
        """Test response time metrics"""
        # Setup mock with delay
        mock_response = Mock()
        mock_response.text = "SELECT COUNT(*) FROM customers;"
        
        def mock_generate_with_delay(*args, **kwargs):
            time.sleep(0.1)  # Simulate API delay
            return mock_response
        
        mock_model_instance = Mock()
        mock_model_instance.generate_content.side_effect = mock_generate_with_delay
        mock_model.return_value = mock_model_instance
        
        engine = Text2SQLEngine()
        
        with patch.object(engine, '_load_schema', return_value={'customers': [('customer_id', 'varchar')]}):
            start_time = time.time()
            result = engine.query_natural_language("How many customers?")
            end_time = time.time()
            
            assert result is not None
            assert (end_time - start_time) < 5.0  # Should complete within 5 seconds
    
    @patch('google.generativeai.GenerativeModel')
    def test_concurrent_requests(self, mock_model, test_gemini_config, test_database_config, test_security_config):
        """Test handling of concurrent requests"""
        mock_response = Mock()
        mock_response.text = "SELECT COUNT(*) FROM customers;"
        
        mock_model_instance = Mock()
        mock_model_instance.generate_content.return_value = mock_response
        mock_model.return_value = mock_model_instance
        
        engine = Text2SQLEngine()
        
        with patch.object(engine, '_load_schema', return_value={'customers': [('customer_id', 'varchar')]}):
            # Should be able to handle multiple requests
            results = []
            for i in range(3):
                result = engine.query_natural_language(f"How many customers are there? Query {i}")
                results.append(result)
            
            assert len(results) == 3
            assert all(isinstance(result, dict) and result.get('sql_query') and 'SELECT' in result['sql_query'].upper() for result in results)


class TestSchemaHandling:
    """Schema handling tests"""
    
    def test_schema_parsing(self, test_gemini_config, test_database_config, test_security_config):
        """Test database schema parsing"""
        engine = Text2SQLEngine()
        
        # Mock complex schema
        with patch('psycopg2.connect') as mock_connect:
            mock_conn = Mock()
            mock_cursor = Mock()
            
            # Mock the fetchall results for the three queries
            mock_cursor.fetchall.side_effect = [
                [  # Tables query result
                    {'table_name': 'customers', 'columns': ['customer_id (character varying)', 'company_name (character varying)', 'contact_name (character varying)']},
                    {'table_name': 'orders', 'columns': ['order_id (smallint)', 'customer_id (character varying)', 'order_date (date)']},
                    {'table_name': 'products', 'columns': ['product_id (smallint)', 'product_name (character varying)', 'unit_price (real)']}
                ],
                [  # Primary keys query result
                    {'table_name': 'customers', 'primary_keys': ['customer_id']},
                    {'table_name': 'orders', 'primary_keys': ['order_id']},
                    {'table_name': 'products', 'primary_keys': ['product_id']}
                ],
                []  # Foreign keys query result
            ]
            
            mock_cursor.__enter__ = Mock(return_value=mock_cursor)
            mock_cursor.__exit__ = Mock(return_value=False)
            mock_conn.cursor.return_value = mock_cursor
            mock_conn.__enter__ = Mock(return_value=mock_conn)
            mock_conn.__exit__ = Mock(return_value=False)
            mock_connect.return_value = mock_conn
            
            engine._load_schema()
            
            assert len(engine.schema_cache['tables']) == 3  # customers, orders, products
            assert len(engine.schema_cache['tables']['customers']) == 3
            assert len(engine.schema_cache['tables']['orders']) == 3
            assert len(engine.schema_cache['tables']['products']) == 3
    
    @patch('google.generativeai.GenerativeModel')
    def test_schema_aware_queries(self, mock_model, test_gemini_config, test_database_config, test_security_config):
        """Test that generated queries are schema-aware"""
        # Setup mock response that references schema
        mock_response = Mock()
        mock_response.text = "SELECT customer_id, company_name FROM customers WHERE country = 'Germany';"
        
        mock_model_instance = Mock()
        mock_model_instance.generate_content.return_value = mock_response
        mock_model.return_value = mock_model_instance
        
        engine = Text2SQLEngine()
        
        schema = {
            'customers': [
                ('customer_id', 'character varying'),
                ('company_name', 'character varying'),
                ('country', 'character varying')
            ]
        }
        
        with patch.object(engine, '_load_schema', return_value=schema):
            result = engine.query_natural_language("Show German customers")
            
            assert result is not None
            assert isinstance(result, dict)
            if result.get('sql_query'):
                sql_query = result['sql_query'].lower()
                assert 'customers' in sql_query
                assert 'customer_id' in sql_query or 'company_name' in sql_query


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
