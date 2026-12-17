-- Building Committee Management System - MySQL Schema
-- Tech Stack: HTML, CSS, Python Flask, MySQL

CREATE DATABASE IF NOT EXISTS building_committee
  CHARACTER SET utf8mb4
  COLLATE utf8mb4_unicode_ci;

USE building_committee;

-- 1. Members Table
CREATE TABLE IF NOT EXISTS members (
    member_id INT AUTO_INCREMENT PRIMARY KEY,
    name VARCHAR(100) NOT NULL,
    flat_no VARCHAR(20) NOT NULL,
    phone VARCHAR(20) NOT NULL UNIQUE,
    residency_type ENUM('Owner', 'Tenant') NOT NULL DEFAULT 'Owner',
    role ENUM('Admin', 'Treasurer', 'Member', 'Watchman') NOT NULL DEFAULT 'Member',
    password_hash VARCHAR(255) NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- 2. Bills Table (One Member -> Many Bills)
CREATE TABLE IF NOT EXISTS bills (
    bill_id INT AUTO_INCREMENT PRIMARY KEY,
    member_id INT NOT NULL,
    `month` VARCHAR(7) NOT NULL COMMENT 'Format: YYYY-MM',
    amount DECIMAL(10, 2) NOT NULL,
    due_date DATE NOT NULL,
    status ENUM('Pending', 'Paid') NOT NULL DEFAULT 'Pending',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_bills_member
        FOREIGN KEY (member_id) REFERENCES members(member_id)
        ON DELETE CASCADE,
    CONSTRAINT uq_member_month UNIQUE (member_id, `month`)
);

-- 3. Payments Table (One Bill -> One Payment)
CREATE TABLE IF NOT EXISTS payments (
    payment_id INT AUTO_INCREMENT PRIMARY KEY,
    bill_id INT NOT NULL UNIQUE,
    `date` DATE NOT NULL,
    `mode` ENUM('Cash', 'UPI', 'Bank Transfer', 'Cheque', 'Card') NOT NULL DEFAULT 'UPI',
    receipt_no VARCHAR(40) NOT NULL UNIQUE,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_payments_bill
        FOREIGN KEY (bill_id) REFERENCES bills(bill_id)
        ON DELETE CASCADE
);

-- 4. Complaints Table (One Member -> Many Complaints)
CREATE TABLE IF NOT EXISTS complaints (
    complaint_id INT AUTO_INCREMENT PRIMARY KEY,
    member_id INT NOT NULL,
    title VARCHAR(150) NOT NULL,
    description TEXT,
    category ENUM('Plumbing', 'Electrical', 'Security', 'Cleanliness', 'Lift/Common Area', 'Other') NOT NULL DEFAULT 'Other',
    priority ENUM('Low', 'Medium', 'High', 'Urgent') NOT NULL DEFAULT 'Medium',
    status ENUM('Open', 'In Progress', 'Closed') NOT NULL DEFAULT 'Open',
    assigned_to INT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    CONSTRAINT fk_complaints_member
        FOREIGN KEY (member_id) REFERENCES members(member_id)
        ON DELETE CASCADE,
    CONSTRAINT fk_complaints_assigned
        FOREIGN KEY (assigned_to) REFERENCES members(member_id)
        ON DELETE SET NULL
);

-- 5. Meetings Table
CREATE TABLE IF NOT EXISTS meetings (
    meeting_id INT AUTO_INCREMENT PRIMARY KEY,
    title VARCHAR(150) NOT NULL,
    `date` DATETIME NOT NULL,
    location VARCHAR(120) NOT NULL DEFAULT 'Society Clubhouse',
    agenda TEXT NOT NULL,
    minutes TEXT,
    attendance TEXT,
    created_by INT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_meetings_creator
        FOREIGN KEY (created_by) REFERENCES members(member_id)
        ON DELETE SET NULL
);

-- 6. Notices Table
CREATE TABLE IF NOT EXISTS notices (
    notice_id INT AUTO_INCREMENT PRIMARY KEY,
    title VARCHAR(150) NOT NULL,
    content TEXT NOT NULL,
    `date` DATE NOT NULL,
    is_important BOOLEAN NOT NULL DEFAULT FALSE,
    posted_by INT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_notices_poster
        FOREIGN KEY (posted_by) REFERENCES members(member_id)
        ON DELETE SET NULL
);

-- 7. Expenses Table
CREATE TABLE IF NOT EXISTS expenses (
    expense_id INT AUTO_INCREMENT PRIMARY KEY,
    title VARCHAR(150) NOT NULL,
    amount DECIMAL(10, 2) NOT NULL,
    `date` DATE NOT NULL,
    category ENUM('Maintenance', 'Utilities', 'Staff Salary', 'Security', 'Repairs', 'Events', 'Other') NOT NULL DEFAULT 'Maintenance',
    notes TEXT,
    recorded_by INT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_expenses_recorder
        FOREIGN KEY (recorded_by) REFERENCES members(member_id)
        ON DELETE SET NULL
);
