# Windows 门店运维

正式开账前请使用 [门店上线交接清单](go-live-checklist.md)。

## 访问和服务

门店终端连接店内网络后访问 [StockFlow](https://192.168.1.102)。首次使用时，将 `.runtime\stockflow-store\trust\StockFlow-LAN-Root.cer` 安装到终端的受信任根证书库。只分发这个公开证书，证书 SHA-256 为 `84616824015B3F67A6EF4B1A224C03FF026FDFD1EB61E63145267C5E9D20F9F7`。部署主机已安装该证书。迁移后的正式库继续使用原管理员账号。

| 任务 | 启动条件 | 服务地址 |
| --- | --- | --- |
| `StockFlow-LAN-MySQL` | Windows 启动 | `127.0.0.1:36928` |
| `StockFlow-LAN-API` | Windows 启动 | `127.0.0.1:38005` |
| `StockFlow-LAN-HTTPS` | Windows 启动 | `192.168.1.102:443` |
| `StockFlow-LAN-Backup` | 每日 03:00，按主机北京时间 | 备份到本机 |

四个任务使用 `LOCAL SERVICE`。HTTPS 仅监听门店网卡的 IPv4 地址，防火墙允许 `192.168.1.2` 至 `192.168.1.254` 访问 443，排除网关 `192.168.1.1`。保持路由器对 StockFlow 的端口映射关闭。当前地址由 DHCP 分配。如果重新分配了地址，需同步更新 Caddy、API 的 `origin` 和防火墙地址，并核对新地址的证书。

运行目录为 `.runtime\stockflow-store`。`web` 部署 Vite 构建结果，`backend` 部署 FastAPI 与迁移。`config\active-api.json` 指向正式库，`logs` 存放运行日志。`admin` 保存受限的运维配置和验收证据。安装了内网根证书的客户端可打开 [健康检查](https://192.168.1.102/api/v1/health)，确认 HTTPS、API 和 MySQL 连接。

恢复或重新部署后，应用账号除读取岗位表外，还需要 `roles.name` 的列级更新权限。账号编辑使用 MySQL 的 `SELECT ... FOR UPDATE` 锁定管理员岗位，以串行核验管理员账号变更。正式库使用以下授权。

```sql
GRANT UPDATE (name) ON stockflow.roles TO 'stockflow_runtime'@'localhost';
```

启用员工账号、商品分类和商品的删除功能时，应用账号需要以下表级权限。商品记录与未使用的库存余额在同一事务内删除。历史单据、库存流水和操作日志由外键保护。

```sql
GRANT DELETE ON stockflow.users TO 'stockflow_runtime'@'localhost';
GRANT DELETE ON stockflow.categories TO 'stockflow_runtime'@'localhost';
GRANT DELETE ON stockflow.products TO 'stockflow_runtime'@'localhost';
GRANT DELETE ON stockflow.inventory_balances TO 'stockflow_runtime'@'localhost';
```

## 每日备份

`backups` 中每次成功备份会生成一个 `.sql.gz.enc` 文件及对应的 `.sql.gz.json` 清单。快照由 MySQL 一致性读取得，压缩后以 AES-256-GCM 加密，清单记录 SHA-256 和一致性快照所在的时间窗口。`latest-status.json` 记录最近一次任务结果。任务开启错过后补跑。需检查最近一次成功备份的时间，尤其是主机曾关机或休眠的日期。

在管理员 PowerShell 中查看任务和状态。从项目根目录手动触发后，等任务状态回到 `Ready`，确认 `LastTaskResult` 为 `0` 且状态文件时间已更新。

```powershell
Get-ScheduledTaskInfo -TaskName StockFlow-LAN-Backup
Get-Content .runtime\stockflow-store\backups\latest-status.json
Start-ScheduledTask -TaskName StockFlow-LAN-Backup
```

备份和密钥目前都保存在本机。主机磁盘及备份同时损坏时，本次方案无法恢复。恢复时需要原备份密钥 `config\backup.key`，该密钥和备份目录均受本机文件权限保护。生产备份账号只有查询和视图读取权限，适用于当前无存储触发器的 StockFlow 表结构。

## 恢复演练

1. 启动使用独立数据目录的 MySQL 实例，绑定 `127.0.0.1`。用这个实例的管理员在其中新建空库，库名以 `stockflow_restore_` 开头。为该实例单独创建一个仅有运维人员可读取的 MySQL 客户端选项文件，填写 `[client]` 下的 `user` 和 `password`。
2. 确认目标端口和数据目录与正式服务不同。选择要恢复的备份清单。从项目根目录运行以下命令，其中 `$manifest`、`$mysql` 和 `$restoreLogin` 分别是所选清单、`mysql.exe` 与隔离实例客户端选项文件的路径。例子使用演练端口 `36929` 和目标库 `stockflow_restore_drill`。

   ```powershell
   .\backend\.venv\Scripts\python.exe .\deploy\windows\restore.py --manifest $manifest --key .\.runtime\stockflow-store\config\backup.key --mysql $mysql --login-file $restoreLogin --port 36929 --schema stockflow_restore_drill --scratch .\.runtime\stockflow-store\scratch
   ```

3. 记录所选快照时间和耗时。核查 Alembic 修订、采购与销售订单及关联单据、库存余额、流水、操作日志。用恢复库按原业务日期重新计算报表，与验收值核对。演练结束停止隔离实例，继续使用运行中的正式库。

脚本先核对密文摘要，验证目标库为空，再完成认证解密及导入。读入备份和导入 MySQL 所用的临时文件只写入受限的 `scratch`。如要从演练转为实际接管服务，使用应用、迁移、备份的独立账号重建数据权限，并在恢复的会话失效后重新登录。
