# Linux 服务器部署

从仓库根目录执行以下命令。服务器配置启动 `backend` 和 `web` 两个服务。Nginx 在 `10.249.47.119:8080` 验证验收账号、提供前端文件，并将 `/api/` 转发给后端。SQLite 数据保存在宿主机。服务器需要 Docker Compose v2（现网为 v2.6.0）、Bash 和 rsync。

## 现有验收服务器

现网运行目录为 `/data1/gjh/bachang-service/craas`，部署用户为 `gjh`。将仓库检出到同级的新目录，复用现网的数据、账号文件和模型配置。首次切换和以后更新均会重建服务容器，请在允许短暂中断时执行。

```bash
cd /data1/gjh/bachang-service
git clone https://github.com/LIshuaiDong333/yidong.git yidong
cd yidong
export CRAAS_RUNTIME_DIR=/data1/gjh/bachang-service/craas
bash deploy/server/deploy.sh
```

后续更新在同一检出目录执行 `git pull --ff-only`，再设置相同的 `CRAAS_RUNTIME_DIR` 并运行部署脚本。默认 Compose 项目名为 `gjh-craas`，与现网一致。部署脚本在切换服务前完成构建，先发布静态资源再更新页面入口。

## 服务器无法拉取 Node 镜像时

默认脚本用 `node:22-alpine` 和锁文件构建前端。也可以在安装了 Node.js 22 和 npm 的构建机上，对**同一提交**执行以下命令。

```bash
cd frontend
npm ci
npm run build
tar -czf ../frontend-dist.tgz -C dist .
```

将包传到服务器。在仓库根目录解压到本次发布的空目录，然后把该目录交给脚本。这个流程可用于当前仅安装 Node.js 10 的服务器。后端仍使用 Docker 构建，首次构建需要 Python 基础镜像及依赖，Web 服务需要 Nginx 镜像。

```bash
build_dir=$(mktemp -d)
tar -xzf /path/to/frontend-dist.tgz -C "$build_dir"
export CRAAS_RUNTIME_DIR=/data1/gjh/bachang-service/craas
bash deploy/server/deploy.sh --dist "$build_dir"
```

## 首次部署到空目录

以部署用户创建运行目录。默认运行目录为仓库根目录，也可将 `CRAAS_RUNTIME_DIR` 设为已有的专用目录。容器后端沿用现网 UID/GID `1025:1025`，该身份需要能写入 `data/` 并读取模型配置。Nginx 容器用户 UID 为 `101`，需要能读取单独挂载的账号文件。以下命令适用于当前 UID/GID 为 `1025:1025` 的部署用户。

```bash
export CRAAS_RUNTIME_DIR="$PWD"
install -d -m 700 "$CRAAS_RUNTIME_DIR/data" "$CRAAS_RUNTIME_DIR/private"
test -e "$CRAAS_RUNTIME_DIR/private/llm.local.json" || install -m 600 llm.local.example.json "$CRAAS_RUNTIME_DIR/private/llm.local.json"
# 按需编辑上面的模型配置。下面两条仅在首次创建验收账号时执行。
( set -e -o noclobber; umask 077; hash=$(openssl passwd -apr1); printf '%s:%s\n' '123' "$hash" > "$CRAAS_RUNTIME_DIR/private/reviewer.htpasswd" )
chmod 644 "$CRAAS_RUNTIME_DIR/private/reviewer.htpasswd"
```

OpenSSL 会交互式提示输入验收密码。其他服务器需设置 `CRAAS_BIND_IP` 为该机的接口地址，可用 `CRAAS_PORT` 修改默认端口 8080。准备好后按前述方式启动。

## 验收

```bash
docker compose -p gjh-craas -f deploy/server/compose.yaml ps
curl -s -o /dev/null -w '%{http_code}\n' http://10.249.47.119:8080/api/health
curl --fail --user 123 http://10.249.47.119:8080/api/health
```

预期后端状态为 `healthy`，匿名请求返回 `401`，输入正确密码后返回 `200`。打开同一地址的首页可验收界面。异机部署时请替换地址。
