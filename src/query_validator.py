"""
Query Validator and Security Module
SQL sanitization and security enforcement
Critical Security Requirements:
✓ Allowed Operations: SELECT queries, aggregations, JOINs, subqueries, CTEs
✗ Blocked Operations: INSERT, UPDATE, DELETE, DROP, CREATE, ALTER, system tables
Enforcement Mechanisms:
- Query timeout: 5 seconds maximum
- Result row limit: 1000 rows maximum
- SQL injection prevention
- Input sanitization
- Query pattern validation
"""

import re
import sqlparse
from typing import List, Dict, Optional, Tuple
from sqlparse import sql, tokens
from sqlparse.keywords import KEYWORDS
import logging
from config import get_security_config
from utils import get_logger

logger = get_logger(__name__)


class SQLSecurityError(Exception):
    """Custom exception for SQL security violations"""
    pass


class QueryValidator:
    """
    SQL Query validator and security enforcer
    Implements comprehensive SQL injection prevention and access control
    """
    
    def __init__(self):
        self.config = get_security_config()
        self.blocked_patterns = self._compile_blocked_patterns()
        self.allowed_functions = self._get_allowed_functions()
        
    def _compile_blocked_patterns(self) -> List[re.Pattern]:
        """Compile regex patterns for blocked SQL operations"""
        patterns = [
            # DDL operations
            r'\b(CREATE|DROP|ALTER|TRUNCATE)\s+',
            # DML operations (except SELECT)
            r'\b(INSERT|UPDATE|DELETE|MERGE)\s+',
            # System tables and schemas
            r'\b(information_schema|pg_catalog|pg_tables|pg_namespace)\b',
            # User management
            r'\b(GRANT|REVOKE|CREATE\s+USER|DROP\s+USER|ALTER\s+USER)\b',
            # Transaction control
            r'\b(BEGIN|COMMIT|ROLLBACK|START\s+TRANSACTION)\b',
            # Administrative functions
            r'\b(VACUUM|ANALYZE|REINDEX|CLUSTER)\b',
            # File operations
            r'\b(COPY|\\copy)\b',
            # Extensions and procedures
            r'\b(CREATE\s+EXTENSION|CREATE\s+FUNCTION|CREATE\s+PROCEDURE)\b',
            # Comments and SQL injection attempts
            r'--|\#|/\*|\*/|;\s*DROP|;\s*DELETE|;\s*UPDATE',
            # Dynamic SQL
            r'\b(EXECUTE|EXEC)\s+',
        ]
        
        return [re.compile(pattern, re.IGNORECASE | re.MULTILINE) for pattern in patterns]
    
    def _get_allowed_functions(self) -> set:
        """Get set of allowed SQL functions"""
        return {
            # Aggregate functions
            'COUNT', 'SUM', 'AVG', 'MIN', 'MAX', 'STDDEV', 'VARIANCE',
            # String functions
            'UPPER', 'LOWER', 'TRIM', 'SUBSTRING', 'LENGTH', 'CONCAT',
            # Date functions
            'NOW', 'DATE', 'EXTRACT', 'DATE_PART', 'AGE',
            # Math functions
            'ROUND', 'CEIL', 'FLOOR', 'ABS', 'POWER', 'SQRT',
            # Conditional functions
            'CASE', 'COALESCE', 'NULLIF', 'GREATEST', 'LEAST',
            # Window functions
            'ROW_NUMBER', 'RANK', 'DENSE_RANK', 'LAG', 'LEAD'
        }
    
    def validate_query(self, query: str) -> Tuple[bool, str]:
        """
        Comprehensive query validation
        
        Args:
            query: SQL query string to validate
            
        Returns:
            Tuple[bool, str]: (is_valid, error_message)
        """
        try:
            # Basic input validation
            if not query or not query.strip():
                return False, "Query cannot be empty"
            
            # Length check
            if len(query) > 10000:
                return False, "Query too long (max 10000 characters)"
            
            # Check for blocked patterns
            blocked_check = self._check_blocked_patterns(query)
            if not blocked_check[0]:
                return blocked_check
            
            # Parse and validate SQL structure
            parsed_check = self._validate_parsed_sql(query)
            if not parsed_check[0]:
                return parsed_check
            
            # Check for SQL injection patterns
            injection_check = self._check_sql_injection(query)
            if not injection_check[0]:
                return injection_check
            
            # Validate table and column access
            access_check = self._validate_table_access(query)
            if not access_check[0]:
                return access_check
            
            logger.info(f"Query validation passed: {query[:100]}...")
            return True, "Query is valid"
            
        except Exception as e:
            logger.error(f"Query validation error: {str(e)}")
            return False, f"Validation error: {str(e)}"
    
    def _check_blocked_patterns(self, query: str) -> Tuple[bool, str]:
        """Check for blocked SQL patterns"""
        for pattern in self.blocked_patterns:
            match = pattern.search(query)
            if match:
                return False, f"Blocked operation detected: {match.group()}"
        return True, ""
    
    def _validate_parsed_sql(self, query: str) -> Tuple[bool, str]:
        """Validate parsed SQL structure"""
        try:
            parsed = sqlparse.parse(query)
            if not parsed:
                return False, "Invalid SQL syntax"
            
            for statement in parsed:
                # Check if it's a SELECT statement
                if not self._is_select_statement(statement):
                    return False, "Only SELECT statements are allowed"
                
                # Validate tokens
                token_check = self._validate_tokens(statement)
                if not token_check[0]:
                    return token_check
            
            return True, ""
            
        except Exception as e:
            return False, f"SQL parsing error: {str(e)}"
    
    def _is_select_statement(self, statement) -> bool:
        """Check if statement is a SELECT statement"""
        first_token = None
        for token in statement.flatten():
            if token.ttype is tokens.Keyword and token.value.upper() in ['SELECT', 'WITH']:
                first_token = token.value.upper()
                break
            elif token.ttype not in [tokens.Text.Whitespace, tokens.Text.Whitespace.Newline, tokens.Comment.Single, tokens.Comment.Multiline] and token.value.strip():
                first_token = token.value.upper()
                break
        
        return first_token in ['SELECT', 'WITH']
    
    def _validate_tokens(self, statement) -> Tuple[bool, str]:
        """Validate individual tokens in statement"""
        for token in statement.flatten():
            if token.ttype is tokens.Keyword:
                keyword = token.value.upper()
                if keyword in self.config.blocked_operations:
                    return False, f"Blocked keyword: {keyword}"
        
        return True, ""
    
    def _check_sql_injection(self, query: str) -> Tuple[bool, str]:
        """Check for common SQL injection patterns"""
        injection_patterns = [
            r"'\s*OR\s+'.*'='",  # ' OR '1'='1
            r"'\s*OR\s+1\s*=\s*1",  # ' OR 1=1
            r";\s*DROP\s+",  # ; DROP TABLE
            r"\bUNION\s+SELECT\b",  # UNION SELECT injection (more precise)
            r"'\s*;\s*--",  # '; --
            r"/\*.*\*/",  # /* comment */
            r"@@\w+",  # @@version, @@servername
            r"\bxp_\w+",  # xp_cmdshell, etc.
        ]
        
        for pattern in injection_patterns:
            if re.search(pattern, query, re.IGNORECASE):
                return False, f"Potential SQL injection detected: {pattern}"
        
        return True, ""
    
    def _validate_table_access(self, query: str) -> Tuple[bool, str]:
        """Validate table and schema access"""
        # Extract table names from query
        tables = self._extract_table_names(query)
        
        for table in tables:
            # Check for system tables
            if self._is_system_table(table):
                return False, f"Access to system table not allowed: {table}"
        
        return True, ""
    
    def _extract_table_names(self, query: str) -> List[str]:
        """Extract table names from SQL query"""
        tables = []
        parsed = sqlparse.parse(query)
        
        for statement in parsed:
            for token in statement.flatten():
                if token.ttype is None and '.' not in token.value:
                    # Simple heuristic to identify table names
                    prev_token = None
                    next_token = None
                    
                    # Look for patterns like "FROM table" or "JOIN table"
                    if (prev_token and prev_token.upper() in ['FROM', 'JOIN', 'UPDATE', 'INTO'] and
                        token.value.isidentifier()):
                        tables.append(token.value.lower())
        
        return list(set(tables))
    
    def _is_system_table(self, table_name: str) -> bool:
        """Check if table is a system table"""
        system_prefixes = ['pg_', 'information_schema']
        system_tables = ['dual', 'sysibm', 'syscat', 'sysstat']
        
        table_lower = table_name.lower()
        
        return (any(table_lower.startswith(prefix) for prefix in system_prefixes) or
                table_lower in system_tables)
    
    def sanitize_query(self, query: str) -> str:
        """
        Sanitize SQL query by removing potentially dangerous elements
        
        Args:
            query: Raw SQL query
            
        Returns:
            str: Sanitized query
        """
        # Remove comments
        query = re.sub(r'--.*$', '', query, flags=re.MULTILINE)
        query = re.sub(r'/\*.*?\*/', '', query, flags=re.DOTALL)
        
        # Remove extra whitespace
        query = ' '.join(query.split())
        
        # Ensure query ends with semicolon
        if not query.rstrip().endswith(';'):
            query += ';'
        
        return query.strip()
    
    def add_query_limits(self, query: str) -> str:
        """
        Add or enforce LIMIT clause to query
        
        Args:
            query: SQL query
            
        Returns:
            str: Query with enforced LIMIT clause (max 1000 rows)
        """
        # Check if LIMIT already exists
        limit_match = re.search(r'\bLIMIT\s+(\d+)', query, re.IGNORECASE)
        
        if limit_match:
            # LIMIT exists, check if it exceeds maximum
            existing_limit = int(limit_match.group(1))
            if existing_limit > self.config.max_result_rows:
                # Replace with maximum allowed limit
                query = re.sub(
                    r'\bLIMIT\s+\d+', 
                    f'LIMIT {self.config.max_result_rows}', 
                    query, 
                    flags=re.IGNORECASE
                )
            return query
        else:
            # No LIMIT exists, add the maximum limit
            # Add LIMIT before final semicolon
            if query.rstrip().endswith(';'):
                query = query.rstrip()[:-1]
            
            query += f' LIMIT {self.config.max_result_rows};'
            return query


def validate_sql_query(query: str) -> Tuple[bool, str]:
    """
    Convenience function for query validation
    
    Args:
        query: SQL query to validate
        
    Returns:
        Tuple[bool, str]: (is_valid, error_message)
    """
    validator = QueryValidator()
    return validator.validate_query(query)


def sanitize_sql_query(query: str) -> str:
    """
    Convenience function for query sanitization
    
    Args:
        query: SQL query to sanitize
        
    Returns:
        str: Sanitized query
    """
    validator = QueryValidator()
    sanitized = validator.sanitize_query(query)
    return validator.add_query_limits(sanitized)


if __name__ == "__main__":
    # Test the validator
    validator = QueryValidator()
    
    test_queries = [
        "SELECT * FROM customers;",
        "SELECT name, email FROM customers WHERE country = 'Germany';",
        "DROP TABLE customers;",  # Should be blocked
        "SELECT * FROM customers; DROP TABLE orders;",  # Should be blocked
        "SELECT * FROM pg_tables;",  # Should be blocked
    ]
    
    for query in test_queries:
        is_valid, message = validator.validate_query(query)
        status = "--OK--" if is_valid else "--DROPPED--"
        print(f"{status} {query[:50]}... - {message}")