# Database Migration Guidelines

**Scope**: Alembic schema migrations, database schema changes  
**Applies to**: `alembic/versions/*.py`  
**Framework**: SQLAlchemy 2.0 + Alembic  
**Last Updated**: 2025-12-30

---

## Migration Strategy

### Core Principles

- **One change per migration**: One logical schema modification per file
- **Idempotent**: Safe to run multiple times without error
- **Rollback-safe**: Always include `downgrade()` function
- **Tested**: Test both upgrade and downgrade paths
- **Documented**: Clear docstring explaining purpose and impact

### File Naming

```
alembic/versions/
├── 001_initial_schema.py
├── 002_add_restaurant_hours.py
├── 003_add_payment_idempotency_key.py
└── 004_add_order_delivery_tracking.py
```

Format: `{version}_{description}.py` (e.g., `003_add_payment_idempotency_key.py`)

---

## Migration Structure

### Template

```python
# alembic/versions/003_add_payment_idempotency_key.py

"""Add idempotency key to payments table for retry safety.

This migration adds a UNIQUE constraint on idempotency_key to prevent
duplicate payment charges when orders are retried.

Revision ID: 003
Revises: 002
Create Date: 2025-12-30 10:00:00.000000
"""

from alembic import op
import sqlalchemy as sa

revision = "003"
down_revision = "002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Add idempotency_key column to payments table."""
    # Add column (nullable initially to avoid constraint violation on existing rows)
    op.add_column(
        "payments",
        sa.Column("idempotency_key", sa.String(255), nullable=True)
    )
    
    # Back-fill existing rows with unique values
    op.execute(
        """
        UPDATE payments SET idempotency_key = 'legacy_' || id::text
        WHERE idempotency_key IS NULL
        """
    )
    
    # Add NOT NULL constraint
    op.alter_column("payments", "idempotency_key", nullable=False)
    
    # Add UNIQUE index
    op.create_unique_constraint(
        "idx_payments_idempotency_key",
        "payments",
        ["idempotency_key"]
    )


def downgrade() -> None:
    """Remove idempotency_key column from payments table."""
    # Drop constraint
    op.drop_constraint("idx_payments_idempotency_key", "payments")
    
    # Drop column
    op.drop_column("payments", "idempotency_key")
```

---

## Common Migration Patterns

### Adding a Column

```python
def upgrade() -> None:
    """Add phone column to users table."""
    op.add_column(
        "users",
        sa.Column("phone", sa.String(20), nullable=True)
    )

def downgrade() -> None:
    """Remove phone column from users table."""
    op.drop_column("users", "phone")
```

### Adding an Index

```python
def upgrade() -> None:
    """Add index on orders(customer_id, created_at) for faster lookups."""
    op.create_index(
        "idx_orders_customer_created",
        "orders",
        ["customer_id", sa.desc("created_at")],
        postgresql_concurrently=True  # Non-blocking in PostgreSQL 11+
    )

def downgrade() -> None:
    """Drop index on orders(customer_id, created_at)."""
    op.drop_index("idx_orders_customer_created", postgresql_concurrently=True)
```

### Adding a UNIQUE Constraint

```python
def upgrade() -> None:
    """Add UNIQUE constraint on payments(idempotency_key)."""
    op.create_unique_constraint(
        "idx_payments_unique_idempotency",
        "payments",
        ["idempotency_key"]
    )

def downgrade() -> None:
    """Drop UNIQUE constraint."""
    op.drop_constraint("idx_payments_unique_idempotency", "payments")
```

### Creating a New Table

```python
def upgrade() -> None:
    """Create restaurant_hours table."""
    op.create_table(
        "restaurant_hours",
        sa.Column("id", sa.BigInteger, primary_key=True, autoincrement=True),
        sa.Column("restaurant_id", sa.BigInteger, sa.ForeignKey("restaurants.id"), nullable=False),
        sa.Column("day_of_week", sa.Integer, nullable=False),  # 0=Monday, 6=Sunday
        sa.Column("open_time", sa.Time, nullable=False),
        sa.Column("close_time", sa.Time, nullable=False),
        sa.Column("created_at", sa.DateTime, server_default=sa.func.now()),
        sa.UniqueConstraint("restaurant_id", "day_of_week"),
    )
    
    # Add index
    op.create_index(
        "idx_restaurant_hours_restaurant_day",
        "restaurant_hours",
        ["restaurant_id", "day_of_week"]
    )

def downgrade() -> None:
    """Drop restaurant_hours table."""
    op.drop_table("restaurant_hours")
```

### Data Migration (Backfill)

```python
def upgrade() -> None:
    """Migrate restaurant availability flag to hours table."""
    
    # Create new table
    op.create_table(
        "restaurant_hours",
        ...
    )
    
    # Back-fill data from restaurant.is_open
    # Assume "always open" unless is_open is false
    op.execute(
        """
        INSERT INTO restaurant_hours (restaurant_id, day_of_week, open_time, close_time)
        SELECT id, 0, '00:00'::time, '23:59'::time FROM restaurants WHERE is_open = true
        """
    )
    
    # Deprecate old column (mark for future removal)
    # Note: Keep is_open for now to support gradual migration
    op.execute("COMMENT ON COLUMN restaurants.is_open IS 'DEPRECATED: Use restaurant_hours table'")

def downgrade() -> None:
    """Drop restaurant_hours table and restore is_open usage."""
    op.drop_table("restaurant_hours")
```

---

## Index Strategy

### When to Index

- **Foreign keys**: Always index FK columns for join performance
- **Frequently filtered**: Columns used in `WHERE` clauses
- **Sorting**: Columns used in `ORDER BY`
- **Uniqueness**: Natural primary keys (before adding surrogate ID)

### Index Examples

```python
def upgrade() -> None:
    """Add indices for order queries."""
    
    # Orders lookup by customer (browsing history)
    op.create_index(
        "idx_orders_customer_created",
        "orders",
        ["customer_id", sa.desc("created_at")],
        postgresql_concurrently=True
    )
    
    # Orders lookup by status (dashboards)
    op.create_index(
        "idx_orders_status_created",
        "orders",
        ["status", sa.desc("created_at")],
        postgresql_concurrently=True
    )
    
    # Partial index: only open restaurants (common query)
    op.create_index(
        "idx_restaurants_location_open",
        "restaurants",
        ["location", "is_open"],
        postgresql_where="is_open = true",
        postgresql_concurrently=True
    )
```

---

## Performance Considerations

### Non-Blocking Operations

```python
# Good: Non-blocking in PostgreSQL 11+
op.create_index(
    "idx_orders_customer",
    "orders",
    ["customer_id"],
    postgresql_concurrently=True  # Non-blocking DDL
)

# Avoid: Blocking operations
op.alter_column(
    "orders",
    "status",
    type_=sa.String(30),  # Rebuilds table
    postgresql_using="CAST(status AS VARCHAR(30))"  # Explicit cast
)
```

### Backfill in Batches

```python
def upgrade() -> None:
    """Back-fill order delivery addresses (large table)."""
    
    # For large tables, back-fill in batches to avoid locks
    op.execute(
        """
        UPDATE orders
        SET delivery_address_normalized = LOWER(delivery_address)
        WHERE delivery_address_normalized IS NULL
        AND id >= 0 AND id < 100000
        """
    )
    # Run in multiple migrations if table is very large
```

---

## Testing Migrations

### Unit Test

```python
# tests/test_migrations.py

import pytest
from alembic.script import ScriptDirectory
from alembic.environment import EnvironmentContext
from alembic.config import Config

@pytest.mark.asyncio
async def test_migration_003_upgrade_downgrade():
    """Test: Migration 003 can upgrade and downgrade."""
    
    # Get Alembic config
    config = Config("alembic.ini")
    
    # Upgrade to migration 003
    # ... run upgrade ...
    
    # Verify new column exists
    result = await session.execute("SELECT idempotency_key FROM payments LIMIT 1")
    assert result is not None
    
    # Downgrade from migration 003
    # ... run downgrade ...
    
    # Verify column removed
    with pytest.raises(DatabaseException):
        await session.execute("SELECT idempotency_key FROM payments")
```

### Integration Test

```python
@pytest.mark.integration
async def test_all_migrations_run_cleanly(docker_compose):
    """Test: All migrations in sequence without error."""
    
    # Run all migrations
    subprocess.run(
        ["alembic", "upgrade", "head"],
        cwd="/path/to/project",
        check=True
    )
    
    # Verify schema
    result = await session.execute("SELECT 1 FROM information_schema.tables")
    assert result is not None
```

---

## Migration Checklist

Before committing:

- [ ] **Idempotent**: Migration safe to run multiple times?
- [ ] **Reversible**: `downgrade()` function tested?
- [ ] **Documented**: Docstring explains purpose and impact?
- [ ] **Backwards compatible**: Old code still works after upgrade?
- [ ] **Performance**: Large table changes use `CONCURRENTLY`?
- [ ] **Tested**: Unit or integration test covers upgrade/downgrade?
- [ ] **Naming**: File name clearly describes change?
- [ ] **Dependencies**: `down_revision` field correct?
- [ ] **No breaking changes**: Removing columns? Plan deprecation period?

---

## Common Pitfalls

### Breaking Changes

```python
# WRONG: Removes column without deprecation period
def downgrade() -> None:
    op.add_column("orders", sa.Column("legacy_field", sa.String(255)))

# CORRECT: Deprecate first, remove later
# Migration 1: Add new column, back-fill
# Migration 2: Mark old column as deprecated (comment)
# Migration 3 (v2.0+): Remove old column
```

### Locking Tables

```python
# WRONG: Blocks other transactions
op.alter_column("orders", "status", type_=sa.String(30))

# CORRECT: Non-blocking migration
def upgrade() -> None:
    # 1. Create new column
    op.add_column("orders", sa.Column("status_new", sa.String(30)))
    
    # 2. Back-fill in batches
    op.execute("UPDATE orders SET status_new = status")
    
    # 3. Drop old, rename new (in separate migrations or careful timing)
```

---

## Alembic Commands

```bash
# Generate migration (auto-detect changes)
alembic revision --autogenerate -m "add_phone_to_users"

# Manual migration (empty template)
alembic revision -m "custom_change"

# Upgrade to latest
alembic upgrade head

# Downgrade one version
alembic downgrade -1

# Show current version
alembic current

# Show history
alembic history

# Test specific revision
alembic upgrade 003
alembic downgrade 002
```

---

**Documentation References**:
- [Alembic Documentation](https://alembic.sqlalchemy.org/)
- [SQLAlchemy Types](https://docs.sqlalchemy.org/en/20/core/types.html)
- [PostgreSQL DDL Best Practices](https://wiki.postgresql.org/wiki/Performance_Optimization)

