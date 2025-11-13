# Smart Air and Noise Quality Monitoring System

A full-stack web application for collecting, processing, and visualizing environmental sensor data from multiple locations in the Braybrook area.

## Tech Stack
- **Backend:** Python Flask with Gunicorn
- **Frontend:** HTML/CSS/JavaScript with Plotly for visualizations
- **Database:** MySQL 8.4
- **Containerization:** Docker & Docker Compose
- **Deployment:** Azure/AWS compatible

## Quick Deployment


# Clone and deploy with one command
git clone https://github.com/Turgulu/SensorDashboard.git
cd SensorDashboard
docker compose up -d

# Access application at http://localhost:5000

Key Features
Data Management

    Automated Data Processing: Cleans raw sensor data, removes outliers using IQR method, and standardizes formats

    Flexible File Upload: Supports CSV/Excel files with intelligent column mapping

    Multi-location Support: Automatic location detection from filenames (Ashley St, Duke St, Vine St)

Dashboard Capabilities

    Interactive Visualizations: Real-time charts using Plotly with zoom, pan, and export functionality

    Dynamic Filtering: Filter data by location and time period

    Data Export: Download graphs as PNG for reporting

Admin System

    Secure Authentication: Admin panel with brute force protection

    Session Management: Secure login/logout functionality

    File Upload Interface: Drag-and-drop file upload with progress indicators

Project Structure
text

SensorDashboard/
├── app.py (Flask application)
├── docker-compose.yml (Multi-container orchestration)
├── MySQL/ (Database initialization)
├── templates/ (Frontend components)
└── static/ (CSS, JS, assets)

Default Access

    Application URL: http://localhost:5000

    Admin Credentials: username: admin, password: password123

Production Deployment

The system is cloud-ready with support for:

    Azure/AWS VM deployment

    Reverse proxy configuration (Nginx/Apache)

    Port customization (5000/8000)

    Database backup/restore procedures

Data Types Supported

    Noise Levels, PM2.5, PM10, Carbon Dioxide, Carbon Monoxide

    Temperature, Air Quality Index (AQI)

    Timestamp data with timezone support

This project demonstrates full-stack development, containerization, data processing, and production deployment skills suitable for environmental monitoring and IoT data visualization applications.
