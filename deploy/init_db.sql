-- 仅供本机开发：建库 + 开发账号。生产部署请使用 deploy/up.ps1 生成随机口令。
CREATE DATABASE IF NOT EXISTS uav_its
  CHARACTER SET utf8mb4
  COLLATE utf8mb4_0900_ai_ci;

CREATE USER IF NOT EXISTS 'uav_its'@'%' IDENTIFIED BY 'uavits_dev_2026';
CREATE USER IF NOT EXISTS 'uav_its'@'localhost' IDENTIFIED BY 'uavits_dev_2026';
GRANT ALL PRIVILEGES ON uav_its.* TO 'uav_its'@'%';
GRANT ALL PRIVILEGES ON uav_its.* TO 'uav_its'@'localhost';
FLUSH PRIVILEGES;

SHOW DATABASES LIKE 'uav_its';
