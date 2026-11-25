CREATE DATABASE IF NOT EXISTS mediconnect_integration_test CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
CREATE DATABASE IF NOT EXISTS mediconnect_appointment_test CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
CREATE DATABASE IF NOT EXISTS mediconnect_billing_test CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
GRANT ALL PRIVILEGES ON mediconnect_integration_test.* TO 'mediconnect_test_user'@'%';
GRANT ALL PRIVILEGES ON mediconnect_appointment_test.* TO 'mediconnect_test_user'@'%';
GRANT ALL PRIVILEGES ON mediconnect_billing_test.* TO 'mediconnect_test_user'@'%';
FLUSH PRIVILEGES;

