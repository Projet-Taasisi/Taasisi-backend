#!/bin/bash
set -e

echo "🏫 Starting School Service..."

# Wait for database to be ready
echo "⏳ Waiting for database connection..."
python -c "
import time
import psycopg2
import os
from urllib.parse import urlparse

db_url = os.getenv('DATABASE_URL', 'postgresql://postgres:postgres@school-db:5432/school_db')
parsed = urlparse(db_url)

max_attempts = 30
attempt = 0

while attempt < max_attempts:
    try:
        conn = psycopg2.connect(
            host=parsed.hostname,
            port=parsed.port,
            user=parsed.username,
            password=parsed.password,
            database=parsed.path[1:]
        )
        conn.close()
        print('✅ Database connection successful!')
        break
    except psycopg2.OperationalError:
        attempt += 1
        print(f'⏳ Database not ready, attempt {attempt}/{max_attempts}...')
        time.sleep(2)
else:
    print('❌ Could not connect to database after 30 attempts')
    exit(1)
"

echo "🚀 Starting School Service application..."
exec "$@"
