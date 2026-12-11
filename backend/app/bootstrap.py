import argparse
from getpass import getpass

from pydantic import ValidationError
from sqlalchemy import select

from app.api.common import ApiError
from app.db import SessionLocal
from app.models import Role, User, UserRole
from app.schemas import AccountCreate
from app.services.accounts import create_account


def main():
    parser = argparse.ArgumentParser(description="Create the first StockFlow administrator")
    parser.add_argument("--username", default="admin")
    parser.add_argument("--display-name", default="系统管理员")
    args = parser.parse_args()
    with SessionLocal() as db:
        if db.get(Role, "admin", with_for_update=True) is None:
            parser.exit(1, "请先执行 Alembic 数据库迁移。\n")
        exists = db.scalar(select(User.id).join(UserRole).where(UserRole.role_code == "admin").limit(1))
        if exists:
            parser.exit(1, "已存在管理员。请在用户管理中新增员工账号。\n")

        password = getpass("管理员密码（至少 12 位）: ")
        if password != getpass("再次输入密码: "):
            parser.exit(1, "两次输入的密码不一致。\n")
        try:
            data = AccountCreate(
                username=args.username, display_name=args.display_name, password=password,
                role_codes=["admin"], primary_role_code="admin",
            )
            account = create_account(db, data, None)
        except (ApiError, ValidationError):
            parser.exit(1, "创建失败。请检查用户名和密码是否符合要求。\n")
        print(f"管理员 {account.username} 创建成功。")


if __name__ == "__main__":
    main()
