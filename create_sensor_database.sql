-- Sensor Database Setup Script
-- Run this in MySQL to create the database and table

-- Drop database if it exists and create new one
DROP DATABASE IF EXISTS Sensor_DB;
CREATE DATABASE Sensor_DB;
USE Sensor_DB;

-- Create the EnvironmentalData table with processed column names
CREATE TABLE EnvironmentalData (
    id INT AUTO_INCREMENT PRIMARY KEY,
    Location VARCHAR(100) DEFAULT NULL,
    Noise_Level DECIMAL(5,2) DEFAULT NULL,
    Carbon_Dioxide DECIMAL(8,2) DEFAULT NULL,
    humidity DECIMAL(5,2) DEFAULT NULL,
    temperature DECIMAL(5,2) DEFAULT NULL,
    Air_Quality_Index INT DEFAULT NULL,
    pm25 DECIMAL(8,2) DEFAULT NULL,
    pm1 DECIMAL(8,2) DEFAULT NULL,
    pm10 DECIMAL(8,2) DEFAULT NULL,
    Carbon_Monoxide DECIMAL(8,2) DEFAULT NULL,
    timestamp VARCHAR(100) DEFAULT NULL,
    date_Australia_Sydney VARCHAR(100) DEFAULT NULL,
    date_recorded TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Verify the setup
SELECT 'Database setup complete!' as status;
DESCRIBE EnvironmentalData; 