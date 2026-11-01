-- UAV-ITS v2 初始化：建库 + 建专用账号（用 root 执行一次即可）
CREATE DATABASE IF NOT EXISTS uav_its
  CHARACTER SET utf8mb4
  COLLATE utf8mb4_0900_ai_ci;

CREATE USER IF NOT EXISTS 'uav_its'@'%' IDENTIFIED BY 'uavits_dev_2026';
CREATE USER IF NOT EXISTS 'uav_its'@'localhost' IDENTIFIED BY 'uavits_dev_2026';
GRANT ALL PRIVILEGES ON uav_its.* TO 'uav_its'@'%';
GRANT ALL PRIVILEGES ON uav_its.* TO 'uav_its'@'localhost';
FLUSH PRIVILEGES;

SHOW DATABASES LIKE 'uav_its';
