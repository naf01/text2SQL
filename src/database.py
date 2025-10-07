# Database Layer Module
# PostgreSQL database operations and connection management
# Requirements:
# - Primary keys on all tables
# - Foreign key constraints with proper cascade rules
# - Appropriate indexes (B-tree, GIN, etc.) with performance justification
# - Data validation constraints (CHECK, NOT NULL, UNIQUE)
# - Audit timestamps (created_at, updated_at)
# - Read-only database user for query execution
# - Connection pooling and transaction management