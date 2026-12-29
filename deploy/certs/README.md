# deploy/certs —— 证书挂载点（内容不入版本库）

`docker-compose.yml` 把本目录只读挂到前端容器的 `/etc/nginx/tls`。
容器启动时会判断：**同时存在 `fullchain.pem` 和 `privkey.pem` 就用 HTTPS 模式，否则退回 HTTP 模式**，
所以这里放不放证书，就是"内网演示"和"公网服务"的开关，不需要改任何配置文件。

## 需要的文件

| 文件 | 内容 | 权限 |
| --- | --- | --- |
| `fullchain.pem` | 服务器证书 + 中间证书拼成的完整链 | `644` |
| `privkey.pem` | 与证书匹配的私钥 | **`600`，属主为部署账号** |
| `acme-challenge/` | certbot webroot 续期的校验目录（容器同样挂载） | `755` |

`.gitignore` 已排除本目录下的所有证书与私钥，只有本说明和 `acme-challenge/.gitkeep` 入库。
**私钥一旦出现在 `git status` 或提交里，必须在 CA 侧吊销重签**，删文件不算撤销。

## 两种来源

1. **公网正式证书（推荐）**：用 certbot 按 webroot 签发，校验目录已经挂好，命令见 `deploy/生产上线清单.md` 第 3 节。
2. **内网自签证书**：只为让浏览器走上 TLS、能真实验收跳转与安全头，浏览器会提示"不受信任"，属预期。
   ```sh
   openssl req -x509 -newkey rsa:2048 -sha256 -nodes -days 825 \
     -keyout deploy/certs/privkey.pem -out deploy/certs/fullchain.pem \
     -subj "/CN=uav.internal.local" \
     -addext "subjectAltName=DNS:uav.internal.local,IP:127.0.0.1"
   ```
   自签证书**不能**开 HSTS（浏览器会直接锁死），清单里那行 `Strict-Transport-Security` 保持注释。

## 换证书后

```sh
docker compose exec frontend nginx -t     # 先验证配置
docker compose restart frontend           # 再重载，不用重建镜像
```

判断是否生效：`curl -sI http://<服务器>/ | grep -i '^location'` 应返回 301 到 https；
`curl -skI https://<服务器>/ | grep -i 'strict-transport\|x-content-type-options'` 应看到安全头。
