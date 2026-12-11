from typing import Literal

RoleCode = Literal["admin", "purchasing", "sales", "warehouse"]

ROLE_NAMES = {
    "admin": "管理员",
    "purchasing": "采购",
    "sales": "销售",
    "warehouse": "仓库",
}

ROLE_PERMISSIONS = {
    "admin": frozenset({
        "products:read", "products:write", "suppliers:read", "suppliers:write",
        "product_requests:read", "product_requests:review",
        "inventory:read", "inventory:opening", "users:manage", "audit:read",
        "inventory:adjust", "purchase:read", "purchase:write", "purchase:post",
        "sales:read", "sales:write", "sales:post",
        "reports:read",
        "internal_issues:submit", "internal_issues:post",
    }),
    "purchasing": frozenset({
        "products:read", "suppliers:read", "suppliers:write", "inventory:read", "purchase:read", "purchase:write",
        "product_requests:read", "product_requests:submit",
        "internal_issues:submit",
    }),
    "sales": frozenset({"products:read", "inventory:read", "sales:read", "sales:write", "internal_issues:submit"}),
    "warehouse": frozenset({
        "products:read", "inventory:read", "inventory:opening", "inventory:adjust",
        "purchase:read", "purchase:post",
        "sales:read", "sales:post",
        "internal_issues:submit", "internal_issues:post",
    }),
}
