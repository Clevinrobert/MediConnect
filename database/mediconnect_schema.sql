 -- ========================================================
-- MediConnect MySQL 8 Schema DDL
-- Authoritative Schema Definition (Mirrors Django Migration 0001_initial)
-- Use for direct inspection or bootstrapping in MySQL Workbench / CLI
-- ========================================================

CREATE DATABASE IF NOT EXISTS `mediconnect`
  CHARACTER SET utf8mb4
  COLLATE utf8mb4_unicode_ci;

USE `mediconnect`;

-- 1. Roles Table
CREATE TABLE IF NOT EXISTS `roles` (
  `id` BIGINT NOT NULL AUTO_INCREMENT PRIMARY KEY,
  `role_name` VARCHAR(50) NOT NULL UNIQUE,
  `description` TEXT NULL,
  INDEX `idx_roles_role_name` (`role_name`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 2. Users Table
CREATE TABLE IF NOT EXISTS `users` (
  `id` BIGINT NOT NULL AUTO_INCREMENT PRIMARY KEY,
  `username` VARCHAR(150) NOT NULL UNIQUE,
  `email` VARCHAR(254) NOT NULL UNIQUE,
  `password_hash` VARCHAR(255) NOT NULL,
  `phone` VARCHAR(20) NULL,
  `is_active` TINYINT(1) NOT NULL DEFAULT 1,
  `is_verified` TINYINT(1) NOT NULL DEFAULT 0,
  `is_staff` TINYINT(1) NOT NULL DEFAULT 0,
  `is_superuser` TINYINT(1) NOT NULL DEFAULT 0,
  
  `last_login` DATETIME(6) NULL,
  `created_at` DATETIME(6) NOT NULL,
  `updated_at` DATETIME(6) NOT NULL,
  INDEX `idx_users_username` (`username`),
  INDEX `idx_users_email` (`email`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 3. User Roles Association Table
CREATE TABLE IF NOT EXISTS `user_roles` (
  `id` BIGINT NOT NULL AUTO_INCREMENT PRIMARY KEY,
  `user_id` BIGINT NOT NULL,
  `role_id` BIGINT NOT NULL,
  `assigned_by` BIGINT NULL,
  `assigned_at` DATETIME(6) NOT NULL,
  UNIQUE KEY `uniq_user_role` (`user_id`, `role_id`),
  CONSTRAINT `fk_user_roles_user` FOREIGN KEY (`user_id`) REFERENCES `users` (`id`) ON DELETE CASCADE,
  CONSTRAINT `fk_user_roles_role` FOREIGN KEY (`role_id`) REFERENCES `roles` (`id`) ON DELETE CASCADE,
  CONSTRAINT `fk_user_roles_assigned_by` FOREIGN KEY (`assigned_by`) REFERENCES `users` (`id`) ON DELETE SET NULL,
  INDEX `idx_user_roles_user` (`user_id`),
  INDEX `idx_user_roles_role` (`role_id`),
  INDEX `idx_user_roles_assigned_by` (`assigned_by`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 4. Initial System Roles Provisioning
INSERT INTO `roles` (`role_name`, `description`)
VALUES
  ('PATIENT', 'Hospital patient seeking appointments and telehealth consultations'),
  ('DOCTOR', 'Medical professional conducting appointments and telehealth sessions'),
  ('ADMIN', 'Hospital system administrator with global operational authority'),
  ('RECEPTIONIST', 'Front-desk personnel handling patient check-in and basic scheduling')
ON DUPLICATE KEY UPDATE `description`=VALUES(`description`);

-- ========================================================
-- Phase 2: Departments, Specialities & User Role Profiles
-- ========================================================

-- 5. Departments Table
CREATE TABLE IF NOT EXISTS `departments` (
  `id` BIGINT NOT NULL AUTO_INCREMENT PRIMARY KEY,
  `name` VARCHAR(100) NOT NULL UNIQUE,
  `code` VARCHAR(20) NOT NULL UNIQUE,
  `description` TEXT NOT NULL,
  `head_of_department_id` BIGINT NULL,
  `is_active` TINYINT(1) NOT NULL DEFAULT 1,
  `created_at` DATETIME(6) NOT NULL,
  `updated_at` DATETIME(6) NOT NULL,
  INDEX `idx_departments_name` (`name`),
  INDEX `idx_departments_code` (`code`),
  INDEX `idx_departments_is_active` (`is_active`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 6. Specialities Table
CREATE TABLE IF NOT EXISTS `specialities` (
  `id` BIGINT NOT NULL AUTO_INCREMENT PRIMARY KEY,
  `name` VARCHAR(100) NOT NULL UNIQUE,
  `code` VARCHAR(30) NOT NULL UNIQUE,
  `department_id` BIGINT NOT NULL,
  `description` TEXT NOT NULL,
  `is_active` TINYINT(1) NOT NULL DEFAULT 1,
  `created_at` DATETIME(6) NOT NULL,
  `updated_at` DATETIME(6) NOT NULL,
  CONSTRAINT `fk_specialities_department` FOREIGN KEY (`department_id`) REFERENCES `departments` (`id`) ON DELETE CASCADE,
  INDEX `idx_specialities_name` (`name`),
  INDEX `idx_specialities_code` (`code`),
  INDEX `idx_specialities_dept` (`department_id`),
  INDEX `idx_specialities_is_active` (`is_active`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 7. Patient Profiles Table
CREATE TABLE IF NOT EXISTS `patient_profiles` (
  `id` BIGINT NOT NULL AUTO_INCREMENT PRIMARY KEY,
  `user_id` BIGINT NOT NULL UNIQUE,
  `date_of_birth` DATE NULL,
  `gender` VARCHAR(10) NOT NULL DEFAULT '',
  `blood_group` VARCHAR(10) NOT NULL DEFAULT 'UNKNOWN',
  `emergency_contact_name` VARCHAR(100) NOT NULL DEFAULT '',
  `emergency_contact_phone` VARCHAR(20) NOT NULL DEFAULT '',
  `address` TEXT NOT NULL,
  `medical_history_summary` TEXT NOT NULL,
  `created_at` DATETIME(6) NOT NULL,
  `updated_at` DATETIME(6) NOT NULL,
  CONSTRAINT `fk_patient_profiles_user` FOREIGN KEY (`user_id`) REFERENCES `users` (`id`) ON DELETE CASCADE,
  INDEX `idx_patient_profiles_user` (`user_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 8. Doctor Profiles Table
CREATE TABLE IF NOT EXISTS `doctor_profiles` (
  `id` BIGINT NOT NULL AUTO_INCREMENT PRIMARY KEY,
  `user_id` BIGINT NOT NULL UNIQUE,
  `department_id` BIGINT NULL,
  `license_number` VARCHAR(100) NOT NULL UNIQUE,
  `consultation_fee` DECIMAL(10,2) NOT NULL DEFAULT 0.00,
  `bio` TEXT NOT NULL,
  `qualifications` VARCHAR(255) NOT NULL DEFAULT '',
  `years_of_experience` INT UNSIGNED NOT NULL DEFAULT 0,
  `is_available_for_telehealth` TINYINT(1) NOT NULL DEFAULT 1,
  `is_active` TINYINT(1) NOT NULL DEFAULT 1,
  `created_at` DATETIME(6) NOT NULL,
  `updated_at` DATETIME(6) NOT NULL,
  CONSTRAINT `fk_doctor_profiles_user` FOREIGN KEY (`user_id`) REFERENCES `users` (`id`) ON DELETE CASCADE,
  CONSTRAINT `fk_doctor_profiles_dept` FOREIGN KEY (`department_id`) REFERENCES `departments` (`id`) ON DELETE SET NULL,
  INDEX `idx_doctor_profiles_user` (`user_id`),
  INDEX `idx_doctor_profiles_license` (`license_number`),
  INDEX `idx_doctor_profiles_dept` (`department_id`),
  INDEX `idx_doctor_profiles_telehealth` (`is_available_for_telehealth`),
  INDEX `idx_doctor_profiles_is_active` (`is_active`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- Add head_of_department FK constraint after doctor_profiles table creation
ALTER TABLE `departments`
  ADD CONSTRAINT `fk_departments_hod` FOREIGN KEY (`head_of_department_id`) REFERENCES `doctor_profiles` (`id`) ON DELETE SET NULL;

-- 9. Doctor Specialities Table (Many-to-Many Mapping)
CREATE TABLE IF NOT EXISTS `doctor_specialities` (
  `id` BIGINT NOT NULL AUTO_INCREMENT PRIMARY KEY,
  `doctor_id` BIGINT NOT NULL,
  `speciality_id` BIGINT NOT NULL,
  `is_primary` TINYINT(1) NOT NULL DEFAULT 0,
  `created_at` DATETIME(6) NOT NULL,
  UNIQUE KEY `uniq_doctor_speciality` (`doctor_id`, `speciality_id`),
  CONSTRAINT `fk_doctor_spec_doctor` FOREIGN KEY (`doctor_id`) REFERENCES `doctor_profiles` (`id`) ON DELETE CASCADE,
  CONSTRAINT `fk_doctor_spec_speciality` FOREIGN KEY (`speciality_id`) REFERENCES `specialities` (`id`) ON DELETE CASCADE,
  INDEX `idx_doc_spec_doctor` (`doctor_id`),
  INDEX `idx_doc_spec_speciality` (`speciality_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 10. Receptionist Profiles Table
CREATE TABLE IF NOT EXISTS `receptionist_profiles` (
  `id` BIGINT NOT NULL AUTO_INCREMENT PRIMARY KEY,
  `user_id` BIGINT NOT NULL UNIQUE,
  `staff_id` VARCHAR(50) NOT NULL UNIQUE,
  `desk_location` VARCHAR(100) NOT NULL DEFAULT '',
  `shift_details` VARCHAR(100) NOT NULL DEFAULT '',
  `created_at` DATETIME(6) NOT NULL,
  `updated_at` DATETIME(6) NOT NULL,
  CONSTRAINT `fk_receptionist_profiles_user` FOREIGN KEY (`user_id`) REFERENCES `users` (`id`) ON DELETE CASCADE,
  INDEX `idx_receptionist_profiles_user` (`user_id`),
  INDEX `idx_receptionist_profiles_staff_id` (`staff_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ========================================================
-- Phase 3: Doctor Availability & Appointment Scheduling
-- ========================================================

-- 11. Doctor Working Schedules Table
CREATE TABLE IF NOT EXISTS `doctor_schedules` (
  `id` BIGINT NOT NULL AUTO_INCREMENT PRIMARY KEY,
  `doctor_id` BIGINT NOT NULL,
  `weekday` SMALLINT UNSIGNED NOT NULL,
  `start_time` TIME NOT NULL,
  `end_time` TIME NOT NULL,
  `slot_duration_minutes` INT UNSIGNED NOT NULL DEFAULT 30,
  `effective_from` DATE NULL,
  `effective_until` DATE NULL,
  `is_active` TINYINT(1) NOT NULL DEFAULT 1,
  `created_at` DATETIME(6) NOT NULL,
  `updated_at` DATETIME(6) NOT NULL,
  CONSTRAINT `fk_doc_sched_doctor` FOREIGN KEY (`doctor_id`) REFERENCES `doctor_profiles` (`id`) ON DELETE CASCADE,
  INDEX `idx_doc_sched_lookup` (`doctor_id`, `weekday`, `is_active`),
  INDEX `idx_doc_sched_weekday` (`weekday`),
  INDEX `idx_doc_sched_times` (`start_time`, `end_time`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 12. Doctor Breaks Table
CREATE TABLE IF NOT EXISTS `doctor_breaks` (
  `id` BIGINT NOT NULL AUTO_INCREMENT PRIMARY KEY,
  `doctor_id` BIGINT NOT NULL,
  `weekday` SMALLINT UNSIGNED NULL,
  `start_time` TIME NOT NULL,
  `end_time` TIME NOT NULL,
  `description` VARCHAR(100) NOT NULL DEFAULT 'Lunch Break',
  `effective_from` DATE NULL,
  `effective_until` DATE NULL,
  `is_active` TINYINT(1) NOT NULL DEFAULT 1,
  `created_at` DATETIME(6) NOT NULL,
  `updated_at` DATETIME(6) NOT NULL,
  CONSTRAINT `fk_doc_breaks_doctor` FOREIGN KEY (`doctor_id`) REFERENCES `doctor_profiles` (`id`) ON DELETE CASCADE,
  INDEX `idx_doc_breaks_lookup` (`doctor_id`, `is_active`),
  INDEX `idx_doc_breaks_weekday` (`weekday`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 13. Doctor Holidays Table
CREATE TABLE IF NOT EXISTS `doctor_holidays` (
  `id` BIGINT NOT NULL AUTO_INCREMENT PRIMARY KEY,
  `doctor_id` BIGINT NOT NULL,
  `holiday_date` DATE NOT NULL,
  `description` VARCHAR(255) NOT NULL DEFAULT 'Annual Leave / Public Holiday',
  `created_at` DATETIME(6) NOT NULL,
  UNIQUE KEY `uniq_doctor_holiday` (`doctor_id`, `holiday_date`),
  CONSTRAINT `fk_doc_holidays_doctor` FOREIGN KEY (`doctor_id`) REFERENCES `doctor_profiles` (`id`) ON DELETE CASCADE,
  INDEX `idx_doc_holidays_date` (`holiday_date`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 14. Doctor Unavailable Periods Table
CREATE TABLE IF NOT EXISTS `doctor_unavailable_periods` (
  `id` BIGINT NOT NULL AUTO_INCREMENT PRIMARY KEY,
  `doctor_id` BIGINT NOT NULL,
  `start_datetime` DATETIME(6) NOT NULL,
  `end_datetime` DATETIME(6) NOT NULL,
  `reason` VARCHAR(255) NOT NULL DEFAULT '',
  `created_by_id` BIGINT NULL,
  `created_at` DATETIME(6) NOT NULL,
  CONSTRAINT `fk_doc_unavail_doctor` FOREIGN KEY (`doctor_id`) REFERENCES `doctor_profiles` (`id`) ON DELETE CASCADE,
  CONSTRAINT `fk_doc_unavail_user` FOREIGN KEY (`created_by_id`) REFERENCES `users` (`id`) ON DELETE SET NULL,
  INDEX `idx_doc_unavail_range` (`doctor_id`, `start_datetime`, `end_datetime`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 15. Appointments Table
CREATE TABLE IF NOT EXISTS `appointments` (
  `id` BIGINT NOT NULL AUTO_INCREMENT PRIMARY KEY,
  `patient_id` BIGINT NOT NULL,
  `doctor_id` BIGINT NOT NULL,
  `appointment_date` DATE NOT NULL,
  `start_time` TIME NOT NULL,
  `end_time` TIME NOT NULL,
  `appointment_type` VARCHAR(20) NOT NULL DEFAULT 'IN_PERSON',
  `status` VARCHAR(20) NOT NULL DEFAULT 'CONFIRMED',
  `reason_for_visit` TEXT NOT NULL,
  `cancellation_reason` TEXT NOT NULL,
  `cancelled_by_id` BIGINT NULL,
  `cancelled_at` DATETIME(6) NULL,
  `created_by_id` BIGINT NULL,
  `created_at` DATETIME(6) NOT NULL,
  `updated_at` DATETIME(6) NOT NULL,
  CONSTRAINT `fk_appointments_patient` FOREIGN KEY (`patient_id`) REFERENCES `patient_profiles` (`id`) ON DELETE RESTRICT,
  CONSTRAINT `fk_appointments_doctor` FOREIGN KEY (`doctor_id`) REFERENCES `doctor_profiles` (`id`) ON DELETE RESTRICT,
  CONSTRAINT `fk_appointments_cancelled_by` FOREIGN KEY (`cancelled_by_id`) REFERENCES `users` (`id`) ON DELETE SET NULL,
  CONSTRAINT `fk_appointments_created_by` FOREIGN KEY (`created_by_id`) REFERENCES `users` (`id`) ON DELETE SET NULL,
  INDEX `idx_appointments_doc_date_stat` (`doctor_id`, `appointment_date`, `status`),
  INDEX `idx_appointments_patient_stat` (`patient_id`, `status`),
  INDEX `idx_appointments_date_stat` (`appointment_date`, `status`),
  INDEX `idx_appointments_times` (`start_time`, `end_time`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;



