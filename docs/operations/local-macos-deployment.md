# BK-Lite 本机（macOS）部署与运维说明

本文记录 2026-12-09 在 `fadewalk` 的 Mac mini 上把 BK-Lite 跑起来所安装的组件、启动方式、
停止方式与清理方式。所有路径、账号、端口均以本机实际状态为准。

## 1. 访问与账号

| 项目 | 值 |
| --- | --- |
| 前端地址（本机） | http://localhost:3000/auth/signin |
| 前端地址（Tailscale） | http://fadewalk-mac-mini.tail213aa5.ts.net:3000/auth/signin |
| 前端地址（Tailscale IP） | http://100.115.56.7:3000/auth/signin |
| 移动端预览（本机） | http://localhost:3001/login |
| 移动端预览（Tailscale） | http://fadewalk-mac-mini.tail213aa5.ts.net:3001/login |
| 后端 API | http://127.0.0.1:8011 |
| 账号 / 密码 | `admin` / `password` |
| 域（domain） | `domain.com` |
| 代码目录 | `/Users/fadewalk/Documents/code/bk-lite` |

> 登录请优先用 MagicDNS 名（`*.ts.net`），不要用 IP：NextAuth 的回调基址配的是域名，
> 用 IP 登录会被重定向到域名，客户端解析不到 MagicDNS 时会停在空白页。

## 2. 组件清单

| 组件 | 端口 | 是否本次新装 | 启动方式 | 数据/日志 |
| --- | --- | --- | --- | --- |
| PostgreSQL 17 | 5432 | 否（原有 brew 服务） | `brew services` | 库 `bklite_demo`，用户 `fadewalk` |
| Redis | 6379 | 否（原有 brew 服务） | `brew services` | 密码 `1234`，库号 1/2/0 |
| NATS 2.15.3 | 4222 / 8222 | 是（brew） | `nats-server -js -sd ~/bklite-data/nats` | `~/bklite-data/nats`，日志 `~/Library/Logs/bklite/nats.log` |
| Silo（MinIO 兼容对象存储） | 9000 / 9001 | 是（二进制） | `silo server ~/bklite-data/silo --address :9000 --console-address :9001` | `~/bklite-data/silo`，日志 `~/Library/Logs/bklite/silo.log` |
| Neo4j 2026.10.2（CMDB 图库） | 7474 / 7687 | 是（手动解包） | `$JAVA_HOME/bin/neo4j console` | `/opt/homebrew/var/neo4j`，日志 `~/Library/Logs/bklite/neo4j.log` |
| Server API（uvicorn） | 8011 | — | `cd server && uv run uvicorn asgi:application --host 0.0.0.0 --port 8011` | 日志 `~/Library/Logs/bklite/server.log` |
| Celery Worker | — | — | `make celery` | 日志 `~/Library/Logs/bklite/celery.log` |
| Celery Beat | — | — | `make celery-beat` | 日志 `~/Library/Logs/bklite/celery-beat.log` |
| NATS Listener | — | — | `make start-nats` | 日志 `~/Library/Logs/bklite/nats-listener.log` |
| Web（Next.js dev） | 3000 | — | `cd web && pnpm dev` | 日志 `~/Library/Logs/bklite/web.log` |
| Mobile 预览（Next.js dev） | 3001 | — | `cd mobile && pnpm dev` | 日志 `~/Library/Logs/bklite/mobile.log` |

组件凭据：

- Silo：`minioadmin` / `minioadmin`（与 `server/.env` 的 `MINIO_ACCESS_KEY/SECRET_KEY` 一致）
- Neo4j：`neo4j` / `bklite123`

## 3. 启停脚本

脚本在 `deploy/local-macos/`：

```bash
cd /Users/fadewalk/Documents/code/bk-lite

./deploy/local-macos/status.sh        # 查看所有端口/进程状态
./deploy/local-macos/start.sh         # 幂等启动全部组件（已在运行会跳过）
./deploy/local-macos/stop.sh          # 只停 bk-lite 应用进程
./deploy/local-macos/stop.sh --all     # 连同 NATS / Silo / Neo4j 一起停
```

PostgreSQL 和 Redis 是本机原有常驻服务，脚本刻意不碰。

> 本机没有配置 launchd 开机自启；机器重启后执行一次 `start.sh` 即可恢复。
> `silo` 和 `neo4j` 的启动路径写死在 `start.sh` 顶部变量里，换版本时改 `NEO4J_HOME` 即可。

## 3.1 Tailscale 远程访问

本机 Tailscale 信息：

| 项目 | 值 |
| --- | --- |
| Tailnet IP | `100.115.56.7` |
| MagicDNS 名 | `fadewalk-mac-mini.tail213aa5.ts.net` |
| 系统防火墙 | 已关闭（State = 0），无需额外放行 |

为支持从其他设备（手机 / Windows）访问 3000 与 3001，改了三处：

1. `web/next.config.mjs` 的 `allowedDevOrigins`，追加 `100.115.56.7`、
   `fadewalk-mac-mini`、`fadewalk-mac-mini.tail213aa5.ts.net`、`*.tail213aa5.ts.net`。
   Next 开发服务器默认会拦截跨源 HMR/字体资源，不加会把页面卡在加载动画。
2. `web/.env.local` 的 `NEXTAUTH_URL` 改为 `http://fadewalk-mac-mini.tail213aa5.ts.net:3000`。
   NextAuth v4 用它拼登录回调和重定向地址，保持 `localhost` 会导致远程登录后跳回本机地址。
3. `mobile/next.config.ts` 的 `allowedDevOrigins`，加入同样的四个 Tailscale 主机名。
   mobile 开发态不设 `NEXTAUTH_URL`：它的 `/api/auth/*` 通过 rewrite 反代到 3000，
   浏览器侧 cookie 落在 3001 这个源上，所以在手机上用 3001 登录不会跳回 3000。

改完需重启前端：

```bash
PIDS=$(lsof -nP -tiTCP:3000 -sTCP:LISTEN); [ -n "$PIDS" ] && kill -9 $PIDS
cd /Users/fadewalk/Documents/code/bk-lite/web && nohup pnpm dev > ~/Library/Logs/bklite/web.log 2>&1 &

PIDS=$(lsof -nP -tiTCP:3001 -sTCP:LISTEN); [ -n "$PIDS" ] && kill -9 $PIDS
cd /Users/fadewalk/Documents/code/bk-lite/mobile && nohup pnpm dev > ~/Library/Logs/bklite/mobile.log 2>&1 &
```

手机 / 其他设备上确认 Tailscale 已登录同一账号，然后访问：

```
PC:     http://fadewalk-mac-mini.tail213aa5.ts.net:3000/auth/signin
手机:   http://fadewalk-mac-mini.tail213aa5.ts.net:3001/login
```

验证命令（本机执行）：

```bash
curl -s -o /dev/null -w "%{http_code}\n" http://100.115.56.7:3000/auth/signin
curl -s -o /dev/null -w "%{http_code}\n" http://fadewalk-mac-mini.tail213aa5.ts.net:3000/auth/signin
curl -s -o /dev/null -w "%{http_code}\n" http://fadewalk-mac-mini.tail213aa5.ts.net:3001/login
```

要改回只允许本机访问：把 `NEXTAUTH_URL` 还原成 `http://localhost:3000`，
`web/next.config.mjs` 的 `allowedDevOrigins` 恢复为 `['bklite.weops.com', '127.0.0.1', 'localhost']`，
删掉 `mobile/next.config.ts` 里的 `allowedDevOrigins`，再重启两个前端即可。

## 4. 手动启动（等价命令）

基础设施：

```bash
export PATH="/opt/homebrew/bin:$HOME/.local/bin:$PATH"

# NATS（JetStream 持久化到 ~/bklite-data/nats）
nohup nats-server -js -sd ~/bklite-data/nats -p 4222 -m 8222 > ~/Library/Logs/bklite/nats.log 2>&1 &

# Silo 对象存储
MINIO_ROOT_USER=minioadmin MINIO_ROOT_PASSWORD=minioadmin \
  nohup silo server ~/bklite-data/silo --address :9000 --console-address :9001 \
  > ~/Library/Logs/bklite/silo.log 2>&1 &

# Neo4j（必须带 JAVA_HOME）
export JAVA_HOME=/opt/homebrew/opt/openjdk@21
nohup /opt/homebrew/Cellar/neo4j/2026.10.2/bin/neo4j console > ~/Library/Logs/bklite/neo4j.log 2>&1 &
```

应用：

```bash
cd /Users/fadewalk/Documents/code/bk-lite/server
nohup uv run uvicorn asgi:application --host 0.0.0.0 --port 8011 --workers 1 > ~/Library/Logs/bklite/server.log 2>&1 &
nohup uv run celery -A apps.core.celery worker --loglevel=info --pool threads > ~/Library/Logs/bklite/celery.log 2>&1 &
nohup uv run celery -A apps.core.celery beat --loglevel=info --scheduler django_celery_beat.schedulers:DatabaseScheduler > ~/Library/Logs/bklite/celery-beat.log 2>&1 &
nohup uv run python manage.py nats_listener > ~/Library/Logs/bklite/nats-listener.log 2>&1 &

cd /Users/fadewalk/Documents/code/bk-lite/web
nohup pnpm dev > ~/Library/Logs/bklite/web.log 2>&1 &

cd /Users/fadewalk/Documents/code/bk-lite/mobile
nohup pnpm dev > ~/Library/Logs/bklite/mobile.log 2>&1 &
```

mobile 开发态默认把 `/api/proxy/*` 反代到 `127.0.0.1:8011`、`/api/auth/*` 与 `/assets/*`
反代到 `127.0.0.1:3000`，因此它依赖 Web(3000) 与 API(8011) 先起来；
要换目标服务器可在启动前设 `BK_SERVER_DEV_URL` / `BK_WEB_DEV_URL`。

## 5. 本次对仓库做的改动

1. `server/.env` 增补（原文件只有 DB/MinIO/默认 Celery 配置）：
   - `CELERY_BROKER_URL` / `CELERY_RESULT_BACKEND` 补上 Redis 密码 `1234`
   - 新增 `REDIS_CACHE_URL`（默认走 locmem，配置后走 Redis）
   - 新增 `NATS_SERVERS` / `NATS_NAMESPACE`
   - 新增 `NEO4J_URI` / `NEO4J_USER` / `NEO4J_PASSWORD`
2. 数据库初始化：`migrate`（76 个迁移）、`createcachetable django_cache`、
   `batch_init`（CMDB 252 个模型、内置巡检流程、菜单等）、`initialize_buckets`（17 个 bucket）。
3. 环境层面：`brew tap pgsty/infra`、`brew install nats-server`、`brew install openjdk@21`、
   手动解包 Neo4j bottle、把 `silo` 放到 `~/.local/bin`、用 corepack 生成 `/opt/homebrew/bin/pnpm`。
4. `web/next.config.mjs`、`mobile/next.config.ts` 的 `allowedDevOrigins` 加 Tailscale 主机名（见 3.1）。
5. `mobile/` 首次安装依赖（`pnpm install`，生成 `mobile/node_modules`）。
6. 新增本目录脚本与本文档。

## 6. 停止与清理

### 6.1 只停服务（保留数据，下次可直接再起）

```bash
./deploy/local-macos/stop.sh --all
```

### 6.2 清数据，保留程序

```bash
./deploy/local-macos/stop.sh --all
rm -rf ~/bklite-data            # NATS JetStream + Silo 对象数据
rm -rf ~/Library/Logs/bklite    # 所有日志
rm -rf mobile/.next             # mobile 编译缓存（在仓库内）
dropdb -h 127.0.0.1 -U fadewalk bklite_demo   # 删库后需重新 migrate + batch_init
```

### 6.3 彻底卸载本次新装的东西

```bash
./deploy/local-macos/stop.sh --all

# NATS
brew uninstall nats-server

# Neo4j（手动解包安装，brew 不托管，只能删目录）+ 依赖的 JDK
rm -rf /opt/homebrew/Cellar/neo4j /opt/homebrew/var/neo4j /opt/homebrew/var/log/neo4j
brew uninstall openjdk@21

# Silo 二进制
rm -f ~/.local/bin/silo

# pnpm shim（若还需要 pnpm 可保留）
rm -f /opt/homebrew/bin/pnpm

# 本次添加的 brew tap
brew untap pgsty/infra
brew untap minio/stable

# mobile 依赖与编译缓存（不属于系统安装，可随时重装）
rm -rf /Users/fadewalk/Documents/code/bk-lite/mobile/node_modules /Users/fadewalk/Documents/code/bk-lite/mobile/.next

# 数据与日志
rm -rf ~/bklite-data ~/Library/Logs/bklite

# 数据库
dropdb -h 127.0.0.1 -U fadewalk bklite_demo
```

代码侧回滚：

```bash
cd /Users/fadewalk/Documents/code/bk-lite
git checkout -- server/.env          # 还原环境变量（会丢掉上面的新增项）
git checkout -- web/next.config.mjs mobile/next.config.ts   # 还原 Tailscale 白名单
```

> PostgreSQL 17、Redis、MySQL 等是这台机器原有服务，不属于本次安装，**不要**按上面的清单删除。

## 7. 常见问题

- **`make dev` 起不来 / 8011 被占用**：`./deploy/local-macos/status.sh` 看占用，先 `stop.sh` 再 `start.sh`。
- **CMDB 报 `URI scheme b'' is not supported`**：Neo4j 没启动或 `server/.env` 缺 `NEO4J_URI`。
- **NATS 重启后 Listener 报 `socket.send() raised exception`**：Listener 需重启一次（`stop.sh` 后 `start.sh`）。
- **对象存储上传失败**：确认 Silo 在 9000 端口、`MINIO_*` 与 Silo 启动参数一致。
- **Web 首次打开很慢 / 一直转圈**：当前是 `next dev --turbopack` 开发模式，首次编译页面需要几秒到几十秒；
  另外请用 `http://localhost:3000` 访问，不要用 `127.0.0.1:3000`——Next 开发服务器默认拦截跨源
  HMR/字体资源，会表现为页面卡在加载动画。
- **手机打开 3001 白屏 / 一直转圈**：确认 `mobile` 已 `pnpm install`、3000 与 8011 都在跑；
  mobile 的登录与静态资源都经 3000 反代，3000 挂了它也会失败。
- **3001 登录后仍停在登录页**：清掉该站点 cookie 再试；mobile 的 next-auth 会话 cookie
  属于 3001 这个源，和 3000 的不共用。
- **Node 版本告警**：`package.json` 要求 `>=24.22.1`，本机是 24.18.0，只告警不影响运行；
  要消掉告警可 `brew install node@24` 升级或 `nvm install 24.22.1`。

## 8. 与正式部署的差异

- Web 跑的是开发服务器（3000），未做 production build；正式部署应 `pnpm build && pnpm start`。
- Mobile 同样只跑开发服务器（3001），是浏览器预览；正式形态是 `pnpm build:h5` 出静态包挂到
  `{域名}/mobile/h5`（同源 `/api/proxy`、`/api/auth`），或用 `pnpm build:android` / `package:tauri`
  出 APK / 桌面安装包，需要 Rust 与 Android SDK 工具链。
- Neo4j 为手动解包的 brew bottle，不受 `brew services` 管理，升级需重新下载替换目录。
- Silo 是 MinIO 的兼容分支（pgsty），接口与 SDK 兼容，控制台在 9001。
- 没有配置 TLS、没有接外部 NATS 集群、没有开机自启，适合本机开发验证。

## 9. 当前状态与后续事项（2026-12-10）

已完成：

- PC 端 3000 + API 8011 + Celery/Beat + NATS/Listener + Silo + Neo4j + PG/Redis 全量运行。
- 移动端 3001 已部署（`mobile/node_modules` 已安装），Tailscale 可访问并完成登录验证。
- 启停/状态脚本与本文档就绪。
- 「运维规划」标签缺陷已修复：上游 PR `TencentBlueKing/bk-lite#7345`（OPEN）；修复分支
  `fix/mobile-ops-plan-tag`（`c511df20f9`），`dev` 已 cherry-pick（`9ebfd570ce`），两者 patch-id 一致。
  上游若原样合并，master 同步回 dev 可自动合并；若上游改了实现，则以 upstream 为准手动解冲突。

待办（归档后仍需跟进）：

1. PR #7345 等待上游 review。要改实现就在 `fix/mobile-ops-plan-tag` 上改并 force push，
   定稿后再 cherry-pick 到 `dev`；上游合并后按 `master` → `dev` 顺序同步。
2. 移动端工作台仍为空：3 个内置机器人（Kubernetes 助手、Postgres DB 助手、Web 应用巡检助手）
   都是离线，流程里没有「移动端」入口节点，`bot_mgmt_chatapplication` 为 0 条。
   需要在 OpsPilot Studio 给机器人加「移动端」节点并「保存并发布」。
3. 机器重启后手动执行 `./deploy/local-macos/start.sh`，没有配置 launchd 自启。

注意：

- `web/next.config.mjs`、`mobile/next.config.ts` 的 Tailscale 白名单是**未提交**的本地改动，
  不要 `git reset --hard`；重建环境时按 3.1 重新添加。
- `server/.env` 是本地配置（不在版本库），换机器或重置后按第 5 节恢复。

归档说明：本会话归档不影响本机服务与仓库；后续接手先读本文档，再跑一次 `status.sh` 确认状态。

