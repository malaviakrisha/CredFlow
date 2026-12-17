"""Scope payment retry keys and add vendor disbursement retry keys.

Schema-only; no ledger data or historical status changes.
"""
from alembic import op
import sqlalchemy as sa

revision = "0002_ledger_retry_keys"
down_revision = "0001_initial_credflow_schema"
branch_labels = None
depends_on = None

def upgrade():
    op.drop_constraint("payments_idempotency_key_key", "payments", type_="unique")
    op.create_unique_constraint("uq_payment_user_idempotency", "payments", ["user_id", "idempotency_key"])
    op.add_column("expense_payments", sa.Column("idempotency_key", sa.String(100), nullable=True))
    op.create_unique_constraint("uq_expense_payment_idempotency", "expense_payments", ["expense_id", "idempotency_key"])

def downgrade():
    op.drop_constraint("uq_expense_payment_idempotency", "expense_payments", type_="unique")
    op.drop_column("expense_payments", "idempotency_key")
    op.drop_constraint("uq_payment_user_idempotency", "payments", type_="unique")
    op.create_unique_constraint("payments_idempotency_key_key", "payments", ["idempotency_key"])
