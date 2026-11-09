-- ========================================================
-- MediConnect Dedicated Test Database Provisioning Script
-- To be executed by MySQL Administrator (root)
-- ========================================================

-- 1. Create dedicated test database with utf8mb4 collation matching development
CREATE DATABASE IF NOT EXISTS test_mediconnect
  CHARACTER SET utf8mb4
  COLLATE utf8mb4_unicode_ci;

-- 2. Grant permissions on test_mediconnect to application test user
-- Option A: Grant access to existing development application user
GRANT ALL PRIVILEGES ON test_mediconnect.* TO 'mediconnect_app'@'127.0.0.1';

-- Option B (Alternative): Dedicated test user credentials
CREATE USER IF NOT EXISTS 'mediconnect_test'@'127.0.0.1' IDENTIFIED BY 'TestSecurePass2026!';
GRANT ALL PRIVILEGES ON test_mediconnect.* TO 'mediconnect_test'@'127.0.0.1';

-- 3. Flush privileges to apply changes immediately
FLUSH PRIVILEGES;

