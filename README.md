# QuickEnv

## Canonical full backup

The Syncthing module installs the versioned executor in
`services/syncthing/backup/host-backup` from this repository. It does not depend
on a sibling checkout or an image that can drift from GitHub. The reviewed
`server-config.example.json` is copied to `/etc/sub2api-online-backup.json` on a
new host and should be adjusted for that host before the first production run.

The executor discovers every Docker container and named volume. The reviewed
container list is still checked for accidental omissions, while
`include_unlisted_containers=true` captures newly added containers as well. It
exports every PostgreSQL database and Redis RDB, copies SQLite databases with a
consistent online snapshot, preserves non-database volume data, host
configurations (including Nginx, certificates, x-ui, 3x-sub, eshop and cron),
selected runtime files, and immutable image archives. The backup manifest
records any database raw-volume exclusions and the logical/RDB replacement used
for them. Service logs and maintenance-backup directories are retained.
Exclusions include conversation bodies, SQLite WAL/SHM sidecars, temporary
files, the backup destination and the degradation detector's generated
`artifacts/` files. Its full SQLite snapshot includes configuration and
detection history; it does not restore the files behind old artwork links.

The only schedule is the systemd timer at 03:00 Asia/Shanghai. Archives are
`vps-online-*.tar.zst`, with sidecar checksums, reports and shared `images/`
artifacts. Use the vendored `verify_backup.py` to validate an archive before
recovery. The legacy `.tar.gz` restoration instructions below apply only to old
backups.

> 一键部署 · 一键恢复 · 灵活扩展

云服务器环境快速部署与灾难恢复工具。通过模块化的服务定义和 Profile 机制，实现新服务器上的一键环境搭建，配合 Syncthing 自动备份，完成 **5 分钟从零恢复到生产状态** 的目标。

## 包含的服务

### 核心服务（full.conf）

| 服务 | 端口 | 运行方式 | 说明 |
|------|------|---------|------|
| Nginx | 80 | systemd | 反向代理 |
| 3x-ui | 54321 / 443 | systemd | 代理面板 + Hysteria2 |
| sub2api | 9000 | Docker (3容器) | 订阅转换服务 |
| cli-proxy-api | 8317 | Docker (host模式) | CLI 代理 API |
| Syncthing + 备份 | 8384 | Docker + systemd timer | 文件同步 + 定时全量备份 |

### 可选服务（需手动添加到 Profile）

| 服务 | 端口 | 运行方式 | 说明 |
|------|------|---------|------|
| eshop | 2000 | Docker (3容器) | Eshop 电商平台 (Dujiao-Next) |
| new-api | 3000 | Docker | API 管理平台 |

可选服务不会在 `full` 或 `minimal` Profile 中自动部署，需创建自定义 Profile ��手动添加。

## 快速开始

### 1. 全新部署

```bash
# 拉取代码
git clone https://github.com/你的用户名/QuickEnv.git ~/QuickEnv

# 全量部署（核心服务）
cd ~/QuickEnv && bash quickenv.sh deploy

# 或最小化部署
bash quickenv.sh deploy minimal
```

### 2. 灾难恢复（从备份恢复）

```bash
# 1. 上传备份文件到新服务器
scp E:\syncthing-windows-amd64-v2.0.16\server-backup\20260510_042735.tar.gz root@新服务器:~/

# 2. 一键部署 + 恢复
cd ~/QuickEnv && bash quickenv.sh restore full ~/20260510_030000.tar.gz
```

### 3. 查看状态

```bash
bash quickenv.sh status
```

## 自定义 Profile 部署

如果只需部署部分服务（例如只要备份功能，或加入 eshop 等可选服务），可创建自定义 Profile：

```bash
# 从模板创建
cp profiles/custom.conf.example profiles/custom.conf
```

编辑 `profiles/custom.conf`，按需选择服务：

```bash
SERVICES=(
    nginx
    3x-ui
    sub2api
    cli-proxy-api
    eshop          # 可选：电商平台
    syncthing      # 包含文件同步 + 自动备份
)
```

然后使用自定义 Profile 部署：

```bash
bash quickenv.sh deploy custom
```

### 只部署备份服务

如果服务器上的服务已经手动部署完毕，只需要 QuickEnv 的定时备份能力，可以创建一个仅包含备���相关服务的 Profile：

```bash
# 创建备份专用 Profile
cat > profiles/backup-only.conf << 'EOF'
# =============================================================================
# QuickEnv Profile: 仅备份
# 只部署 Syncthing（已内置定时备份），不涉及业务服务的安装
# 适用场景：服务已手动部署完毕，仅需自动备份 + 同步
# =============================================================================

SERVICES=(
    syncthing
)
EOF

# 部署
bash quickenv.sh deploy backup-only
```

由 `sub2api-online-backup.timer` 每天北京时间 03:00 触发备份，不随机延迟、不开机补跑。安装器会移除旧的 QuickEnv 备份 cron 项；迁移时不要再单独恢复该 cron 项。部署和验收不会触发整机备份。

> **注意**：请先按实际环境核对 `/etc/sub2api-online-backup.json`。必需服务缺失或异常时不会发布成功备份。

## 项目结构

```
QuickEnv/
├── quickenv.sh              # 主入口
├── config.env               # 全局配置（端口、目录等）
├── lib/
│   ├── common.sh            # 公共函数库
│   └── docker-setup.sh      # Docker 安装
├── services/                # 服务模块（每个子目录 = 一个服务）
│   ├── 3x-ui/service.sh
│   ├── new-api/service.sh + docker-compose.yml
│   ├── sub2api/service.sh + docker-compose.yml
│   ├── cli-proxy-api/service.sh + docker-compose.yml
│   ├── eshop/service.sh + docker-compose.yml + config.yml
│   ├── nginx/service.sh
│   └── syncthing/service.sh + backup/backup-all.sh
├── profiles/                # 部署配置
│   ├── full.conf            # 全量部署（核心服务）
│   ├── minimal.conf         # 最小化部署
│   └── custom.conf.example  # 自定义模板
└── syncthing_guide.md       # Syncthing 完整手册
```

## 扩展新服务

只需 3 步：

### 1. 创建服务目录

```bash
mkdir -p services/my-service
```

### 2. 编写 service.sh

```bash
#!/bin/bash
# services/my-service/service.sh

service_name()  { echo "my-service"; }
service_deps()  { echo ""; }  # 依赖的服务，空格分隔

service_install() {
    log_step "部署 my-service"
    # 你的安装逻辑...
    log_success "my-service 部署完成"
}

service_restore() {
    local restore_dir="$1"
    # 从 $restore_dir 恢复数据...
}

service_status() {
    # 检查服务状态，返回 0=正常 1=异常
    docker ps --format '{{.Names}}' | grep -q '^my-service$'
}

service_verify() {
    # 验证服务健康...
    wait_for_port 9999 10
}
```

### 3. 添加到 Profile

```bash
# 编辑 profiles/full.conf 或自定义 Profile，在 SERVICES 数组中添加：
SERVICES=(
    ...
    my-service
)
```

新服务如需特殊备份策略，请在 `services/syncthing/backup/host-backup/` 维护，避免另加定时任务。

## 备份与恢复架构

```
每天 03:00 (Asia/Shanghai, systemd timer)
        │
        ▼
  vps_backup.py ──→ ~/syncthing/backups/*.tar.zst + images/
        │                    │
        │               Syncthing P2P
        │                    │
        ▼                    ▼
   服务器本地             Windows 本地
               E:\syncthing-windows-amd64-v2.0.16\server-backup\
```

### 备份内容

| 服务 | 备份项 |
|------|--------|
| CLIProxyAPI | config.yaml、auths/ 目录、docker-compose.yml |
| sub2api | PostgreSQL 数据库导出、.env、data/ 目录、docker-compose.yml |
| eshop | PostgreSQL 数据库导出、config.yml、uploads/ 目录、docker-compose.yml |
| 3x-ui | x-ui.db (SQLite)、SSL 证书 |
| Nginx | nginx.conf、conf.d/ 目录 |

详细的 Syncthing 配置和操作指南，参见 [syncthing_guide.md](syncthing_guide.md)。

## 命令参考

| 命令 | 说明 |
|------|------|
| `quickenv.sh deploy [profile]` | 部署服务（默认 profile: full） |
| `quickenv.sh restore <profile> <backup.tar.gz>` | 部署 + 恢复数据 |
| `quickenv.sh status [profile]` | 查看服务运行状态 |
| `quickenv.sh verify [profile]` | 验证服务健康 |
| `quickenv.sh list` | 列出可用 profile 和服务 |

## 注意事项

- **敏感文件不入库**：`.env`、`config.yaml`（含 API Key）、`auths/` 等已在 `.gitignore` 中排除
- **恢复优先于部署**：`restore` 命令先全新部署，再从备份覆盖配置和数据；无备份的服务保持全新部署状态
- **sub2api 的 docker-compose.yml**：模板仅供参考，建议优先使用备份中恢复的原始版本
- **3x-ui 安装**：自动应答模式安装（IP自签证书 + 端口 54321），安装时的随机账号密码为临时值，restore 时会被 x-ui.db 覆盖
- **Syncthing 配对**：部署后需手动在 Web UI 中配对 Windows 设备
- **eshop 首次��署**：`service_install` 会自动生成安全密钥替换 config.yml 模板中的默认值。默认管理员账号 `admin`，密码 `fjm18762378220`。默认访问域名 `eshop.fjmooo.cn`，且默认不开启 HTTPS。
- **备份检查**：必需服务的健康检查和文件校验失败时不发布成功备份，保留已有恢复点
