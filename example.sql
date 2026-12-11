SET NAMES utf8mb4;
SET FOREIGN_KEY_CHECKS = 0;

-- ----------------------------
-- Table structure for alembic_version
-- ----------------------------
DROP TABLE IF EXISTS `alembic_version`;
CREATE TABLE `alembic_version`  (
  `version_num` varchar(32) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL,
  PRIMARY KEY (`version_num`) USING BTREE
) ENGINE = InnoDB CHARACTER SET = utf8mb4 COLLATE = utf8mb4_0900_ai_ci ROW_FORMAT = Dynamic;

-- ----------------------------
-- Table structure for audit_logs
-- ----------------------------
DROP TABLE IF EXISTS `audit_logs`;
CREATE TABLE `audit_logs`  (
  `id` bigint NOT NULL AUTO_INCREMENT,
  `actor_id` bigint NULL DEFAULT NULL,
  `action` varchar(48) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `target_type` varchar(32) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `target_id` bigint NULL DEFAULT NULL,
  `result` varchar(16) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `details` json NOT NULL,
  `created_at` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`) USING BTREE,
  INDEX `ix_audit_logs_action_time`(`action` ASC, `created_at` ASC) USING BTREE,
  INDEX `ix_audit_logs_actor_id`(`actor_id` ASC) USING BTREE,
  CONSTRAINT `fk_audit_logs_actor_id_users` FOREIGN KEY (`actor_id`) REFERENCES `users` (`id`) ON DELETE RESTRICT ON UPDATE RESTRICT
) ENGINE = InnoDB CHARACTER SET = utf8mb4 COLLATE = utf8mb4_0900_ai_ci ROW_FORMAT = Dynamic;

-- ----------------------------
-- Table structure for categories
-- ----------------------------
DROP TABLE IF EXISTS `categories`;
CREATE TABLE `categories`  (
  `id` bigint NOT NULL AUTO_INCREMENT,
  `name` varchar(80) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `active` tinyint(1) NOT NULL,
  `created_at` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`) USING BTREE,
  UNIQUE INDEX `uq_categories_name`(`name` ASC) USING BTREE
) ENGINE = InnoDB CHARACTER SET = utf8mb4 COLLATE = utf8mb4_0900_ai_ci ROW_FORMAT = Dynamic;

-- ----------------------------
-- Table structure for internal_issue_items
-- ----------------------------
DROP TABLE IF EXISTS `internal_issue_items`;
CREATE TABLE `internal_issue_items`  (
  `id` bigint NOT NULL AUTO_INCREMENT,
  `issue_id` bigint NOT NULL,
  `product_id` bigint NOT NULL,
  `sku` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `product_name` varchar(120) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `base_unit` varchar(20) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `quantity` bigint NOT NULL,
  PRIMARY KEY (`id`) USING BTREE,
  UNIQUE INDEX `uq_internal_issue_items_issue_id`(`issue_id` ASC, `product_id` ASC) USING BTREE,
  INDEX `fk_internal_issue_items_product_id_products`(`product_id` ASC) USING BTREE,
  CONSTRAINT `fk_internal_issue_items_issue_id_internal_issues` FOREIGN KEY (`issue_id`) REFERENCES `internal_issues` (`id`) ON DELETE RESTRICT ON UPDATE RESTRICT,
  CONSTRAINT `fk_internal_issue_items_product_id_products` FOREIGN KEY (`product_id`) REFERENCES `products` (`id`) ON DELETE RESTRICT ON UPDATE RESTRICT,
  CONSTRAINT `ck_internal_issue_items_positive_quantity` CHECK (`quantity` > 0)
) ENGINE = InnoDB CHARACTER SET = utf8mb4 COLLATE = utf8mb4_0900_ai_ci ROW_FORMAT = Dynamic;

-- ----------------------------
-- Table structure for internal_issues
-- ----------------------------
DROP TABLE IF EXISTS `internal_issues`;
CREATE TABLE `internal_issues`  (
  `id` bigint NOT NULL AUTO_INCREMENT,
  `kind` varchar(24) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `status` varchar(16) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `note` varchar(500) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `created_by` bigint NOT NULL,
  `applicant_name` varchar(80) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `created_at` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `handled_at` datetime NULL DEFAULT NULL,
  `handled_by` bigint NULL DEFAULT NULL,
  `handler_name` varchar(80) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NULL DEFAULT NULL,
  `cancel_reason` varchar(500) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NULL DEFAULT NULL,
  PRIMARY KEY (`id`) USING BTREE,
  INDEX `fk_internal_issues_handled_by_users`(`handled_by` ASC) USING BTREE,
  INDEX `ix_internal_issues_status_id`(`status` ASC, `id` ASC) USING BTREE,
  INDEX `ix_internal_issues_created_by`(`created_by` ASC) USING BTREE,
  CONSTRAINT `fk_internal_issues_created_by_users` FOREIGN KEY (`created_by`) REFERENCES `users` (`id`) ON DELETE RESTRICT ON UPDATE RESTRICT,
  CONSTRAINT `fk_internal_issues_handled_by_users` FOREIGN KEY (`handled_by`) REFERENCES `users` (`id`) ON DELETE RESTRICT ON UPDATE RESTRICT,
  CONSTRAINT `ck_internal_issues_valid_kind` CHECK (`kind` in (_utf8mb4'internal_use',_utf8mb4'internal_damage')),
  CONSTRAINT `ck_internal_issues_valid_status` CHECK (`status` in (_utf8mb4'pending',_utf8mb4'posted',_utf8mb4'cancelled'))
) ENGINE = InnoDB CHARACTER SET = utf8mb4 COLLATE = utf8mb4_0900_ai_ci ROW_FORMAT = Dynamic;

-- ----------------------------
-- Table structure for inventory_balances
-- ----------------------------
DROP TABLE IF EXISTS `inventory_balances`;
CREATE TABLE `inventory_balances`  (
  `product_id` bigint NOT NULL,
  `on_hand` bigint NOT NULL,
  `reserved` bigint NOT NULL,
  `opened_at` datetime NULL DEFAULT NULL,
  `created_at` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `pending_adjustment_id` bigint NULL DEFAULT NULL,
  PRIMARY KEY (`product_id`) USING BTREE,
  INDEX `fk_inventory_balances_pending_adjustment_id_stock_adjustments`(`pending_adjustment_id` ASC) USING BTREE,
  CONSTRAINT `fk_inventory_balances_pending_adjustment_id_stock_adjustments` FOREIGN KEY (`pending_adjustment_id`) REFERENCES `stock_adjustments` (`id`) ON DELETE RESTRICT ON UPDATE RESTRICT,
  CONSTRAINT `fk_inventory_balances_product_id_products` FOREIGN KEY (`product_id`) REFERENCES `products` (`id`) ON DELETE RESTRICT ON UPDATE RESTRICT,
  CONSTRAINT `ck_inventory_balances_valid_quantities` CHECK ((`on_hand` >= 0) and (`reserved` >= 0) and (`reserved` <= `on_hand`))
) ENGINE = InnoDB CHARACTER SET = utf8mb4 COLLATE = utf8mb4_0900_ai_ci ROW_FORMAT = Dynamic;

-- ----------------------------
-- Table structure for inventory_movements
-- ----------------------------
DROP TABLE IF EXISTS `inventory_movements`;
CREATE TABLE `inventory_movements`  (
  `id` bigint NOT NULL AUTO_INCREMENT,
  `product_id` bigint NOT NULL,
  `kind` varchar(24) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `quantity_delta` bigint NOT NULL,
  `reserved_delta` bigint NOT NULL,
  `on_hand_after` bigint NOT NULL,
  `reserved_after` bigint NOT NULL,
  `business_date` date NOT NULL,
  `adjustment_item_id` bigint NULL DEFAULT NULL,
  `actor_id` bigint NOT NULL,
  `created_at` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `purchase_receipt_item_id` bigint NULL DEFAULT NULL,
  `purchase_return_item_id` bigint NULL DEFAULT NULL,
  `receipt_correction_item_id` bigint NULL DEFAULT NULL,
  `sales_order_item_id` bigint NULL DEFAULT NULL,
  `sales_shipment_item_id` bigint NULL DEFAULT NULL,
  `sales_return_item_id` bigint NULL DEFAULT NULL,
  `shipment_correction_item_id` bigint NULL DEFAULT NULL,
  `internal_issue_item_id` bigint NULL DEFAULT NULL,
  PRIMARY KEY (`id`) USING BTREE,
  UNIQUE INDEX `uq_inventory_movements_adjustment_item_id`(`adjustment_item_id` ASC) USING BTREE,
  UNIQUE INDEX `uq_inventory_movements_purchase_receipt_item_id`(`purchase_receipt_item_id` ASC) USING BTREE,
  UNIQUE INDEX `uq_inventory_movements_purchase_return_item_id`(`purchase_return_item_id` ASC) USING BTREE,
  UNIQUE INDEX `uq_inventory_movements_receipt_correction_item_id`(`receipt_correction_item_id` ASC) USING BTREE,
  UNIQUE INDEX `uq_inventory_movements_sales_order_item_id`(`sales_order_item_id` ASC, `kind` ASC) USING BTREE,
  UNIQUE INDEX `uq_inventory_movements_sales_return_item_id`(`sales_return_item_id` ASC) USING BTREE,
  UNIQUE INDEX `uq_inventory_movements_sales_shipment_item_id`(`sales_shipment_item_id` ASC) USING BTREE,
  UNIQUE INDEX `uq_inventory_movements_shipment_correction_item_id`(`shipment_correction_item_id` ASC) USING BTREE,
  UNIQUE INDEX `uq_inventory_movements_internal_issue_item_id`(`internal_issue_item_id` ASC) USING BTREE,
  INDEX `fk_inventory_movements_actor_id_users`(`actor_id` ASC) USING BTREE,
  INDEX `ix_inventory_movements_product_date`(`product_id` ASC, `business_date` ASC) USING BTREE,
  CONSTRAINT `fk_inventory_movements_actor_id_users` FOREIGN KEY (`actor_id`) REFERENCES `users` (`id`) ON DELETE RESTRICT ON UPDATE RESTRICT,
  CONSTRAINT `fk_inventory_movements_adjustment_item_id_stock_adjustment_items` FOREIGN KEY (`adjustment_item_id`) REFERENCES `stock_adjustment_items` (`id`) ON DELETE RESTRICT ON UPDATE RESTRICT,
  CONSTRAINT `fk_inventory_movements_internal_issue_item` FOREIGN KEY (`internal_issue_item_id`) REFERENCES `internal_issue_items` (`id`) ON DELETE RESTRICT ON UPDATE RESTRICT,
  CONSTRAINT `fk_inventory_movements_product_id_products` FOREIGN KEY (`product_id`) REFERENCES `products` (`id`) ON DELETE RESTRICT ON UPDATE RESTRICT,
  CONSTRAINT `fk_inventory_movements_purchase_receipt_item_id_purchase_bb17` FOREIGN KEY (`purchase_receipt_item_id`) REFERENCES `purchase_receipt_items` (`id`) ON DELETE RESTRICT ON UPDATE RESTRICT,
  CONSTRAINT `fk_inventory_movements_purchase_return_item_id_purchase__0291` FOREIGN KEY (`purchase_return_item_id`) REFERENCES `purchase_return_items` (`id`) ON DELETE RESTRICT ON UPDATE RESTRICT,
  CONSTRAINT `fk_inventory_movements_receipt_correction_item_id_receip_5668` FOREIGN KEY (`receipt_correction_item_id`) REFERENCES `receipt_correction_items` (`id`) ON DELETE RESTRICT ON UPDATE RESTRICT,
  CONSTRAINT `fk_inventory_movements_sales_order_item_id_sales_order_items` FOREIGN KEY (`sales_order_item_id`) REFERENCES `sales_order_items` (`id`) ON DELETE RESTRICT ON UPDATE RESTRICT,
  CONSTRAINT `fk_inventory_movements_sales_return_item_id_sales_return_items` FOREIGN KEY (`sales_return_item_id`) REFERENCES `sales_return_items` (`id`) ON DELETE RESTRICT ON UPDATE RESTRICT,
  CONSTRAINT `fk_inventory_movements_sales_shipment_item_id_sales_ship_19f7` FOREIGN KEY (`sales_shipment_item_id`) REFERENCES `sales_shipment_items` (`id`) ON DELETE RESTRICT ON UPDATE RESTRICT,
  CONSTRAINT `fk_inventory_movements_shipment_correction_item_id_shipm_a04d` FOREIGN KEY (`shipment_correction_item_id`) REFERENCES `shipment_correction_items` (`id`) ON DELETE RESTRICT ON UPDATE RESTRICT,
  CONSTRAINT `ck_inventory_movements_one_source` CHECK ((((((((((`adjustment_item_id` is not null) + (`purchase_receipt_item_id` is not null)) + (`purchase_return_item_id` is not null)) + (`receipt_correction_item_id` is not null)) + (`sales_order_item_id` is not null)) + (`sales_shipment_item_id` is not null)) + (`sales_return_item_id` is not null)) + (`shipment_correction_item_id` is not null)) + (`internal_issue_item_id` is not null)) = 1)
) ENGINE = InnoDB CHARACTER SET = utf8mb4 COLLATE = utf8mb4_0900_ai_ci ROW_FORMAT = Dynamic;

-- ----------------------------
-- Table structure for login_sessions
-- ----------------------------
DROP TABLE IF EXISTS `login_sessions`;
CREATE TABLE `login_sessions`  (
  `token_digest` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `user_id` bigint NOT NULL,
  `csrf_token` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `expires_at` datetime NOT NULL,
  `created_at` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`token_digest`) USING BTREE,
  INDEX `ix_login_sessions_expires_at`(`expires_at` ASC) USING BTREE,
  INDEX `ix_login_sessions_user_id`(`user_id` ASC) USING BTREE,
  CONSTRAINT `fk_login_sessions_user_id_users` FOREIGN KEY (`user_id`) REFERENCES `users` (`id`) ON DELETE CASCADE ON UPDATE RESTRICT
) ENGINE = InnoDB CHARACTER SET = utf8mb4 COLLATE = utf8mb4_0900_ai_ci ROW_FORMAT = Dynamic;

-- ----------------------------
-- Table structure for login_throttles
-- ----------------------------
DROP TABLE IF EXISTS `login_throttles`;
CREATE TABLE `login_throttles`  (
  `key` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `attempts` int NOT NULL,
  `expires_at` datetime NOT NULL,
  PRIMARY KEY (`key`) USING BTREE,
  INDEX `ix_login_throttles_expires_at`(`expires_at` ASC) USING BTREE
) ENGINE = InnoDB CHARACTER SET = utf8mb4 COLLATE = utf8mb4_0900_ai_ci ROW_FORMAT = Dynamic;

-- ----------------------------
-- Table structure for operation_requests
-- ----------------------------
DROP TABLE IF EXISTS `operation_requests`;
CREATE TABLE `operation_requests`  (
  `actor_id` bigint NOT NULL,
  `scope` varchar(40) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `key` varchar(36) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `request_digest` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `result_id` bigint NULL DEFAULT NULL,
  `created_at` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`actor_id`, `scope`, `key`) USING BTREE,
  CONSTRAINT `fk_operation_requests_actor_id_users` FOREIGN KEY (`actor_id`) REFERENCES `users` (`id`) ON DELETE RESTRICT ON UPDATE RESTRICT
) ENGINE = InnoDB CHARACTER SET = utf8mb4 COLLATE = utf8mb4_0900_ai_ci ROW_FORMAT = Dynamic;

-- ----------------------------
-- Table structure for product_requests
-- ----------------------------
DROP TABLE IF EXISTS `product_requests`;
CREATE TABLE `product_requests`  (
  `id` bigint NOT NULL AUTO_INCREMENT,
  `sku` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `name` varchar(120) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `category_id` bigint NULL DEFAULT NULL,
  `category_name` varchar(80) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `base_unit` varchar(20) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `purchase_unit` varchar(20) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `pack_size` bigint NOT NULL,
  `low_stock_threshold` bigint NULL DEFAULT NULL,
  `status` varchar(16) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `pending_sku` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci GENERATED ALWAYS AS ((case when (`status` = _utf8mb4'pending') then `sku` else NULL end)) STORED NULL,
  `revision` int NOT NULL,
  `applicant_id` bigint NOT NULL,
  `applicant_name` varchar(80) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `submitted_at` datetime NOT NULL,
  `reviewed_by` bigint NULL DEFAULT NULL,
  `reviewed_at` datetime NULL DEFAULT NULL,
  `review_note` varchar(500) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NULL DEFAULT NULL,
  `product_id` bigint NULL DEFAULT NULL,
  `created_at` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `proposed_category_name` varchar(80) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NULL DEFAULT NULL,
  PRIMARY KEY (`id`) USING BTREE,
  UNIQUE INDEX `uq_product_requests_pending_sku`(`pending_sku` ASC) USING BTREE,
  INDEX `fk_product_requests_category_id_categories`(`category_id` ASC) USING BTREE,
  INDEX `fk_product_requests_reviewed_by_users`(`reviewed_by` ASC) USING BTREE,
  INDEX `fk_product_requests_product_id_products`(`product_id` ASC) USING BTREE,
  INDEX `ix_product_requests_applicant_id`(`applicant_id` ASC) USING BTREE,
  INDEX `ix_product_requests_status_submitted_at`(`status` ASC, `submitted_at` ASC, `id` ASC) USING BTREE,
  CONSTRAINT `fk_product_requests_applicant_id_users` FOREIGN KEY (`applicant_id`) REFERENCES `users` (`id`) ON DELETE RESTRICT ON UPDATE RESTRICT,
  CONSTRAINT `fk_product_requests_category_id_categories` FOREIGN KEY (`category_id`) REFERENCES `categories` (`id`) ON DELETE SET NULL ON UPDATE RESTRICT,
  CONSTRAINT `fk_product_requests_product_id_products` FOREIGN KEY (`product_id`) REFERENCES `products` (`id`) ON DELETE SET NULL ON UPDATE RESTRICT,
  CONSTRAINT `fk_product_requests_reviewed_by_users` FOREIGN KEY (`reviewed_by`) REFERENCES `users` (`id`) ON DELETE RESTRICT ON UPDATE RESTRICT,
  CONSTRAINT `ck_product_requests_positive_pack_size` CHECK (`pack_size` > 0),
  CONSTRAINT `ck_product_requests_valid_status` CHECK (`status` in (_utf8mb4'pending',_utf8mb4'returned',_utf8mb4'approved')),
  CONSTRAINT `ck_product_requests_valid_threshold` CHECK ((`low_stock_threshold` is null) or (`low_stock_threshold` >= 0))
) ENGINE = InnoDB CHARACTER SET = utf8mb4 COLLATE = utf8mb4_0900_ai_ci ROW_FORMAT = Dynamic;

-- ----------------------------
-- Table structure for products
-- ----------------------------
DROP TABLE IF EXISTS `products`;
CREATE TABLE `products`  (
  `id` bigint NOT NULL AUTO_INCREMENT,
  `sku` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `name` varchar(120) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `category_id` bigint NOT NULL,
  `base_unit` varchar(20) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `purchase_unit` varchar(20) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `pack_size` bigint NOT NULL,
  `low_stock_threshold` bigint NULL DEFAULT NULL,
  `active` tinyint(1) NOT NULL,
  `created_at` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`) USING BTREE,
  UNIQUE INDEX `uq_products_sku`(`sku` ASC) USING BTREE,
  INDEX `ix_products_category_active`(`category_id` ASC, `active` ASC) USING BTREE,
  CONSTRAINT `fk_products_category_id_categories` FOREIGN KEY (`category_id`) REFERENCES `categories` (`id`) ON DELETE RESTRICT ON UPDATE RESTRICT,
  CONSTRAINT `ck_products_positive_pack_size` CHECK (`pack_size` > 0),
  CONSTRAINT `ck_products_valid_threshold` CHECK ((`low_stock_threshold` is null) or (`low_stock_threshold` >= 0))
) ENGINE = InnoDB CHARACTER SET = utf8mb4 COLLATE = utf8mb4_0900_ai_ci ROW_FORMAT = Dynamic;

-- ----------------------------
-- Table structure for purchase_order_items
-- ----------------------------
DROP TABLE IF EXISTS `purchase_order_items`;
CREATE TABLE `purchase_order_items`  (
  `id` bigint NOT NULL AUTO_INCREMENT,
  `order_id` bigint NOT NULL,
  `product_id` bigint NOT NULL,
  `sku` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `product_name` varchar(120) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `base_unit` varchar(20) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `purchase_unit` varchar(20) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `pack_size` bigint NOT NULL,
  `packages` bigint NOT NULL,
  `unit_price` decimal(12, 2) NOT NULL,
  `ordered_quantity` bigint NOT NULL,
  `received_quantity` bigint NOT NULL,
  `closed_quantity` bigint NOT NULL,
  `returned_quantity` bigint NOT NULL,
  `received_amount` decimal(20, 2) NOT NULL,
  `returned_amount` decimal(20, 2) NOT NULL,
  PRIMARY KEY (`id`) USING BTREE,
  UNIQUE INDEX `uq_purchase_order_items_order_id`(`order_id` ASC, `product_id` ASC) USING BTREE,
  INDEX `ix_purchase_order_items_product_id`(`product_id` ASC) USING BTREE,
  CONSTRAINT `fk_purchase_order_items_order_id_purchase_orders` FOREIGN KEY (`order_id`) REFERENCES `purchase_orders` (`id`) ON DELETE RESTRICT ON UPDATE RESTRICT,
  CONSTRAINT `fk_purchase_order_items_product_id_products` FOREIGN KEY (`product_id`) REFERENCES `products` (`id`) ON DELETE RESTRICT ON UPDATE RESTRICT,
  CONSTRAINT `ck_purchase_order_items_quantities` CHECK ((`ordered_quantity` > 0) and (`received_quantity` >= 0) and (`closed_quantity` >= 0) and ((`received_quantity` + `closed_quantity`) <= `ordered_quantity`) and (`returned_quantity` >= 0) and (`returned_quantity` <= `received_quantity`))
) ENGINE = InnoDB CHARACTER SET = utf8mb4 COLLATE = utf8mb4_0900_ai_ci ROW_FORMAT = Dynamic;

-- ----------------------------
-- Table structure for purchase_orders
-- ----------------------------
DROP TABLE IF EXISTS `purchase_orders`;
CREATE TABLE `purchase_orders`  (
  `id` bigint NOT NULL AUTO_INCREMENT,
  `supplier_id` bigint NOT NULL,
  `supplier_name` varchar(120) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `business_date` date NOT NULL,
  `status` varchar(24) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `note` varchar(500) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `revision` int NOT NULL,
  `created_by` bigint NOT NULL,
  `confirmed_at` datetime NULL DEFAULT NULL,
  `closed_at` datetime NULL DEFAULT NULL,
  `close_reason` varchar(500) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NULL DEFAULT NULL,
  `created_at` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`) USING BTREE,
  INDEX `fk_purchase_orders_created_by_users`(`created_by` ASC) USING BTREE,
  INDEX `ix_purchase_orders_status_date`(`status` ASC, `business_date` ASC) USING BTREE,
  INDEX `ix_purchase_orders_supplier_id`(`supplier_id` ASC) USING BTREE,
  CONSTRAINT `fk_purchase_orders_created_by_users` FOREIGN KEY (`created_by`) REFERENCES `users` (`id`) ON DELETE RESTRICT ON UPDATE RESTRICT,
  CONSTRAINT `fk_purchase_orders_supplier_id_suppliers` FOREIGN KEY (`supplier_id`) REFERENCES `suppliers` (`id`) ON DELETE RESTRICT ON UPDATE RESTRICT
) ENGINE = InnoDB CHARACTER SET = utf8mb4 COLLATE = utf8mb4_0900_ai_ci ROW_FORMAT = Dynamic;

-- ----------------------------
-- Table structure for purchase_receipt_items
-- ----------------------------
DROP TABLE IF EXISTS `purchase_receipt_items`;
CREATE TABLE `purchase_receipt_items`  (
  `id` bigint NOT NULL AUTO_INCREMENT,
  `receipt_id` bigint NOT NULL,
  `order_item_id` bigint NOT NULL,
  `quantity` bigint NOT NULL,
  `input_quantity` bigint NOT NULL,
  `input_unit` varchar(20) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `amount` decimal(20, 2) NOT NULL,
  `effective_quantity` bigint NOT NULL,
  `returned_quantity` bigint NOT NULL,
  PRIMARY KEY (`id`) USING BTREE,
  UNIQUE INDEX `uq_purchase_receipt_items_receipt_id`(`receipt_id` ASC, `order_item_id` ASC) USING BTREE,
  INDEX `fk_purchase_receipt_items_order_item_id_purchase_order_items`(`order_item_id` ASC) USING BTREE,
  CONSTRAINT `fk_purchase_receipt_items_order_item_id_purchase_order_items` FOREIGN KEY (`order_item_id`) REFERENCES `purchase_order_items` (`id`) ON DELETE RESTRICT ON UPDATE RESTRICT,
  CONSTRAINT `fk_purchase_receipt_items_receipt_id_purchase_receipts` FOREIGN KEY (`receipt_id`) REFERENCES `purchase_receipts` (`id`) ON DELETE RESTRICT ON UPDATE RESTRICT,
  CONSTRAINT `ck_purchase_receipt_items_quantities` CHECK ((`quantity` > 0) and (`effective_quantity` >= 0) and (`returned_quantity` >= 0) and (`returned_quantity` <= `effective_quantity`))
) ENGINE = InnoDB CHARACTER SET = utf8mb4 COLLATE = utf8mb4_0900_ai_ci ROW_FORMAT = Dynamic;

-- ----------------------------
-- Table structure for purchase_receipts
-- ----------------------------
DROP TABLE IF EXISTS `purchase_receipts`;
CREATE TABLE `purchase_receipts`  (
  `order_id` bigint NOT NULL,
  `id` bigint NOT NULL AUTO_INCREMENT,
  `business_date` date NOT NULL,
  `note` varchar(500) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `created_by` bigint NOT NULL,
  `created_at` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`) USING BTREE,
  INDEX `fk_purchase_receipts_created_by_users`(`created_by` ASC) USING BTREE,
  INDEX `ix_purchase_receipts_order_id`(`order_id` ASC) USING BTREE,
  INDEX `ix_purchase_receipts_business_date`(`business_date` ASC) USING BTREE,
  CONSTRAINT `fk_purchase_receipts_created_by_users` FOREIGN KEY (`created_by`) REFERENCES `users` (`id`) ON DELETE RESTRICT ON UPDATE RESTRICT,
  CONSTRAINT `fk_purchase_receipts_order_id_purchase_orders` FOREIGN KEY (`order_id`) REFERENCES `purchase_orders` (`id`) ON DELETE RESTRICT ON UPDATE RESTRICT
) ENGINE = InnoDB CHARACTER SET = utf8mb4 COLLATE = utf8mb4_0900_ai_ci ROW_FORMAT = Dynamic;

-- ----------------------------
-- Table structure for purchase_return_items
-- ----------------------------
DROP TABLE IF EXISTS `purchase_return_items`;
CREATE TABLE `purchase_return_items`  (
  `id` bigint NOT NULL AUTO_INCREMENT,
  `return_id` bigint NOT NULL,
  `receipt_item_id` bigint NOT NULL,
  `quantity` bigint NOT NULL,
  `amount` decimal(20, 2) NOT NULL,
  PRIMARY KEY (`id`) USING BTREE,
  UNIQUE INDEX `uq_purchase_return_items_return_id`(`return_id` ASC, `receipt_item_id` ASC) USING BTREE,
  INDEX `fk_purchase_return_items_receipt_item_id_purchase_receipt_items`(`receipt_item_id` ASC) USING BTREE,
  CONSTRAINT `fk_purchase_return_items_receipt_item_id_purchase_receipt_items` FOREIGN KEY (`receipt_item_id`) REFERENCES `purchase_receipt_items` (`id`) ON DELETE RESTRICT ON UPDATE RESTRICT,
  CONSTRAINT `fk_purchase_return_items_return_id_purchase_returns` FOREIGN KEY (`return_id`) REFERENCES `purchase_returns` (`id`) ON DELETE RESTRICT ON UPDATE RESTRICT,
  CONSTRAINT `ck_purchase_return_items_positive_quantity` CHECK (`quantity` > 0)
) ENGINE = InnoDB CHARACTER SET = utf8mb4 COLLATE = utf8mb4_0900_ai_ci ROW_FORMAT = Dynamic;

-- ----------------------------
-- Table structure for purchase_returns
-- ----------------------------
DROP TABLE IF EXISTS `purchase_returns`;
CREATE TABLE `purchase_returns`  (
  `receipt_id` bigint NOT NULL,
  `id` bigint NOT NULL AUTO_INCREMENT,
  `business_date` date NOT NULL,
  `note` varchar(500) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `created_by` bigint NOT NULL,
  `created_at` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`) USING BTREE,
  INDEX `fk_purchase_returns_created_by_users`(`created_by` ASC) USING BTREE,
  INDEX `ix_purchase_returns_receipt_id`(`receipt_id` ASC) USING BTREE,
  INDEX `ix_purchase_returns_business_date`(`business_date` ASC) USING BTREE,
  CONSTRAINT `fk_purchase_returns_created_by_users` FOREIGN KEY (`created_by`) REFERENCES `users` (`id`) ON DELETE RESTRICT ON UPDATE RESTRICT,
  CONSTRAINT `fk_purchase_returns_receipt_id_purchase_receipts` FOREIGN KEY (`receipt_id`) REFERENCES `purchase_receipts` (`id`) ON DELETE RESTRICT ON UPDATE RESTRICT
) ENGINE = InnoDB CHARACTER SET = utf8mb4 COLLATE = utf8mb4_0900_ai_ci ROW_FORMAT = Dynamic;

-- ----------------------------
-- Table structure for receipt_correction_items
-- ----------------------------
DROP TABLE IF EXISTS `receipt_correction_items`;
CREATE TABLE `receipt_correction_items`  (
  `id` bigint NOT NULL AUTO_INCREMENT,
  `correction_id` bigint NOT NULL,
  `receipt_item_id` bigint NOT NULL,
  `quantity_delta` bigint NOT NULL,
  `amount_delta` decimal(20, 2) NOT NULL,
  PRIMARY KEY (`id`) USING BTREE,
  UNIQUE INDEX `uq_receipt_correction_items_correction_id`(`correction_id` ASC, `receipt_item_id` ASC) USING BTREE,
  INDEX `fk_receipt_correction_items_receipt_item_id_purchase_rec_6a34`(`receipt_item_id` ASC) USING BTREE,
  CONSTRAINT `fk_receipt_correction_items_correction_id_receipt_corrections` FOREIGN KEY (`correction_id`) REFERENCES `receipt_corrections` (`id`) ON DELETE RESTRICT ON UPDATE RESTRICT,
  CONSTRAINT `fk_receipt_correction_items_receipt_item_id_purchase_rec_6a34` FOREIGN KEY (`receipt_item_id`) REFERENCES `purchase_receipt_items` (`id`) ON DELETE RESTRICT ON UPDATE RESTRICT,
  CONSTRAINT `ck_receipt_correction_items_nonzero_delta` CHECK (`quantity_delta` <> 0)
) ENGINE = InnoDB CHARACTER SET = utf8mb4 COLLATE = utf8mb4_0900_ai_ci ROW_FORMAT = Dynamic;

-- ----------------------------
-- Table structure for receipt_corrections
-- ----------------------------
DROP TABLE IF EXISTS `receipt_corrections`;
CREATE TABLE `receipt_corrections`  (
  `receipt_id` bigint NOT NULL,
  `id` bigint NOT NULL AUTO_INCREMENT,
  `business_date` date NOT NULL,
  `note` varchar(500) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `created_by` bigint NOT NULL,
  `created_at` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`) USING BTREE,
  INDEX `fk_receipt_corrections_created_by_users`(`created_by` ASC) USING BTREE,
  INDEX `ix_receipt_corrections_receipt_id`(`receipt_id` ASC) USING BTREE,
  INDEX `ix_receipt_corrections_business_date`(`business_date` ASC) USING BTREE,
  CONSTRAINT `fk_receipt_corrections_created_by_users` FOREIGN KEY (`created_by`) REFERENCES `users` (`id`) ON DELETE RESTRICT ON UPDATE RESTRICT,
  CONSTRAINT `fk_receipt_corrections_receipt_id_purchase_receipts` FOREIGN KEY (`receipt_id`) REFERENCES `purchase_receipts` (`id`) ON DELETE RESTRICT ON UPDATE RESTRICT
) ENGINE = InnoDB CHARACTER SET = utf8mb4 COLLATE = utf8mb4_0900_ai_ci ROW_FORMAT = Dynamic;

-- ----------------------------
-- Table structure for roles
-- ----------------------------
DROP TABLE IF EXISTS `roles`;
CREATE TABLE `roles`  (
  `code` varchar(24) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `name` varchar(40) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL,
  PRIMARY KEY (`code`) USING BTREE
) ENGINE = InnoDB CHARACTER SET = utf8mb4 COLLATE = utf8mb4_0900_ai_ci ROW_FORMAT = Dynamic;

-- ----------------------------
-- Table structure for sales_order_items
-- ----------------------------
DROP TABLE IF EXISTS `sales_order_items`;
CREATE TABLE `sales_order_items`  (
  `id` bigint NOT NULL AUTO_INCREMENT,
  `order_id` bigint NOT NULL,
  `product_id` bigint NOT NULL,
  `sku` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `product_name` varchar(120) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `base_unit` varchar(20) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `unit_price` decimal(12, 2) NOT NULL,
  `ordered_quantity` bigint NOT NULL,
  `reserved_quantity` bigint NOT NULL,
  `shipped_quantity` bigint NOT NULL,
  `closed_quantity` bigint NOT NULL,
  `returned_quantity` bigint NOT NULL,
  PRIMARY KEY (`id`) USING BTREE,
  UNIQUE INDEX `uq_sales_order_items_order_id`(`order_id` ASC, `product_id` ASC) USING BTREE,
  INDEX `ix_sales_order_items_product_id`(`product_id` ASC) USING BTREE,
  CONSTRAINT `fk_sales_order_items_order_id_sales_orders` FOREIGN KEY (`order_id`) REFERENCES `sales_orders` (`id`) ON DELETE RESTRICT ON UPDATE RESTRICT,
  CONSTRAINT `fk_sales_order_items_product_id_products` FOREIGN KEY (`product_id`) REFERENCES `products` (`id`) ON DELETE RESTRICT ON UPDATE RESTRICT,
  CONSTRAINT `ck_sales_order_items_quantities` CHECK ((`ordered_quantity` > 0) and (`reserved_quantity` >= 0) and (`shipped_quantity` >= 0) and (`closed_quantity` >= 0) and (((`reserved_quantity` + `shipped_quantity`) + `closed_quantity`) <= `ordered_quantity`) and (`returned_quantity` >= 0) and (`returned_quantity` <= `shipped_quantity`))
) ENGINE = InnoDB CHARACTER SET = utf8mb4 COLLATE = utf8mb4_0900_ai_ci ROW_FORMAT = Dynamic;

-- ----------------------------
-- Table structure for sales_orders
-- ----------------------------
DROP TABLE IF EXISTS `sales_orders`;
CREATE TABLE `sales_orders`  (
  `id` bigint NOT NULL AUTO_INCREMENT,
  `customer_name` varchar(120) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `business_date` date NOT NULL,
  `status` varchar(24) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `note` varchar(500) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `revision` int NOT NULL,
  `created_by` bigint NOT NULL,
  `confirmed_at` datetime NULL DEFAULT NULL,
  `closed_at` datetime NULL DEFAULT NULL,
  `close_reason` varchar(500) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NULL DEFAULT NULL,
  `created_at` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`) USING BTREE,
  INDEX `fk_sales_orders_created_by_users`(`created_by` ASC) USING BTREE,
  INDEX `ix_sales_orders_status_date`(`status` ASC, `business_date` ASC) USING BTREE,
  CONSTRAINT `fk_sales_orders_created_by_users` FOREIGN KEY (`created_by`) REFERENCES `users` (`id`) ON DELETE RESTRICT ON UPDATE RESTRICT
) ENGINE = InnoDB CHARACTER SET = utf8mb4 COLLATE = utf8mb4_0900_ai_ci ROW_FORMAT = Dynamic;

-- ----------------------------
-- Table structure for sales_return_items
-- ----------------------------
DROP TABLE IF EXISTS `sales_return_items`;
CREATE TABLE `sales_return_items`  (
  `id` bigint NOT NULL AUTO_INCREMENT,
  `return_id` bigint NOT NULL,
  `shipment_item_id` bigint NOT NULL,
  `quantity` bigint NOT NULL,
  `restocked_quantity` bigint NOT NULL,
  `damage_reason` varchar(500) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `amount` decimal(21, 2) NOT NULL,
  PRIMARY KEY (`id`) USING BTREE,
  UNIQUE INDEX `uq_sales_return_items_return_id`(`return_id` ASC, `shipment_item_id` ASC) USING BTREE,
  INDEX `fk_sales_return_items_shipment_item_id_sales_shipment_items`(`shipment_item_id` ASC) USING BTREE,
  CONSTRAINT `fk_sales_return_items_return_id_sales_returns` FOREIGN KEY (`return_id`) REFERENCES `sales_returns` (`id`) ON DELETE RESTRICT ON UPDATE RESTRICT,
  CONSTRAINT `fk_sales_return_items_shipment_item_id_sales_shipment_items` FOREIGN KEY (`shipment_item_id`) REFERENCES `sales_shipment_items` (`id`) ON DELETE RESTRICT ON UPDATE RESTRICT,
  CONSTRAINT `ck_sales_return_items_quantities` CHECK ((`quantity` > 0) and (`restocked_quantity` >= 0) and (`restocked_quantity` <= `quantity`) and ((`restocked_quantity` = `quantity`) or (char_length(`damage_reason`) > 0)))
) ENGINE = InnoDB CHARACTER SET = utf8mb4 COLLATE = utf8mb4_0900_ai_ci ROW_FORMAT = Dynamic;

-- ----------------------------
-- Table structure for sales_returns
-- ----------------------------
DROP TABLE IF EXISTS `sales_returns`;
CREATE TABLE `sales_returns`  (
  `shipment_id` bigint NOT NULL,
  `id` bigint NOT NULL AUTO_INCREMENT,
  `business_date` date NOT NULL,
  `note` varchar(500) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `created_by` bigint NOT NULL,
  `created_at` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`) USING BTREE,
  INDEX `fk_sales_returns_created_by_users`(`created_by` ASC) USING BTREE,
  INDEX `ix_sales_returns_shipment_id`(`shipment_id` ASC) USING BTREE,
  INDEX `ix_sales_returns_business_date`(`business_date` ASC) USING BTREE,
  CONSTRAINT `fk_sales_returns_created_by_users` FOREIGN KEY (`created_by`) REFERENCES `users` (`id`) ON DELETE RESTRICT ON UPDATE RESTRICT,
  CONSTRAINT `fk_sales_returns_shipment_id_sales_shipments` FOREIGN KEY (`shipment_id`) REFERENCES `sales_shipments` (`id`) ON DELETE RESTRICT ON UPDATE RESTRICT
) ENGINE = InnoDB CHARACTER SET = utf8mb4 COLLATE = utf8mb4_0900_ai_ci ROW_FORMAT = Dynamic;

-- ----------------------------
-- Table structure for sales_shipment_items
-- ----------------------------
DROP TABLE IF EXISTS `sales_shipment_items`;
CREATE TABLE `sales_shipment_items`  (
  `id` bigint NOT NULL AUTO_INCREMENT,
  `shipment_id` bigint NOT NULL,
  `order_item_id` bigint NOT NULL,
  `quantity` bigint NOT NULL,
  `effective_quantity` bigint NOT NULL,
  `returned_quantity` bigint NOT NULL,
  `amount` decimal(21, 2) NOT NULL,
  PRIMARY KEY (`id`) USING BTREE,
  UNIQUE INDEX `uq_sales_shipment_items_shipment_id`(`shipment_id` ASC, `order_item_id` ASC) USING BTREE,
  INDEX `fk_sales_shipment_items_order_item_id_sales_order_items`(`order_item_id` ASC) USING BTREE,
  CONSTRAINT `fk_sales_shipment_items_order_item_id_sales_order_items` FOREIGN KEY (`order_item_id`) REFERENCES `sales_order_items` (`id`) ON DELETE RESTRICT ON UPDATE RESTRICT,
  CONSTRAINT `fk_sales_shipment_items_shipment_id_sales_shipments` FOREIGN KEY (`shipment_id`) REFERENCES `sales_shipments` (`id`) ON DELETE RESTRICT ON UPDATE RESTRICT,
  CONSTRAINT `ck_sales_shipment_items_quantities` CHECK ((`quantity` > 0) and (`effective_quantity` >= 0) and (`returned_quantity` >= 0) and (`returned_quantity` <= `effective_quantity`))
) ENGINE = InnoDB CHARACTER SET = utf8mb4 COLLATE = utf8mb4_0900_ai_ci ROW_FORMAT = Dynamic;

-- ----------------------------
-- Table structure for sales_shipments
-- ----------------------------
DROP TABLE IF EXISTS `sales_shipments`;
CREATE TABLE `sales_shipments`  (
  `order_id` bigint NOT NULL,
  `id` bigint NOT NULL AUTO_INCREMENT,
  `business_date` date NOT NULL,
  `note` varchar(500) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `created_by` bigint NOT NULL,
  `created_at` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`) USING BTREE,
  INDEX `fk_sales_shipments_created_by_users`(`created_by` ASC) USING BTREE,
  INDEX `ix_sales_shipments_order_id`(`order_id` ASC) USING BTREE,
  INDEX `ix_sales_shipments_business_date`(`business_date` ASC) USING BTREE,
  CONSTRAINT `fk_sales_shipments_created_by_users` FOREIGN KEY (`created_by`) REFERENCES `users` (`id`) ON DELETE RESTRICT ON UPDATE RESTRICT,
  CONSTRAINT `fk_sales_shipments_order_id_sales_orders` FOREIGN KEY (`order_id`) REFERENCES `sales_orders` (`id`) ON DELETE RESTRICT ON UPDATE RESTRICT
) ENGINE = InnoDB CHARACTER SET = utf8mb4 COLLATE = utf8mb4_0900_ai_ci ROW_FORMAT = Dynamic;

-- ----------------------------
-- Table structure for shipment_correction_items
-- ----------------------------
DROP TABLE IF EXISTS `shipment_correction_items`;
CREATE TABLE `shipment_correction_items`  (
  `id` bigint NOT NULL AUTO_INCREMENT,
  `correction_id` bigint NOT NULL,
  `shipment_item_id` bigint NOT NULL,
  `quantity_delta` bigint NOT NULL,
  `amount_delta` decimal(21, 2) NOT NULL,
  PRIMARY KEY (`id`) USING BTREE,
  UNIQUE INDEX `uq_shipment_correction_items_correction_id`(`correction_id` ASC, `shipment_item_id` ASC) USING BTREE,
  INDEX `fk_shipment_correction_items_shipment_item_id_sales_ship_ffac`(`shipment_item_id` ASC) USING BTREE,
  CONSTRAINT `fk_shipment_correction_items_correction_id_shipment_corrections` FOREIGN KEY (`correction_id`) REFERENCES `shipment_corrections` (`id`) ON DELETE RESTRICT ON UPDATE RESTRICT,
  CONSTRAINT `fk_shipment_correction_items_shipment_item_id_sales_ship_ffac` FOREIGN KEY (`shipment_item_id`) REFERENCES `sales_shipment_items` (`id`) ON DELETE RESTRICT ON UPDATE RESTRICT,
  CONSTRAINT `ck_shipment_correction_items_nonzero_delta` CHECK (`quantity_delta` <> 0)
) ENGINE = InnoDB CHARACTER SET = utf8mb4 COLLATE = utf8mb4_0900_ai_ci ROW_FORMAT = Dynamic;

-- ----------------------------
-- Table structure for shipment_corrections
-- ----------------------------
DROP TABLE IF EXISTS `shipment_corrections`;
CREATE TABLE `shipment_corrections`  (
  `shipment_id` bigint NOT NULL,
  `id` bigint NOT NULL AUTO_INCREMENT,
  `business_date` date NOT NULL,
  `note` varchar(500) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `created_by` bigint NOT NULL,
  `created_at` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`) USING BTREE,
  INDEX `fk_shipment_corrections_created_by_users`(`created_by` ASC) USING BTREE,
  INDEX `ix_shipment_corrections_shipment_id`(`shipment_id` ASC) USING BTREE,
  INDEX `ix_shipment_corrections_business_date`(`business_date` ASC) USING BTREE,
  CONSTRAINT `fk_shipment_corrections_created_by_users` FOREIGN KEY (`created_by`) REFERENCES `users` (`id`) ON DELETE RESTRICT ON UPDATE RESTRICT,
  CONSTRAINT `fk_shipment_corrections_shipment_id_sales_shipments` FOREIGN KEY (`shipment_id`) REFERENCES `sales_shipments` (`id`) ON DELETE RESTRICT ON UPDATE RESTRICT
) ENGINE = InnoDB CHARACTER SET = utf8mb4 COLLATE = utf8mb4_0900_ai_ci ROW_FORMAT = Dynamic;

-- ----------------------------
-- Table structure for stock_adjustment_items
-- ----------------------------
DROP TABLE IF EXISTS `stock_adjustment_items`;
CREATE TABLE `stock_adjustment_items`  (
  `id` bigint NOT NULL AUTO_INCREMENT,
  `adjustment_id` bigint NOT NULL,
  `product_id` bigint NOT NULL,
  `quantity_delta` bigint NOT NULL,
  `book_quantity_at_count` bigint NULL DEFAULT NULL,
  `counted_quantity` bigint NULL DEFAULT NULL,
  PRIMARY KEY (`id`) USING BTREE,
  UNIQUE INDEX `uq_stock_adjustment_items_adjustment_id`(`adjustment_id` ASC, `product_id` ASC) USING BTREE,
  INDEX `fk_stock_adjustment_items_product_id_products`(`product_id` ASC) USING BTREE,
  CONSTRAINT `fk_stock_adjustment_items_adjustment_id_stock_adjustments` FOREIGN KEY (`adjustment_id`) REFERENCES `stock_adjustments` (`id`) ON DELETE RESTRICT ON UPDATE RESTRICT,
  CONSTRAINT `fk_stock_adjustment_items_product_id_products` FOREIGN KEY (`product_id`) REFERENCES `products` (`id`) ON DELETE RESTRICT ON UPDATE RESTRICT
) ENGINE = InnoDB CHARACTER SET = utf8mb4 COLLATE = utf8mb4_0900_ai_ci ROW_FORMAT = Dynamic;

-- ----------------------------
-- Table structure for stock_adjustments
-- ----------------------------
DROP TABLE IF EXISTS `stock_adjustments`;
CREATE TABLE `stock_adjustments`  (
  `id` bigint NOT NULL AUTO_INCREMENT,
  `kind` varchar(24) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `business_date` date NOT NULL,
  `note` varchar(500) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `created_by` bigint NOT NULL,
  `idempotency_key` varchar(36) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `request_digest` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `created_at` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `status` varchar(16) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL DEFAULT 'posted',
  `posted_at` datetime NULL DEFAULT NULL,
  `posted_by` bigint NULL DEFAULT NULL,
  `cancel_reason` varchar(500) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NULL DEFAULT NULL,
  PRIMARY KEY (`id`) USING BTREE,
  UNIQUE INDEX `uq_stock_adjustments_created_by`(`created_by` ASC, `idempotency_key` ASC) USING BTREE,
  INDEX `fk_stock_adjustments_posted_by_users`(`posted_by` ASC) USING BTREE,
  INDEX `ix_stock_adjustments_kind_status`(`kind` ASC, `status` ASC) USING BTREE,
  CONSTRAINT `fk_stock_adjustments_created_by_users` FOREIGN KEY (`created_by`) REFERENCES `users` (`id`) ON DELETE RESTRICT ON UPDATE RESTRICT,
  CONSTRAINT `fk_stock_adjustments_posted_by_users` FOREIGN KEY (`posted_by`) REFERENCES `users` (`id`) ON DELETE RESTRICT ON UPDATE RESTRICT
) ENGINE = InnoDB CHARACTER SET = utf8mb4 COLLATE = utf8mb4_0900_ai_ci ROW_FORMAT = Dynamic;

-- ----------------------------
-- Table structure for suppliers
-- ----------------------------
DROP TABLE IF EXISTS `suppliers`;
CREATE TABLE `suppliers`  (
  `id` bigint NOT NULL AUTO_INCREMENT,
  `code` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `name` varchar(120) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `contact_name` varchar(80) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `phone` varchar(40) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `note` text CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `active` tinyint(1) NOT NULL,
  `created_at` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`) USING BTREE,
  UNIQUE INDEX `uq_suppliers_code`(`code` ASC) USING BTREE
) ENGINE = InnoDB CHARACTER SET = utf8mb4 COLLATE = utf8mb4_0900_ai_ci ROW_FORMAT = Dynamic;

-- ----------------------------
-- Table structure for user_roles
-- ----------------------------
DROP TABLE IF EXISTS `user_roles`;
CREATE TABLE `user_roles`  (
  `user_id` bigint NOT NULL,
  `role_code` varchar(24) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL,
  PRIMARY KEY (`user_id`, `role_code`) USING BTREE,
  INDEX `fk_user_roles_role_code_roles`(`role_code` ASC) USING BTREE,
  CONSTRAINT `fk_user_roles_role_code_roles` FOREIGN KEY (`role_code`) REFERENCES `roles` (`code`) ON DELETE RESTRICT ON UPDATE RESTRICT,
  CONSTRAINT `fk_user_roles_user_id_users` FOREIGN KEY (`user_id`) REFERENCES `users` (`id`) ON DELETE CASCADE ON UPDATE RESTRICT
) ENGINE = InnoDB CHARACTER SET = utf8mb4 COLLATE = utf8mb4_0900_ai_ci ROW_FORMAT = Dynamic;

-- ----------------------------
-- Table structure for users
-- ----------------------------
DROP TABLE IF EXISTS `users`;
CREATE TABLE `users`  (
  `id` bigint NOT NULL AUTO_INCREMENT,
  `username` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `display_name` varchar(80) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `password_hash` varchar(255) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `active` tinyint(1) NOT NULL,
  `primary_role_code` varchar(24) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `created_at` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`) USING BTREE,
  UNIQUE INDEX `uq_users_username`(`username` ASC) USING BTREE,
  INDEX `fk_users_primary_role_code_roles`(`primary_role_code` ASC) USING BTREE,
  CONSTRAINT `fk_users_primary_role_code_roles` FOREIGN KEY (`primary_role_code`) REFERENCES `roles` (`code`) ON DELETE RESTRICT ON UPDATE RESTRICT
) ENGINE = InnoDB CHARACTER SET = utf8mb4 COLLATE = utf8mb4_0900_ai_ci ROW_FORMAT = Dynamic;

SET FOREIGN_KEY_CHECKS = 1;
