"""
Database Setup Script
Initializes PostgreSQL database with Northwind schema
Functions:
- Create database and users (admin and read-only)
- Load and normalize Excel data into PostgreSQL
- Create tables with proper constraints and indexes
- Populate database with Northwind data
- Set up security permissions and access restrictions
- Validate data integrity and foreign key relationships
"""

import os
import sys
import psycopg2
from pathlib import Path
from typing import Optional, Tuple, Dict, Any

# Add src to path for imports
sys.path.append(str(Path(__file__).parent.parent / "src"))

from config import get_database_config
from utils import get_logger, load_file_safely

logger = get_logger(__name__)


class DatabaseSetupError(Exception):
    """Custom exception for database setup errors"""
    pass


class DatabaseSetup:
    """
    Database setup and initialization class
    """
    
    def __init__(self):
        self.config = get_database_config()
        self.schema_file = Path(__file__).parent.parent / "data" / "schema" / "schema.sql"
        
    def _get_admin_connection(self, database: str = "postgres"):
        """Get admin database connection"""
        try:
            return psycopg2.connect(
                host=self.config.host,
                port=self.config.port,
                database=database,
                user=self.config.user,
                password=self.config.password,
                connect_timeout=10
            )
        except psycopg2.Error as e:
            raise DatabaseSetupError(f"Failed to connect as admin: {str(e)}")
    
    def create_database(self) -> bool:
        """
        Create the Northwind database if it doesn't exist
        
        Returns:
            bool: True if database was created or already exists
        """
        try:
            print(f"[SETUP] Connecting to PostgreSQL server at {self.config.host}:{self.config.port}")
            # Connect to default postgres database
            conn = self._get_admin_connection("postgres")
            conn.autocommit = True
            print("[SETUP] Connected to PostgreSQL server successfully")
            
            with conn.cursor() as cur:
                print(f"[SETUP] Checking if database '{self.config.name}' exists")
                # Check if database exists
                cur.execute(
                    "SELECT 1 FROM pg_database WHERE datname = %s;",
                    (self.config.name,)
                )
                
                if cur.fetchone():
                    print(f"[SETUP] Database '{self.config.name}' already exists")
                    logger.info(f"Database '{self.config.name}' already exists")
                else:
                    print(f"[SETUP] Creating database '{self.config.name}'")
                    # Create database
                    cur.execute(f'CREATE DATABASE "{self.config.name}";')
                    print(f"[SETUP] Database '{self.config.name}' created successfully")
                    logger.info(f"Created database '{self.config.name}'")
            
            conn.close()
            print("[SETUP] Disconnected from PostgreSQL server")
            return True
            
        except psycopg2.Error as e:
            print(f"[ERROR] Failed to create database: {str(e)}")
            logger.error(f"Failed to create database: {str(e)}")
            raise DatabaseSetupError(f"Database creation failed: {str(e)}")
    
    def create_readonly_user(self) -> bool:
        """
        Create read-only user for query execution
        
        Returns:
            bool: True if user was created or already exists
        """
        try:
            conn = self._get_admin_connection(self.config.name)
            conn.autocommit = True
            
            with conn.cursor() as cur:
                # Check if user exists
                cur.execute(
                    "SELECT 1 FROM pg_user WHERE usename = %s;",
                    (self.config.readonly_user,)
                )
                
                if cur.fetchone():
                    logger.info(f"User '{self.config.readonly_user}' already exists")
                else:
                    # Create read-only user
                    cur.execute(f"""
                        CREATE USER {self.config.readonly_user} 
                        WITH PASSWORD '{self.config.readonly_password}';
                    """)
                    logger.info(f"✅ Created user '{self.config.readonly_user}'")
                
                # Grant connect permission
                cur.execute(f"""
                    GRANT CONNECT ON DATABASE "{self.config.name}" 
                    TO {self.config.readonly_user};
                """)
                
                # Grant usage on schema
                cur.execute(f"""
                    GRANT USAGE ON SCHEMA public TO {self.config.readonly_user};
                """)
                
                # Grant SELECT on all existing tables
                cur.execute(f"""
                    GRANT SELECT ON ALL TABLES IN SCHEMA public 
                    TO {self.config.readonly_user};
                """)
                
                # Grant SELECT on future tables
                cur.execute(f"""
                    ALTER DEFAULT PRIVILEGES IN SCHEMA public 
                    GRANT SELECT ON TABLES TO {self.config.readonly_user};
                """)
                
                logger.info(f"✅ Configured permissions for '{self.config.readonly_user}'")
            
            conn.close()
            return True
            
        except psycopg2.Error as e:
            logger.error(f"Failed to create readonly user: {str(e)}")
            raise DatabaseSetupError(f"User creation failed: {str(e)}")
    
    def load_schema(self) -> bool:
        """
        Load database schema from schema.sql file
        
        Returns:
            bool: True if schema was loaded successfully
        """
        try:
            # Load schema SQL file
            schema_sql = load_file_safely(self.schema_file)
            if not schema_sql:
                raise DatabaseSetupError(f"Could not load schema file: {self.schema_file}")
            
            # Connect to target database
            conn = self._get_admin_connection(self.config.name)
            
            with conn.cursor() as cur:
                # Execute schema script
                cur.execute(schema_sql)
                conn.commit()
                
                # Get table count to verify
                cur.execute("""
                    SELECT COUNT(*) FROM information_schema.tables 
                    WHERE table_schema = 'public' AND table_type = 'BASE TABLE';
                """)
                table_count = cur.fetchone()[0]
                
                logger.info(f"✅ Schema loaded successfully, created {table_count} tables")
            
            conn.close()
            return True
            
        except psycopg2.Error as e:
            logger.error(f"Failed to load schema: {str(e)}")
            raise DatabaseSetupError(f"Schema loading failed: {str(e)}")
        except Exception as e:
            logger.error(f"Unexpected error loading schema: {str(e)}")
            raise DatabaseSetupError(f"Schema loading failed: {str(e)}")
    
    def validate_setup(self) -> Tuple[bool, Dict[str, Any]]:
        """
        Validate database setup and return statistics
        
        Returns:
            Tuple[bool, Dict[str, Any]]: (success, validation_info)
        """
        try:
            validation_info = {
                "database_exists": False,
                "tables_count": 0,
                "readonly_user_exists": False,
                "readonly_user_permissions": False,
                "data_count": {},
                "foreign_keys_count": 0
            }
            
            # Check database connection
            conn = self._get_admin_connection(self.config.name)
            validation_info["database_exists"] = True
            
            with conn.cursor() as cur:
                # Check tables
                cur.execute("""
                    SELECT table_name FROM information_schema.tables 
                    WHERE table_schema = 'public' AND table_type = 'BASE TABLE'
                    ORDER BY table_name;
                """)
                tables = [row[0] for row in cur.fetchall()]
                validation_info["tables_count"] = len(tables)
                
                # Check data in each table
                for table in tables:
                    cur.execute(f"SELECT COUNT(*) FROM {table};")
                    count = cur.fetchone()[0]
                    validation_info["data_count"][table] = count
                
                # Check foreign keys
                cur.execute("""
                    SELECT COUNT(*) FROM information_schema.table_constraints 
                    WHERE constraint_type = 'FOREIGN KEY' AND table_schema = 'public';
                """)
                validation_info["foreign_keys_count"] = cur.fetchone()[0]
                
                # Check readonly user
                cur.execute(
                    "SELECT 1 FROM pg_user WHERE usename = %s;",
                    (self.config.readonly_user,)
                )
                validation_info["readonly_user_exists"] = bool(cur.fetchone())
            
            conn.close()
            
            # Test readonly user connection
            try:
                readonly_conn = psycopg2.connect(
                    host=self.config.host,
                    port=self.config.port,
                    database=self.config.name,
                    user=self.config.readonly_user,
                    password=self.config.readonly_password,
                    connect_timeout=5
                )
                
                with readonly_conn.cursor() as cur:
                    # Test SELECT permission
                    if tables:
                        cur.execute(f"SELECT COUNT(*) FROM {tables[0]};")
                        cur.fetchone()
                        validation_info["readonly_user_permissions"] = True
                
                readonly_conn.close()
                
            except psycopg2.Error:
                validation_info["readonly_user_permissions"] = False
            
            # Overall success check
            success = (
                validation_info["database_exists"] and
                validation_info["tables_count"] > 0 and
                validation_info["readonly_user_exists"] and
                validation_info["readonly_user_permissions"]
            )
            
            return success, validation_info
            
        except Exception as e:
            logger.error(f"Validation failed: {str(e)}")
            return False, {"error": str(e)}
    
    def setup_complete_database(self, force_recreate: bool = False) -> bool:
        """
        Complete database setup process
        
        Args:
            force_recreate: If True, drop and recreate database
            
        Returns:
            bool: True if setup was successful
        """
        try:
            logger.info("🚀 Starting database setup...")
            
            # Drop database if force recreate
            if force_recreate:
                self._drop_database()
            
            # Step 1: Create database
            logger.info("📁 Creating database...")
            self.create_database()
            
            # Step 2: Load schema
            logger.info("📊 Loading schema...")
            self.load_schema()
            
            # Step 3: Create readonly user
            logger.info("👤 Creating readonly user...")
            self.create_readonly_user()
            
            # Step 4: Validate setup
            logger.info("✅ Validating setup...")
            success, validation_info = self.validate_setup()
            
            if success:
                logger.info("🎉 Database setup completed successfully!")
                logger.info(f"   📊 Tables created: {validation_info['tables_count']}")
                logger.info(f"   🔗 Foreign keys: {validation_info['foreign_keys_count']}")
                logger.info(f"   👤 Readonly user: {validation_info['readonly_user_exists']}")
                
                # Log data counts
                total_records = sum(validation_info["data_count"].values())
                logger.info(f"   📝 Total records: {total_records}")
                
                return True
            else:
                logger.error("❌ Database setup validation failed")
                logger.error(f"Validation info: {validation_info}")
                return False
                
        except Exception as e:
            logger.error(f"❌ Database setup failed: {str(e)}")
            return False
    
    def _drop_database(self):
        """Drop database if it exists (for force recreate)"""
        try:
            conn = self._get_admin_connection("postgres")
            conn.autocommit = True
            
            with conn.cursor() as cur:
                # Terminate existing connections
                cur.execute(f"""
                    SELECT pg_terminate_backend(pg_stat_activity.pid)
                    FROM pg_stat_activity
                    WHERE pg_stat_activity.datname = '{self.config.name}'
                    AND pid <> pg_backend_pid();
                """)
                
                # Drop database
                cur.execute(f'DROP DATABASE IF EXISTS "{self.config.name}";')
                logger.info(f"🗑️ Dropped existing database '{self.config.name}'")
            
            conn.close()
            
        except psycopg2.Error as e:
            logger.warning(f"Could not drop database: {str(e)}")


def main():
    """Main setup function"""
    import argparse
    
    parser = argparse.ArgumentParser(description="Setup Northwind database")
    parser.add_argument(
        "--force-recreate", 
        action="store_true", 
        help="Drop and recreate database"
    )
    parser.add_argument(
        "--validate-only", 
        action="store_true", 
        help="Only validate existing setup"
    )
    
    args = parser.parse_args()
    
    try:
        setup = DatabaseSetup()
        
        if args.validate_only:
            logger.info("🔍 Validating database setup...")
            success, validation_info = setup.validate_setup()
            
            if success:
                print("✅ Database setup is valid")
                print(f"Tables: {validation_info['tables_count']}")
                print(f"Foreign keys: {validation_info['foreign_keys_count']}")
                print(f"Readonly user: {validation_info['readonly_user_exists']}")
            else:
                print("❌ Database setup validation failed")
                print(f"Details: {validation_info}")
                return 1
        else:
            success = setup.setup_complete_database(force_recreate=args.force_recreate)
            
            if not success:
                return 1
        
        return 0
        
    except Exception as e:
        logger.error(f"Setup script failed: {str(e)}")
        return 1


if __name__ == "__main__":
    exit(main())