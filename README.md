# StockFlow

StockFlow 是供单门店在局域网使用的进销存与经营分析平台。当前版本提供采购与销售、库存、岗位待办、库存预警、统一订单查询、经营分析和操作日志。

## 项目效果图

截图来自项目验收环境，使用演示和验收数据。

### 经营总览

按日期查看净销售额、净采购额、净销量和低库存预警，图表展示每日销售与采购趋势。

![桌面端经营总览，显示日期筛选、经营指标和净金额趋势图](docs/screenshots/dashboard.png)

### 采购单详情

在同一张单据上查看订购量、实收量、关闭余量和分批入库记录。

![采购单详情，显示订购明细和两批入库记录](docs/screenshots/purchase-order.png)

### 销售单详情

查看商品预留和发货进度，并追踪分批出库、退货与差额更正。

![销售单详情，显示订单明细、分批出库和退货更正记录](docs/screenshots/sales-order.png)

### 库存余额

按商品查询实物库存、已预留和可售数量，并从结果进入库存流水。

![库存余额页面，显示商品筛选、库存数量和流水入口](docs/screenshots/inventory-balances.png)

### 商品分类

在商品分类列表中编辑分类名称和启用状态。

![商品分类页面和分类编辑弹窗](docs/screenshots/product-category-edit.png)

### 移动端界面

手机端工作台以双列卡片展示经营指标，销售单详情按区块展示订单与出库记录。

![移动端经营总览，显示日期筛选和双列经营指标卡片](docs/screenshots/dashboard-mobile.png)

![移动端销售单详情，显示商品明细、分批出库和退货更正](docs/screenshots/sales-order-mobile.png)

## 本地运行

准备 Python 3.11 或更新版本、Node.js 22 和 MySQL 8.0 或更新版本。以下命令用于 Windows PowerShell，从项目根目录开始。

1. 在 MySQL 中创建空库和专用账号。示例使用本机连接，密码请换成独立强密码。

   ```sql
   CREATE DATABASE stockflow CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci;
   CREATE USER 'stockflow'@'localhost' IDENTIFIED BY 'replace-with-a-strong-password';
   GRANT ALL ON stockflow.* TO 'stockflow'@'localhost';
   ```

2. 安装后端依赖，复制配置，并修改 `DATABASE_URL`。连接字符串中的密码特殊字符应使用 URL 编码。

   ```powershell
   Set-Location backend
   python -m venv .venv
   .\.venv\Scripts\python.exe -m pip install -r requirements.txt
   Copy-Item .env.example .env
   ```

3. 执行迁移并交互创建首个管理员，再启动 API。新员工通过「用户与角色」创建。

   ```powershell
   .\.venv\Scripts\python.exe -m alembic upgrade head
   .\.venv\Scripts\python.exe -m app.bootstrap --username admin
   .\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
   ```

4. 另开终端，从项目根目录运行前端。

   ```powershell
   Set-Location frontend
   npm.cmd ci
   npm.cmd run dev
   ```

在浏览器打开 [http://localhost:5173](http://localhost:5173)。Vite 会将 `/api` 转发到本机 FastAPI。准备门店部署时，用门店 HTTPS 地址替换 `APP_ORIGIN`，启用 `COOKIE_SECURE=true`，并为应用运行、迁移和备份分别配置所需的数据库权限。

## 当前岗位权限

| 岗位 | 可执行操作 |
| --- | --- |
| 管理员 | 管理员工、分类、商品和供应商，办理采购、销售和库存操作，查看经营分析与操作日志 |
| 采购 | 浏览商品、分类和库存，维护供应商，创建、确认采购单和关闭余量 |
| 销售 | 浏览商品、分类和库存，创建销售单、确认预留和关闭未发余量 |
| 仓库 | 浏览采购单和销售单，办理实际收发、采购及销售退货、收发更正、库存调整和期初录入 |

员工可拥有多个固定角色，由主要岗位决定登录后的工作台。期初库存按商品的基础单位整批入账。每个商品可录入一次期初，提交后可通过库存流水查询入账单据和操作人。

## 阶段 1 验收

验收用例会创建商品、员工和入账单据，请使用隔离的 MySQL 测试库和本机 API。将 `STOCKFLOW_TEST_USERNAME` 和 `STOCKFLOW_TEST_PASSWORD` 设置为测试管理员的凭据。测试默认访问 `http://127.0.0.1:8000/api/v1`，来源为 `http://localhost:5173`，可分别用 `STOCKFLOW_TEST_API` 和 `STOCKFLOW_TEST_ORIGIN` 覆盖。

```powershell
.\backend\.venv\Scripts\python.exe backend\tests\stage1_acceptance.py
```

用例覆盖登录、越权拦截、停用会话失效、商品分页、供应商权限、期初回滚与防重、并发入账，以及余额、流水和审计的核对。前端通过 `npm.cmd run build` 做类型检查和生产构建。

## 阶段 2 采购与库存

已有阶段 1 数据库可以通过 `alembic upgrade head` 升级到修订 `0002`。迁移保留原库存余额、期初单据和流水。

- 采购单以包装单位订购。每行保存当时的换算和单价，收货可按采购包装或基础单位登记。
- 确认采购单后按实际到货分批入库。关闭余量后仍可查原订、实收和已关闭数量。
- 采购退货和收货差额更正关联原入库。退货扣减库存并登记已退量。更正保留原明细，按差额调整实收和库存，统计日期归属原入库日期。已关闭订单更正后仍为已关闭，当前关闭数量随实际收货重新计算，原关闭操作及数量留在日志中。
- 盘盈、盘亏和报损用库存调整单处理。调整会影响已预留数量时，先保存为待处理。解决冲突后，由授权人员继续入账或填写原因取消。

阶段 2 使用同一套测试账号变量和本机 API。指定指向同一隔离测试库的 `DATABASE_URL` 后，用例还会临时设置测试商品的预留量，以验证盘亏待处理和恢复入账。

```powershell
.\backend\.venv\Scripts\python.exe backend\tests\stage2_acceptance.py
```

验收场景从订购 5 箱、每箱 20 瓶开始，两次入库共 60 瓶后关闭 40 瓶余量。随后验证退回 8 瓶、收货更正减 2 瓶及盘亏减 3 瓶，最终库存 47 瓶。用例同时覆盖采购权限、超收超退、防重、并发、金额舍入和多明细回滚。

## 阶段 3 销售与履约

已有阶段 2 数据库可以在后端执行 `alembic upgrade head` 升级至修订 `0003`。迁移保留旧采购单据、库存余额和流水。

- 销售按商品基础单位填写数量和单价。客户名称可选，留空按散客显示。确认时一次预留整单。任一商品缺货或有待处理的库存差异时，订单保留为草稿。
- 每批出库扣减对应的实物库存和本单预留。关闭余量释放尚未发出的预留，保留关单原因及经手记录。
- 退货关联原出库明细，退货数量累计校验。可再次销售的数量回库，坏品只在退货单中记录数量和原因，由门店线下处理。
- 出库更正保留原始出库，只新增实际发出量的差额，金额归属原出库日期。更正可能恢复开放订单的待发和预留。对于已关闭的订单，更正后的余量计入关闭数量。
- 库存流水同时展示实物变化、预留变化及各自变动后的余额。订单确认、关闭、出库、退货和更正均有对应的审计记录。

阶段 3 验收使用本机运行的 API、隔离的真实 MySQL 库和测试管理员账号变量。用例创建独立商品和订单，并使用不同会话并发执行请求。

```powershell
.\backend\.venv\Scripts\python.exe backend\tests\stage3_acceptance.py
```

验收覆盖库存 10 瓶时 8 瓶和 6 瓶订单并发确认、整单缺货回滚、同键重复出库、关单与出库竞争、累计退货上限、完结出库更正和库存差异待处理。每个涉及库存的场景都可核对实物、预留、订单和流水。

## 阶段 4 岗位工作台与经营分析

通过 `alembic upgrade head` 升级至修订 `0004`，为业务日期和待处理调整查询添加索引。前端 `npm.cmd ci` 会安装锁文件中的 ECharts。

| 默认首页 | 优先内容 |
| --- | --- |
| 管理员 | 经营总览、低库存商品数和待办 |
| 采购 | 待收货采购单 |
| 销售 | 待确认销售单和待发货订单 |
| 仓库 | 待收货、待发货和待处理的库存差异 |

- **经营分析** · 默认查询最近 7 天，可以改选日期。净销量为实发数量减销售退货数量。净销售额为出库金额减销售退货金额，净采购额为入库金额减采购退货金额。分批收发和退货计入各自业务日期，差额更正计入原收发日期。图表、逐日数据和单据明细读取同一次数据库快照。分类构成使用商品当前分类和更正后的实发数量。
- **库存预警** · 仅显示已启用且设有阈值的商品。可售量等于实物量减预留量，达到或低于阈值时进入预警。
- **订单查询** · 按类型、单号、供应商或客户、状态和下单日期分页查询。服务端按岗位限制可见的订单类型，经营分析仅管理员角色可访问。

阶段 4 验收使用本机 API、隔离的真实 MySQL 和测试管理员账号变量。

```powershell
.\backend\.venv\Scripts\python.exe backend\tests\stage4_acceptance.py
```

跨日用例覆盖两批入库、两批出库、隔日采购和销售退货，以及随后补录的收发差额更正。验收把逐日数据与分页明细逐笔对齐，并验证四类岗位、查询权限、零库存阈值与空日期区间。

## 阶段 5 门店部署

正式入口为 [StockFlow 内网 HTTPS](https://192.168.1.102)。本机启动 Windows 后由计划任务运行 MySQL、FastAPI 和 HTTPS 网关。门店终端需要信任为该站点签发证书的内网 CA。每日 03:00 生成加密的本机 MySQL 快照。

入口、证书、任务和恢复步骤见 [Windows 门店运维](deploy/windows/README.md)。试运行和实际恢复耗时见 [阶段 5 验收记录](deploy/windows/stage5-acceptance.md)。
