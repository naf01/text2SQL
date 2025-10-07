"""
Text2SQL Engine Module
Core features:
- Natural language to SQL conversion using Gemini API
- SQL sanitization and validation before execution
- Restricted query execution (SELECT only)
- Query result formatting (JSON, pandas DataFrame)
- Comprehensive error handling and logging
- Query timeout enforcement (5 seconds maximum)
- Integration with Google Gemini API for natural language processing
"""

import asyncio
import json
import time
from typing import Dict, List, Optional, Tuple, Any, Union
import pandas as pd
import psycopg2
from psycopg2.extras import RealDictCursor
import google.generativeai as genai
from google.generativeai.types import HarmCategory, HarmBlockThreshold

from config import get_database_config, get_gemini_config, get_security_config
from query_validator import QueryValidator, validate_sql_query, sanitize_sql_query
from utils import get_logger, measure_execution_time, format_query_result, retry_with_backoff

logger = get_logger(__name__)


class Text2SQLError(Exception):
    """Custom exception for Text2SQL operations"""
    pass


class DatabaseConnectionError(Exception):
    """Custom exception for database connection issues"""
    pass


class Text2SQLEngine:
    """
    Main Text2SQL engine that converts natural language to SQL queries
    and executes them safely against PostgreSQL database
    """
    
    def __init__(self):
        self.db_config = get_database_config()
        self.gemini_config = get_gemini_config()
        self.security_config = get_security_config()
        self.query_validator = QueryValidator()
        
        # Initialize Gemini API
        self._initialize_gemini()
        
        # Database schema cache
        self.schema_cache = None
        self._load_schema()
    
    def _initialize_gemini(self):
        """Initialize Google Gemini API"""
        try:
            genai.configure(api_key=self.gemini_config.api_key)
            
            # Configure safety settings
            safety_settings = {
                HarmCategory.HARM_CATEGORY_HATE_SPEECH: HarmBlockThreshold.BLOCK_MEDIUM_AND_ABOVE,
                HarmCategory.HARM_CATEGORY_DANGEROUS_CONTENT: HarmBlockThreshold.BLOCK_MEDIUM_AND_ABOVE,
                HarmCategory.HARM_CATEGORY_SEXUALLY_EXPLICIT: HarmBlockThreshold.BLOCK_MEDIUM_AND_ABOVE,
                HarmCategory.HARM_CATEGORY_HARASSMENT: HarmBlockThreshold.BLOCK_MEDIUM_AND_ABOVE,
            }
            
            # Initialize model
            self.model = genai.GenerativeModel(
                model_name=self.gemini_config.model,
                safety_settings=safety_settings
            )
            
            logger.info("Gemini API initialized successfully")
            
        except Exception as e:
            logger.error(f"Failed to initialize Gemini API: {str(e)}")
            raise Text2SQLError(f"Gemini API initialization failed: {str(e)}")
    
    def _load_schema(self):
        """Load database schema information for context"""
        try:
            with self._get_database_connection() as conn:
                with conn.cursor(cursor_factory=RealDictCursor) as cur:
                    # Get table information
                    cur.execute("""
                        SELECT 
                            t.table_name,
                            array_agg(
                                c.column_name || ' (' || c.data_type || 
                                CASE WHEN c.is_nullable = 'NO' THEN ' NOT NULL' ELSE '' END || ')'
                                ORDER BY c.ordinal_position
                            ) as columns
                        FROM information_schema.tables t
                        JOIN information_schema.columns c ON t.table_name = c.table_name
                        WHERE t.table_schema = 'public' AND t.table_type = 'BASE TABLE'
                        GROUP BY t.table_name
                        ORDER BY t.table_name;
                    """)
                    
                    tables = cur.fetchall()
                    
                    # Get primary key information
                    cur.execute("""
                        SELECT
                            kcu.table_name,
                            array_agg(kcu.column_name ORDER BY kcu.ordinal_position) as primary_keys
                        FROM information_schema.table_constraints tc
                        JOIN information_schema.key_column_usage kcu
                            ON tc.constraint_name = kcu.constraint_name
                        WHERE tc.constraint_type = 'PRIMARY KEY'
                        GROUP BY kcu.table_name;
                    """)
                    
                    primary_keys = cur.fetchall()
                    
                    # Get foreign key relationships
                    cur.execute("""
                        SELECT
                            kcu.table_name,
                            kcu.column_name,
                            ccu.table_name AS foreign_table,
                            ccu.column_name AS foreign_column
                        FROM information_schema.table_constraints AS tc
                        JOIN information_schema.key_column_usage AS kcu
                            ON tc.constraint_name = kcu.constraint_name
                        JOIN information_schema.constraint_column_usage AS ccu
                            ON ccu.constraint_name = tc.constraint_name
                        WHERE tc.constraint_type = 'FOREIGN KEY'
                        ORDER BY kcu.table_name, kcu.column_name;
                    """)
                    
                    foreign_keys = cur.fetchall()
                    
                    self.schema_cache = {
                        'tables': {row['table_name']: row['columns'] for row in tables},
                        'primary_keys': {row['table_name']: row['primary_keys'] for row in primary_keys},
                        'foreign_keys': [dict(row) for row in foreign_keys]
                    }
                    
                    logger.info(f"Loaded schema for {len(tables)} tables")
                    
        except Exception as e:
            logger.error(f"Failed to load database schema: {str(e)}")
            self.schema_cache = {'tables': {}, 'primary_keys': {}, 'foreign_keys': []}
    
    def _get_database_connection(self):
        """Get database connection with error handling"""
        try:
            return psycopg2.connect(
                host=self.db_config.host,
                port=self.db_config.port,
                database=self.db_config.name,
                user=self.db_config.readonly_user,
                password=self.db_config.readonly_password,
                connect_timeout=5
            )
        except psycopg2.Error as e:
            logger.error(f"Database connection failed: {str(e)}")
            raise DatabaseConnectionError(f"Failed to connect to database: {str(e)}")
    
    def _generate_schema_context(self) -> str:
        """Generate schema context for Gemini API"""
        if not self.schema_cache:
            return "No schema information available."
        
        context = "Database Schema:\n\n"
        
        # Add table information with primary keys and foreign keys for each table
        for table_name, columns in self.schema_cache['tables'].items():
            context += f"Table: {table_name}\n"
            context += "  Columns:\n"
            for column in columns:
                context += f"    - {column}\n"
            
            # Add primary keys for this table
            if table_name in self.schema_cache.get('primary_keys', {}):
                primary_keys = self.schema_cache['primary_keys'][table_name]
                # Handle PostgreSQL array format - convert to list if it's a string
                if isinstance(primary_keys, str):
                    # Remove curly braces and split by comma
                    primary_keys = primary_keys.strip('{}').split(',')
                    primary_keys = [pk.strip() for pk in primary_keys if pk.strip()]
                context += f"  Primary key(s): {', '.join(primary_keys)}\n"
            
            # Add foreign keys for this table
            table_foreign_keys = [
                fk for fk in self.schema_cache.get('foreign_keys', [])
                if fk['table_name'] == table_name
            ]
            
            if table_foreign_keys:
                context += "  Foreign keys:\n"
                for fk in table_foreign_keys:
                    context += f"    - {fk['column_name']} → {fk['foreign_table']}({fk['foreign_column']})\n"
            
            context += "\n"
        
        return context
    
    @measure_execution_time
    @retry_with_backoff(max_retries=2)
    def generate_sql(self, natural_language_query: str) -> str:
        """
        Generate SQL query from natural language using Gemini API
        
        Args:
            natural_language_query: Natural language question
            
        Returns:
            str: Generated SQL query
            
        Raises:
            Text2SQLError: If query generation fails
        """
        try:
            # Validate input
            if not natural_language_query or not natural_language_query.strip():
                raise Text2SQLError("Natural language query cannot be empty")
            
            # Create prompt with schema context
            schema_context = self._generate_schema_context()
            
            prompt = f"""
You are a SQL expert. Your task is to convert the following text-based question into a PostgreSQL SQL query.

{schema_context}

Important Rules:
1. Only generate SELECT statements
2. Use proper table and column names from the schema above
3. Include appropriate JOINs when needed
4. Use proper WHERE clauses for filtering
5. Return only the SQL query without explanations
6. Ensure the query is syntactically correct
7. Use aggregate functions when appropriate (COUNT, SUM, AVG, etc.)
8. Include ORDER BY when it makes sense
9. Use LIMIT clause when the question asks for a specific number of results (e.g., "top 5", "first 10")
10. Provide optimized queries

Natural Language Question: {natural_language_query}

SQL Query:

Expected Output Format:
```sql
<your SQL query here>;
```
"""
            
            # Generate response using Gemini
            response = self.model.generate_content(
                prompt,
                generation_config=genai.types.GenerationConfig(
                    max_output_tokens=self.gemini_config.max_tokens,
                    temperature=self.gemini_config.temperature,
                )
            )
            
            if not response.text:
                raise Text2SQLError("No SQL query generated by Gemini API")
            
            # Extract SQL query from response
            sql_query = self._extract_sql_from_response(response.text)
            
            logger.info(f"Generated SQL query: {sql_query}")
            return sql_query
            
        except Exception as e:
            logger.error(f"Failed to generate SQL query: {str(e)}")
            raise Text2SQLError(f"SQL generation failed: {str(e)}")
    
    def _extract_sql_from_response(self, response_text: str) -> str:
        """Extract SQL query from Gemini response"""
        # Remove code block markers if present
        response_text = response_text.strip()
        
        # Remove ```sql and ``` markers
        if response_text.startswith('```sql'):
            response_text = response_text[6:]
        elif response_text.startswith('```'):
            response_text = response_text[3:]
        
        if response_text.endswith('```'):
            response_text = response_text[:-3]
        
        # Clean up the query
        sql_query = response_text.strip()
        
        # Ensure it ends with semicolon
        if not sql_query.endswith(';'):
            sql_query += ';'
        
        return sql_query
    
    @measure_execution_time
    def execute_sql(self, sql_query: str) -> Tuple[bool, Union[List[Dict], str]]:
        """
        Execute SQL query with safety validation
        
        Args:
            sql_query: SQL query to execute
            
        Returns:
            Tuple[bool, Union[List[Dict], str]]: (success, result_or_error)
        """
        try:
            # Validate query
            is_valid, error_message = self.query_validator.validate_query(sql_query)
            if not is_valid:
                logger.warning(f"Query validation failed: {error_message}")
                return False, f"Query validation failed: {error_message}"
            
            # Sanitize and add limits
            sanitized_query = sanitize_sql_query(sql_query)
            
            # Execute query with timeout
            with self._get_database_connection() as conn:
                with conn.cursor(cursor_factory=RealDictCursor) as cur:
                    # Set query timeout
                    cur.execute(f"SET statement_timeout = {self.security_config.query_timeout * 1000};")
                    
                    # Execute the query
                    start_time = time.time()
                    cur.execute(sanitized_query)
                    execution_time = time.time() - start_time
                    
                    # Fetch results
                    results = cur.fetchall()
                    
                    # Convert to list of dictionaries
                    result_list = [dict(row) for row in results]
                    
                    logger.info(
                        f"Query executed successfully",
                        query=sanitized_query[:100],
                        execution_time=round(execution_time, 4),
                        result_count=len(result_list)
                    )
                    
                    return True, result_list
                    
        except psycopg2.Error as e:
            logger.error(f"Database error: {str(e)}")
            return False, f"Database error: {str(e)}"
        except Exception as e:
            logger.error(f"Query execution error: {str(e)}")
            return False, f"Execution error: {str(e)}"
    
    def query_natural_language(
        self, 
        natural_language_query: str, 
        format_type: str = "json"
    ) -> Dict[str, Any]:
        """
        Complete Text2SQL pipeline: natural language → SQL → results
        
        Args:
            natural_language_query: Natural language question
            format_type: Output format ('json', 'dict', 'dataframe')
            
        Returns:
            Dict[str, Any]: Complete response with query, results, and metadata
        """
        start_time = time.time()
        
        response = {
            "question": natural_language_query,
            "sql_query": None,
            "success": False,
            "results": None,
            "error": None,
            "execution_time": 0,
            "result_count": 0,
            "metadata": {}
        }
        
        try:
            # Step 1: Generate SQL query
            sql_query = self.generate_sql(natural_language_query)
            response["sql_query"] = sql_query
            
            # Step 2: Execute query
            success, results = self.execute_sql(sql_query)
            
            if success:
                response["success"] = True
                response["result_count"] = len(results) if isinstance(results, list) else 0
                
                # Format results
                if format_type == "dataframe" and isinstance(results, list):
                    response["results"] = pd.DataFrame(results)
                else:
                    response["results"] = format_query_result(results, format_type)
                
            else:
                response["error"] = results  # results contains error message when success=False
            
        except Exception as e:
            logger.error(f"Text2SQL pipeline error: {str(e)}")
            response["error"] = str(e)
        
        finally:
            response["execution_time"] = round(time.time() - start_time, 4)
            response["metadata"] = {
                "model": self.gemini_config.model,
                "timestamp": time.time(),
                "schema_tables": list(self.schema_cache["tables"].keys()) if self.schema_cache else []
            }
        
        return response
    
    def analyze_query_quality(self, sql_query: str, execution_time: float) -> Dict[str, float]:
        """
        Analyze SQL query quality based on heuristic metrics
        
        Args:
            sql_query: SQL query to analyze
            execution_time: Query execution time in seconds
            
        Returns:
            Dict[str, float]: Quality metrics (0-1 scale)
        """
        metrics = {
            "uses_proper_joins": 0,
            "has_necessary_where": 0,
            "correct_group_by": 0,
            "efficient_indexing": 0,
            "execution_time": 0
        }
        
        query_upper = sql_query.upper()
        
        # Check for proper JOINs (no Cartesian products)
        if "JOIN" in query_upper and "ON" in query_upper:
            metrics["uses_proper_joins"] = 1
        elif "," in query_upper and "FROM" in query_upper:
            # Multiple tables without explicit JOIN - potential Cartesian product
            metrics["uses_proper_joins"] = 0
        else:
            metrics["uses_proper_joins"] = 1  # Single table query
        
        # Check for WHERE clause when appropriate
        if "WHERE" in query_upper or "HAVING" in query_upper:
            metrics["has_necessary_where"] = 1
        
        # Check for proper GROUP BY usage
        if "GROUP BY" in query_upper:
            # Should have aggregate functions
            has_aggregate = any(func in query_upper for func in ["COUNT", "SUM", "AVG", "MAX", "MIN"])
            metrics["correct_group_by"] = 1 if has_aggregate else 0.5
        else:
            metrics["correct_group_by"] = 1  # No GROUP BY needed
        
        # Execution time metric (< 1 second is good)
        metrics["execution_time"] = 1 if execution_time < 1.0 else max(0, 1 - (execution_time - 1) / 4)
        
        # Simple heuristic for indexing efficiency
        # This would need actual query plan analysis for accuracy
        metrics["efficient_indexing"] = 0.8  # Default assumption
        
        return metrics
    
    def get_schema_info(self) -> Dict[str, Any]:
        """Get cached schema information"""
        return self.schema_cache if self.schema_cache else {}


# Convenience functions
def text_to_sql(question: str, format_type: str = "json") -> Dict[str, Any]:
    """
    Convenience function for Text2SQL conversion
    
    Args:
        question: Natural language question
        format_type: Output format
        
    Returns:
        Dict[str, Any]: Query response
    """
    engine = Text2SQLEngine()
    return engine.query_natural_language(question, format_type)


if __name__ == "__main__":
    # Test the Text2SQL engine
    try:
        engine = Text2SQLEngine()
        
        # Test questions
        test_questions = [
            "How many customers are there?",
            "List all products with their categories",
            "Show the top 5 customers by total order value"
        ]
        
        for question in test_questions:
            print(f"\n🤔 Question: {question}")
            response = engine.query_natural_language(question)
            
            if response["success"]:
                print(f"✅ SQL: {response['sql_query']}")
                print(f"📊 Results: {response['result_count']} rows")
            else:
                print(f"❌ Error: {response['error']}")
                
    except Exception as e:
        print(f"❌ Test failed: {str(e)}")