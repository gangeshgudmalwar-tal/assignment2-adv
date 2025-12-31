# SQL Scripts Guidelines

**Scope**: Database queries, complex backfills, data migrations  
**Applies to**: `*.sql` files, inline SQL in Python code  
**Tools**: pgFormatter, SQLFluff, EXPLAIN ANALYZE  
**Last Updated**: 2025-12-30

---

## SQL Query Patterns

### SELECT Queries

```sql
-- GOOD: Explicit column selection, meaningful aliases
SELECT
    o.id AS order_id,
    o.customer_id,
    o.total_amount,
    r.name AS restaurant_name,
    o.created_at
FROM orders o
JOIN restaurants r ON o.restaurant_id = r.id
WHERE o.status = 'CONFIRMED'
  AND o.created_at >= CURRENT_DATE - INTERVAL '7 days'
ORDER BY o.created_at DESC
LIMIT 20;

-- AVOID: SELECT *, implicit joins
SELECT * FROM orders, restaurants
WHERE orders.restaurant_id = restaurants.id;
```

### INSERT Statements

```sql
-- GOOD: Explicit column list, parameterized values
INSERT INTO orders (
    customer_id,
    restaurant_id,
    status,
    total_amount,
    delivery_address,
    created_at
) VALUES (
    $1, $2, 'PENDING', $3, $4, CURRENT_TIMESTAMP
);

-- AVOID: No column list, magic values
INSERT INTO orders VALUES (DEFAULT, 'cust_1', 'rest_1', 'PENDING', 450.00, '123 Main St', NOW());
```

### UPDATE Statements

```sql
-- GOOD: WHERE clause with primary key, optimistic locking
UPDATE orders
SET status = 'CONFIRMED',
    updated_at = CURRENT_TIMESTAMP
WHERE id = $1
  AND status = 'PENDING'  -- Optimistic lock
  AND updated_at = $2;    -- Version check

-- AVOID: No WHERE conditions (updates all rows)
UPDATE orders SET status = 'CONFIRMED';
```

### DELETE Statements

```sql
-- GOOD: Specific conditions, soft delete preferred
UPDATE orders
SET deleted_at = CURRENT_TIMESTAMP,
    status = 'CANCELLED'
WHERE id = $1
  AND status IN ('PENDING', 'CONFIRMED');

-- AVOID: Hard delete without conditions
DELETE FROM orders WHERE created_at < '2025-01-01';
```

---

## Index Strategy

### Index Naming Convention

```
idx_{table}_{columns}_{purpose}
```

Examples:
- `idx_orders_customer_created` — Orders by customer and creation time
- `idx_restaurants_location_open` — Restaurants by location and open status
- `idx_payments_idempotency_key` — Payments by idempotency key

### Index Creation

```sql
-- Composite index for common query patterns
CREATE INDEX CONCURRENTLY idx_orders_customer_created
ON orders(customer_id, created_at DESC);

-- Partial index for filtered queries
CREATE INDEX CONCURRENTLY idx_restaurants_location_open
ON restaurants(location, is_open)
WHERE is_open = true;

-- Unique index for constraints
CREATE UNIQUE INDEX CONCURRENTLY idx_payments_idempotency_key
ON payments(idempotency_key);

-- Functional index for expressions
CREATE INDEX CONCURRENTLY idx_orders_created_date
ON orders(DATE(created_at));
```

### Index Maintenance

```sql
-- Analyze index usage
SELECT
    schemaname,
    tablename,
    indexname,
    idx_scan,
    idx_tup_read,
    idx_tup_fetch
FROM pg_stat_user_indexes
ORDER BY idx_scan DESC;

-- Reindex unused indexes (during maintenance window)
REINDEX INDEX CONCURRENTLY idx_unused_index;

-- Remove unused indexes
DROP INDEX CONCURRENTLY IF EXISTS idx_unused_index;
```

---

## Query Optimization

### EXPLAIN ANALYZE

```sql
-- Analyze query execution plan
EXPLAIN (ANALYZE, BUFFERS, VERBOSE)
SELECT o.id, r.name, COUNT(oi.id) as item_count
FROM orders o
JOIN restaurants r ON o.restaurant_id = r.id
LEFT JOIN order_items oi ON o.id = oi.order_id
WHERE o.created_at >= CURRENT_DATE - INTERVAL '30 days'
GROUP BY o.id, r.name
ORDER BY o.created_at DESC
LIMIT 20;
```

### Common Optimizations

```sql
-- GOOD: Use EXISTS for existence checks
SELECT r.name
FROM restaurants r
WHERE EXISTS (
    SELECT 1 FROM orders o
    WHERE o.restaurant_id = r.id
    AND o.status = 'DELIVERED'
);

-- AVOID: Use COUNT(*) for existence
SELECT r.name
FROM restaurants r
WHERE (
    SELECT COUNT(*) FROM orders o
    WHERE o.restaurant_id = r.id
) > 0;

-- GOOD: Use UNION ALL for combining similar queries
SELECT 'restaurant' as type, id, name FROM restaurants
UNION ALL
SELECT 'customer' as type, id, name FROM customers;

-- AVOID: Use OR which can't use indexes efficiently
SELECT * FROM orders WHERE customer_id = $1 OR restaurant_id = $2;
```

### CTE (Common Table Expressions)

```sql
-- GOOD: CTE for complex queries
WITH order_stats AS (
    SELECT
        restaurant_id,
        COUNT(*) as total_orders,
        AVG(total_amount) as avg_order_value,
        SUM(total_amount) as total_revenue
    FROM orders
    WHERE created_at >= CURRENT_DATE - INTERVAL '30 days'
    GROUP BY restaurant_id
)
SELECT
    r.name,
    os.total_orders,
    os.avg_order_value,
    os.total_revenue
FROM restaurants r
JOIN order_stats os ON r.id = os.restaurant_id
ORDER BY os.total_revenue DESC;
```

---

## Data Migration Scripts

### Backfill Pattern

```sql
-- Migration: Add normalized delivery addresses
-- Run in batches to avoid long-running transactions

DO $$
DECLARE
    batch_size INTEGER := 1000;
    updated_count INTEGER;
BEGIN
    LOOP
        -- Update batch
        UPDATE orders
        SET delivery_address_normalized = LOWER(TRIM(delivery_address))
        WHERE delivery_address_normalized IS NULL
        AND id IN (
            SELECT id FROM orders
            WHERE delivery_address_normalized IS NULL
            LIMIT batch_size
        );
        
        GET DIAGNOSTICS updated_count = ROW_COUNT;
        
        -- Log progress
        RAISE NOTICE 'Updated % rows', updated_count;
        
        -- Exit when no more rows to update
        EXIT WHEN updated_count = 0;
        
        -- Small delay to reduce load
        PERFORM pg_sleep(0.1);
    END LOOP;
    
    RAISE NOTICE 'Backfill completed';
END $$;
```

### Idempotent Migrations

```sql
-- Migration: Add new column with default
-- Safe to run multiple times

DO $$
BEGIN
    -- Check if column already exists
    IF NOT EXISTS (
        SELECT 1 FROM information_schema.columns
        WHERE table_name = 'orders'
        AND column_name = 'delivery_fee'
    ) THEN
        -- Add column
        ALTER TABLE orders ADD COLUMN delivery_fee DECIMAL(10,2) DEFAULT 0.00;
        
        -- Backfill existing orders
        UPDATE orders SET delivery_fee = 50.00 WHERE total_amount > 500.00;
        UPDATE orders SET delivery_fee = 30.00 WHERE total_amount BETWEEN 200.00 AND 500.00;
        UPDATE orders SET delivery_fee = 0.00 WHERE total_amount < 200.00;
        
        RAISE NOTICE 'Added delivery_fee column and backfilled data';
    ELSE
        RAISE NOTICE 'delivery_fee column already exists, skipping';
    END IF;
END $$;
```

### Rollback Scripts

```sql
-- Rollback for delivery_fee migration

DO $$
BEGIN
    -- Check if column exists
    IF EXISTS (
        SELECT 1 FROM information_schema.columns
        WHERE table_name = 'orders'
        AND column_name = 'delivery_fee'
    ) THEN
        -- Drop column
        ALTER TABLE orders DROP COLUMN IF EXISTS delivery_fee;
        
        RAISE NOTICE 'Removed delivery_fee column';
    ELSE
        RAISE NOTICE 'delivery_fee column does not exist, skipping rollback';
    END IF;
END $$;
```

---

## Stored Procedures & Functions

### Function Template

```sql
CREATE OR REPLACE FUNCTION calculate_restaurant_rating(restaurant_id UUID)
RETURNS DECIMAL(3,2)
LANGUAGE plpgsql
AS $$
DECLARE
    avg_rating DECIMAL(3,2);
BEGIN
    -- Calculate weighted average rating
    SELECT
        CASE
            WHEN COUNT(*) = 0 THEN 0
            ELSE ROUND(AVG(rating)::DECIMAL, 2)
        END INTO avg_rating
    FROM restaurant_reviews
    WHERE restaurant_id = $1
    AND created_at >= CURRENT_DATE - INTERVAL '90 days';  -- Recent reviews only
    
    RETURN COALESCE(avg_rating, 0);
END;
$$;

-- Usage
SELECT id, name, calculate_restaurant_rating(id) as rating
FROM restaurants;
```

### Trigger Example

```sql
-- Trigger: Update restaurant rating when review is added/updated

CREATE OR REPLACE FUNCTION update_restaurant_rating()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
BEGIN
    -- Recalculate rating
    UPDATE restaurants
    SET rating = calculate_restaurant_rating(NEW.restaurant_id),
        updated_at = CURRENT_TIMESTAMP
    WHERE id = NEW.restaurant_id;
    
    RETURN NEW;
END;
$$;

CREATE TRIGGER trigger_update_restaurant_rating
    AFTER INSERT OR UPDATE OR DELETE ON restaurant_reviews
    FOR EACH ROW EXECUTE FUNCTION update_restaurant_rating();
```

---

## Performance Monitoring

### Query Performance

```sql
-- Find slow queries
SELECT
    query,
    calls,
    total_time,
    mean_time,
    rows
FROM pg_stat_statements
WHERE mean_time > 1000  -- Queries taking >1 second on average
ORDER BY mean_time DESC
LIMIT 10;

-- Table bloat analysis
SELECT
    schemaname,
    tablename,
    n_dead_tup,
    n_live_tup,
    ROUND(n_dead_tup::DECIMAL / (n_live_tup + n_dead_tup) * 100, 2) as bloat_ratio
FROM pg_stat_user_tables
WHERE n_dead_tup > 0
ORDER BY bloat_ratio DESC;

-- Index usage
SELECT
    indexname,
    idx_scan,
    idx_tup_read,
    idx_tup_fetch
FROM pg_stat_user_indexes
WHERE idx_scan = 0  -- Unused indexes
ORDER BY indexname;
```

### Connection Monitoring

```sql
-- Active connections
SELECT
    datname,
    usename,
    client_addr,
    state,
    query_start,
    state_change
FROM pg_stat_activity
WHERE state = 'active';

-- Connection count by state
SELECT state, COUNT(*) as count
FROM pg_stat_activity
GROUP BY state;
```

---

## Security Best Practices

### Parameterized Queries

```sql
-- GOOD: Use parameters to prevent SQL injection
PREPARE get_order(UUID) AS
SELECT * FROM orders WHERE id = $1;

EXECUTE get_order('550e8400-e29b-41d4-a716-446655440000');

-- AVOID: String concatenation
SELECT * FROM orders WHERE id = '550e8400-e29b-41d4-a716-446655440000';
```

### Least Privilege

```sql
-- Create read-only user for analytics
CREATE USER analytics_user WITH PASSWORD 'secure_password';
GRANT CONNECT ON DATABASE swifteats TO analytics_user;
GRANT USAGE ON SCHEMA public TO analytics_user;
GRANT SELECT ON ALL TABLES IN SCHEMA public TO analytics_user;

-- Create application user with minimal privileges
CREATE USER app_user WITH PASSWORD 'secure_password';
GRANT CONNECT ON DATABASE swifteats TO app_user;
-- Grant only necessary permissions for app operations
```

### Row Level Security (RLS)

```sql
-- Enable RLS on sensitive tables
ALTER TABLE payments ENABLE ROW LEVEL SECURITY;

-- Policy: Users can only see their own payments
CREATE POLICY payments_own_payments ON payments
    FOR ALL USING (customer_id = current_user_id());

-- Policy: Restaurants can see payments for their orders
CREATE POLICY payments_restaurant_orders ON payments
    FOR SELECT USING (
        EXISTS (
            SELECT 1 FROM orders o
            WHERE o.id = payments.order_id
            AND o.restaurant_id = current_restaurant_id()
        )
    );
```

---

## Backup & Recovery

### Backup Scripts

```bash
#!/bin/bash
# backup.sh - Database backup script

BACKUP_DIR="/backups"
DATE=$(date +%Y%m%d_%H%M%S)
BACKUP_FILE="${BACKUP_DIR}/swifteats_${DATE}.sql"

# Create backup
pg_dump -h localhost -U postgres -d swifteats \
    --no-owner \
    --no-privileges \
    --clean \
    --if-exists \
    --format=custom \
    > "${BACKUP_FILE}"

# Compress
gzip "${BACKUP_FILE}"

# Cleanup old backups (keep last 7 days)
find "${BACKUP_DIR}" -name "*.sql.gz" -mtime +7 -delete

echo "Backup completed: ${BACKUP_FILE}.gz"
```

### Restore Scripts

```bash
#!/bin/bash
# restore.sh - Database restore script

BACKUP_FILE="$1"

if [ -z "$BACKUP_FILE" ]; then
    echo "Usage: $0 <backup_file>"
    exit 1
fi

# Terminate active connections
psql -h localhost -U postgres -d postgres -c "
SELECT pg_terminate_backend(pid)
FROM pg_stat_activity
WHERE datname = 'swifteats' AND pid <> pg_backend_pid();
"

# Drop and recreate database
dropdb -h localhost -U postgres swifteats
createdb -h localhost -U postgres swifteats

# Restore from backup
pg_restore -h localhost -U postgres -d swifteats \
    --no-owner \
    --no-privileges \
    --clean \
    --if-exists \
    "${BACKUP_FILE}"

echo "Restore completed from ${BACKUP_FILE}"
```

---

## Testing SQL Scripts

### Unit Tests for Functions

```sql
-- Test calculate_restaurant_rating function

DO $$
DECLARE
    test_rating DECIMAL(3,2);
BEGIN
    -- Insert test data
    INSERT INTO restaurants (id, name) VALUES ('test_rest_1', 'Test Restaurant');
    INSERT INTO restaurant_reviews (restaurant_id, rating) VALUES
        ('test_rest_1', 5),
        ('test_rest_1', 4),
        ('test_rest_1', 3);
    
    -- Test function
    SELECT calculate_restaurant_rating('test_rest_1') INTO test_rating;
    
    -- Assert result
    IF test_rating = 4.00 THEN
        RAISE NOTICE 'Test passed: rating = %', test_rating;
    ELSE
        RAISE EXCEPTION 'Test failed: expected 4.00, got %', test_rating;
    END IF;
    
    -- Cleanup
    DELETE FROM restaurant_reviews WHERE restaurant_id = 'test_rest_1';
    DELETE FROM restaurants WHERE id = 'test_rest_1';
END $$;
```

### Integration Tests

```python
# tests/integration/test_sql_queries.py

@pytest.mark.integration
async def test_complex_order_query_performance(docker_compose, async_session):
    """Test that complex order queries meet performance targets."""
    
    # Execute query with EXPLAIN ANALYZE
    result = await async_session.execute(
        text("""
        EXPLAIN (ANALYZE, BUFFERS)
        SELECT o.id, r.name, COUNT(oi.id) as item_count
        FROM orders o
        JOIN restaurants r ON o.restaurant_id = r.id
        LEFT JOIN order_items oi ON o.id = oi.order_id
        WHERE o.created_at >= CURRENT_DATE - INTERVAL '30 days'
        GROUP BY o.id, r.name
        ORDER BY o.created_at DESC
        LIMIT 20;
        """)
    )
    
    plan = result.scalar()
    
    # Parse execution time from EXPLAIN output
    import re
    time_match = re.search(r'Execution time: (\d+\.\d+) ms', plan)
    if time_match:
        execution_time = float(time_match.group(1))
        assert execution_time < 100, f"Query too slow: {execution_time}ms"
```

---

**SQL Tools**:
```bash
# Format SQL
pg_format -f 2 -u 2 query.sql

# Lint SQL
sqlfluff lint --dialect postgres query.sql

# Analyze query
psql -c "EXPLAIN (ANALYZE, BUFFERS) SELECT ..."

# Monitor connections
psql -c "SELECT * FROM pg_stat_activity;"

# Backup database
pg_dump -Fc swifteats > backup.dump

# Restore database
pg_restore -d swifteats backup.dump
```

