SELECT 'CREATE DATABASE gbp_review_intelligence_test'
WHERE NOT EXISTS (
    SELECT FROM pg_database WHERE datname = 'gbp_review_intelligence_test'
)\gexec
