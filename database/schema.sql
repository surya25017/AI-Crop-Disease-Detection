-- ============================================================================
-- AgroAI: AI-Powered Crop Disease Detection & Smart Agriculture Assistant
-- MySQL 8.0+ Relational Database Schema
-- ============================================================================

CREATE DATABASE IF NOT EXISTS `crop_disease_db`
  CHARACTER SET utf8mb4
  COLLATE utf8mb4_unicode_ci;

USE `crop_disease_db`;

-- 1. users
CREATE TABLE IF NOT EXISTS `users` (
  `id` INT UNSIGNED NOT NULL AUTO_INCREMENT,
  `full_name` VARCHAR(120) NOT NULL,
  `email` VARCHAR(160) NOT NULL,
  `password_hash` VARCHAR(255) NOT NULL,
  `role` ENUM('farmer', 'admin') NOT NULL DEFAULT 'farmer',
  `phone` VARCHAR(25) NULL,
  `location` VARCHAR(160) NULL,
  `preferred_language` ENUM('en', 'ta') NOT NULL DEFAULT 'en',
  `is_active` BOOLEAN NOT NULL DEFAULT TRUE,
  `last_login_at` DATETIME NULL,
  `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `updated_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uq_users_email` (`email`),
  KEY `idx_users_role` (`role`),
  KEY `idx_users_active` (`is_active`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 2. crops
CREATE TABLE IF NOT EXISTS `crops` (
  `id` INT UNSIGNED NOT NULL AUTO_INCREMENT,
  `name` VARCHAR(100) NOT NULL,
  `name_ta` VARCHAR(140) NULL,
  `scientific_name` VARCHAR(140) NULL,
  `description` TEXT NULL,
  `description_ta` TEXT NULL,
  `season` VARCHAR(100) NULL,
  `climate` VARCHAR(160) NULL,
  `image_icon` VARCHAR(60) NOT NULL DEFAULT 'fa-seedling',
  `is_active` BOOLEAN NOT NULL DEFAULT TRUE,
  `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `updated_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uq_crops_name` (`name`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 3. diseases
CREATE TABLE IF NOT EXISTS `diseases` (
  `id` INT UNSIGNED NOT NULL AUTO_INCREMENT,
  `crop_id` INT UNSIGNED NOT NULL,
  `model_class_name` VARCHAR(160) NULL,
  `name` VARCHAR(160) NOT NULL,
  `name_ta` VARCHAR(220) NULL,
  `is_healthy` BOOLEAN NOT NULL DEFAULT FALSE,
  `severity_level` ENUM('None', 'Low', 'Moderate', 'High', 'Critical') NOT NULL DEFAULT 'Moderate',
  `description` TEXT NOT NULL,
  `description_ta` TEXT NULL,
  `symptoms` TEXT NOT NULL,
  `symptoms_ta` TEXT NULL,
  `causes` TEXT NULL,
  `causes_ta` TEXT NULL,
  `prevention_methods` TEXT NULL,
  `prevention_methods_ta` TEXT NULL,
  `is_supported` BOOLEAN NOT NULL DEFAULT TRUE,
  `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `updated_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uq_diseases_model_class` (`model_class_name`),
  KEY `idx_diseases_crop_id` (`crop_id`),
  KEY `idx_diseases_is_healthy` (`is_healthy`),
  CONSTRAINT `fk_diseases_crop`
    FOREIGN KEY (`crop_id`) REFERENCES `crops` (`id`)
    ON DELETE RESTRICT ON UPDATE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 4. disease_treatments
CREATE TABLE IF NOT EXISTS `disease_treatments` (
  `id` INT UNSIGNED NOT NULL AUTO_INCREMENT,
  `disease_id` INT UNSIGNED NOT NULL,
  `management_practices` TEXT NOT NULL,
  `management_practices_ta` TEXT NULL,
  `organic_treatment` TEXT NOT NULL,
  `organic_treatment_ta` TEXT NULL,
  `chemical_guidance` TEXT NOT NULL,
  `chemical_guidance_ta` TEXT NULL,
  `preventive_practices` TEXT NOT NULL,
  `preventive_practices_ta` TEXT NULL,
  `irrigation_care` TEXT NOT NULL,
  `irrigation_care_ta` TEXT NULL,
  `safety_note` TEXT NULL,
  `safety_note_ta` TEXT NULL,
  `reviewed_source` VARCHAR(200) NULL,
  `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `updated_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uq_treatments_disease` (`disease_id`),
  CONSTRAINT `fk_treatments_disease`
    FOREIGN KEY (`disease_id`) REFERENCES `diseases` (`id`)
    ON DELETE CASCADE ON UPDATE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 5. uploaded_images
CREATE TABLE IF NOT EXISTS `uploaded_images` (
  `id` INT UNSIGNED NOT NULL AUTO_INCREMENT,
  `user_id` INT UNSIGNED NOT NULL,
  `original_filename` VARCHAR(255) NOT NULL,
  `stored_filename` VARCHAR(255) NOT NULL,
  `file_path` VARCHAR(320) NOT NULL,
  `mime_type` VARCHAR(80) NOT NULL,
  `file_size_bytes` INT UNSIGNED NOT NULL,
  `width` INT UNSIGNED NULL,
  `height` INT UNSIGNED NULL,
  `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uq_uploaded_stored_filename` (`stored_filename`),
  KEY `idx_uploaded_user_id` (`user_id`),
  CONSTRAINT `fk_uploaded_images_user`
    FOREIGN KEY (`user_id`) REFERENCES `users` (`id`)
    ON DELETE CASCADE ON UPDATE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 6. detection_history
CREATE TABLE IF NOT EXISTS `detection_history` (
  `id` INT UNSIGNED NOT NULL AUTO_INCREMENT,
  `user_id` INT UNSIGNED NOT NULL,
  `image_id` INT UNSIGNED NOT NULL,
  `crop_id` INT UNSIGNED NULL,
  `disease_id` INT UNSIGNED NULL,
  `predicted_class` VARCHAR(160) NOT NULL,
  `predicted_label` VARCHAR(180) NOT NULL,
  `confidence_score` DECIMAL(5, 2) NOT NULL,
  `is_healthy` BOOLEAN NOT NULL DEFAULT FALSE,
  `is_low_confidence` BOOLEAN NOT NULL DEFAULT FALSE,
  `is_unknown_image` BOOLEAN NOT NULL DEFAULT FALSE,
  `leaf_score` DECIMAL(5, 3) NULL,
  `top_predictions_json` JSON NULL,
  `model_version` VARCHAR(80) NULL,
  `report_pdf_path` VARCHAR(320) NULL,
  `notes` TEXT NULL,
  `detected_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  KEY `idx_detection_user_id` (`user_id`),
  KEY `idx_detection_crop_id` (`crop_id`),
  KEY `idx_detection_disease_id` (`disease_id`),
  KEY `idx_detection_detected_at` (`detected_at`),
  KEY `idx_detection_status` (`is_healthy`, `is_unknown_image`),
  CONSTRAINT `fk_detection_user`
    FOREIGN KEY (`user_id`) REFERENCES `users` (`id`)
    ON DELETE CASCADE ON UPDATE CASCADE,
  CONSTRAINT `fk_detection_image`
    FOREIGN KEY (`image_id`) REFERENCES `uploaded_images` (`id`)
    ON DELETE CASCADE ON UPDATE CASCADE,
  CONSTRAINT `fk_detection_crop`
    FOREIGN KEY (`crop_id`) REFERENCES `crops` (`id`)
    ON DELETE SET NULL ON UPDATE CASCADE,
  CONSTRAINT `fk_detection_disease`
    FOREIGN KEY (`disease_id`) REFERENCES `diseases` (`id`)
    ON DELETE SET NULL ON UPDATE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 7. feedback
CREATE TABLE IF NOT EXISTS `feedback` (
  `id` INT UNSIGNED NOT NULL AUTO_INCREMENT,
  `user_id` INT UNSIGNED NOT NULL,
  `detection_id` INT UNSIGNED NOT NULL,
  `rating` TINYINT UNSIGNED NOT NULL,
  `was_helpful` BOOLEAN NOT NULL DEFAULT TRUE,
  `actual_disease_note` VARCHAR(200) NULL,
  `comment` TEXT NULL,
  `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  KEY `idx_feedback_user_id` (`user_id`),
  KEY `idx_feedback_detection_id` (`detection_id`),
  CONSTRAINT `chk_feedback_rating` CHECK (`rating` BETWEEN 1 AND 5),
  CONSTRAINT `fk_feedback_user`
    FOREIGN KEY (`user_id`) REFERENCES `users` (`id`)
    ON DELETE CASCADE ON UPDATE CASCADE,
  CONSTRAINT `fk_feedback_detection`
    FOREIGN KEY (`detection_id`) REFERENCES `detection_history` (`id`)
    ON DELETE CASCADE ON UPDATE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 8. admin_activity_logs
CREATE TABLE IF NOT EXISTS `admin_activity_logs` (
  `id` INT UNSIGNED NOT NULL AUTO_INCREMENT,
  `admin_id` INT UNSIGNED NOT NULL,
  `action` VARCHAR(120) NOT NULL,
  `target_type` VARCHAR(80) NOT NULL,
  `target_id` INT UNSIGNED NULL,
  `details` TEXT NULL,
  `ip_address` VARCHAR(64) NULL,
  `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  KEY `idx_admin_logs_admin_id` (`admin_id`),
  KEY `idx_admin_logs_created_at` (`created_at`),
  CONSTRAINT `fk_admin_logs_user`
    FOREIGN KEY (`admin_id`) REFERENCES `users` (`id`)
    ON DELETE CASCADE ON UPDATE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
