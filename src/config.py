"""
Configuration Management Module
Handles environment variables, database configuration, API keys
Manages application settings using python-dotenv
Contains configuration validation and default values
"""

import os
from typing import Optional, List
from dotenv import load_dotenv
from pydantic import Field, field_validator
from pydantic_settings import BaseSettings

# Load environment variables first
def load_environment_variables():
    """Load environment variables from .env file"""
    env_paths = ["../.env", ".env", "../.env.local", ".env.local"]
    
    for env_path in env_paths:
        if os.path.exists(env_path):
            print(f"Loading environment from: {env_path}")
            load_dotenv(env_path, override=True)
            return True
    
    print("No .env file found, using system environment variables")
    return False

# Load environment variables at module import
load_environment_variables()


class DatabaseConfig:
    """Database configuration settings"""
    
    def __init__(self):
        self.host = os.getenv("DB_HOST", "localhost")
        self.port = int(os.getenv("DB_PORT", "5432"))
        self.name = os.getenv("DB_NAME", "northwind")
        self.user = os.getenv("DB_USER", "postgres")
        self.password = os.getenv("DB_PASSWORD", "password")
        self.readonly_user = os.getenv("DB_READONLY_USER", self.user)  # Use main user if readonly not specified
        self.readonly_password = os.getenv("DB_READONLY_PASSWORD", self.password)  # Use main password if readonly not specified
    
    @property
    def connection_string(self) -> str:
        """Get full database connection string"""
        return f"postgresql://{self.user}:{self.password}@{self.host}:{self.port}/{self.name}"
    
    @property
    def readonly_connection_string(self) -> str:
        """Get read-only database connection string"""
        return f"postgresql://{self.readonly_user}:{self.readonly_password}@{self.host}:{self.port}/{self.name}"


class GeminiConfig:
    """Google Gemini API configuration"""
    
    def __init__(self):
        self.api_key = os.getenv("GEMINI_API_KEY", "your_api_key_here")
        self.model = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")
        self.max_tokens = int(os.getenv("GEMINI_MAX_TOKENS", "1024"))
        self.temperature = float(os.getenv("GEMINI_TEMPERATURE", "0.1"))
    
    def validate_api_key(self) -> bool:
        """Validate API key configuration"""
        if not self.api_key or self.api_key == "your_api_key_here":
            return False
        return True


class SecurityConfig:
    """Security and query restrictions configuration"""
    
    def __init__(self):
        self.query_timeout = int(os.getenv("QUERY_TIMEOUT", "5"))
        self.max_result_rows = int(os.getenv("MAX_RESULT_ROWS", "1000"))
        
        # Parse allowed operations (comma-separated)
        allowed_ops = os.getenv("ALLOWED_OPERATIONS", "SELECT")
        self.allowed_operations = [op.strip().upper() for op in allowed_ops.split(",")]
        
        # Parse blocked operations (comma-separated)
        blocked_ops = os.getenv("BLOCKED_OPERATIONS", "INSERT,UPDATE,DELETE,DROP,CREATE,ALTER,GRANT,REVOKE")
        self.blocked_operations = [op.strip().upper() for op in blocked_ops.split(",")]


class ApplicationConfig:
    """Main application configuration"""
    
    def __init__(self):
        self.debug = os.getenv("DEBUG", "false").lower() in ("true", "1", "yes", "on")
        self.log_level = os.getenv("LOG_LEVEL", "INFO").upper()
        self.environment = os.getenv("ENVIRONMENT", "development").lower()
        
        # Initialize sub-configurations
        self.database = DatabaseConfig()
        self.gemini = GeminiConfig()
        self.security = SecurityConfig()


def load_config() -> ApplicationConfig:
    """
    Load configuration from environment variables
    
    Returns:
        ApplicationConfig: Loaded configuration object
    """
    return ApplicationConfig()


# Global configuration instance
config = load_config()


def get_database_config() -> DatabaseConfig:
    """Get database configuration"""
    return config.database


def get_gemini_config() -> GeminiConfig:
    """Get Gemini API configuration"""
    return config.gemini


def get_security_config() -> SecurityConfig:
    """Get security configuration"""
    return config.security


def validate_configuration() -> bool:
    """
    Validate all configuration settings
    
    Returns:
        bool: True if all configurations are valid
        
    Raises:
        ValueError: If any configuration is invalid
    """
    try:
        # Test database config
        db_config = get_database_config()
        if not all([db_config.host, db_config.user, db_config.password, db_config.name]):
            raise ValueError("Database configuration is incomplete")
        
        # Test Gemini config
        gemini_config = get_gemini_config()
        if not gemini_config.validate_api_key():
            print("⚠️  Warning: Gemini API key is not properly configured")
        
        return True
        
    except Exception as e:
        raise ValueError(f"Configuration validation failed: {str(e)}")


def print_configuration():
    """Print current configuration (without sensitive data)"""
    print("\n" + "="*60)
    print("CURRENT CONFIGURATION")
    print("="*60)
    
    print(f"Environment: {config.environment}")
    print(f"Debug Mode: {config.debug}")
    print(f"Log Level: {config.log_level}")
    
    print(f"\nDatabase:")
    print(f"  Host: {config.database.host}")
    print(f"  Port: {config.database.port}")
    print(f"  Database: {config.database.name}")
    print(f"  User: {config.database.user}")
    print(f"  Password: {'*' * len(config.database.password) if config.database.password else 'Not set'}")
    print(f"  Readonly User: {config.database.readonly_user}")
    
    print(f"\nGemini API:")
    print(f"  Model: {config.gemini.model}")
    print(f"  Max Tokens: {config.gemini.max_tokens}")
    print(f"  Temperature: {config.gemini.temperature}")
    print(f"  API Key: {'*' * 20 if config.gemini.api_key != 'your_api_key_here' else 'Not configured'}")
    
    print(f"\nSecurity:")
    print(f"  Query Timeout: {config.security.query_timeout}s")
    print(f"  Max Result Rows: {config.security.max_result_rows}")
    print(f"  Allowed Operations: {', '.join(config.security.allowed_operations)}")
    
    print("="*60)


if __name__ == "__main__":
    # Test configuration loading
    try:
        validate_configuration()
        print("✅ Configuration loaded successfully")
        print_configuration()
    except Exception as e:
        print(f"❌ Configuration error: {e}")
        print_configuration()