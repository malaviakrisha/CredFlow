"""Initial CredFlow relational schema with all 14 tables, enums, constraints, and indexes.

Revision ID: 0001_initial_credflow_schema
Revises: 
Create Date: 2026-10-31 16:15:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = '0001_initial_credflow_schema'
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # PostgreSQL 13+ provides gen_random_uuid() in core; no extension setup needed.

    # 1. Enums
    project_status = postgresql.ENUM('draft', 'active', 'on_hold', 'completed', 'cancelled', name='project_status')
    project_status.create(op.get_bind(), checkfirst=True)

    invoice_status = postgresql.ENUM('draft', 'issued', 'disputed', 'cancelled', 'written_off', name='invoice_status')
    invoice_status.create(op.get_bind(), checkfirst=True)

    expense_category = postgresql.ENUM(
        'subcontractor', 'software_license', 'hosting_cloud', 'equipment',
        'marketing', 'travel', 'office_supplies', 'other',
        name='expense_category'
    )
    expense_category.create(op.get_bind(), checkfirst=True)

    expense_status = postgresql.ENUM('incurred', 'paid', 'partially_paid', 'cancelled', name='expense_status')
    expense_status.create(op.get_bind(), checkfirst=True)

    document_status = postgresql.ENUM(
        'uploaded', 'queued', 'processing', 'needs_review', 'confirmed', 'failed', 'rejected',
        name='document_status'
    )
    document_status.create(op.get_bind(), checkfirst=True)

    # 2. Users Table
    op.create_table(
        'users',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text('gen_random_uuid()')),
        sa.Column('email', sa.String(length=255), nullable=False),
        sa.Column('password_hash', sa.String(length=255), nullable=False),
        sa.Column('full_name', sa.String(length=100), nullable=False),
        sa.Column('default_currency', sa.String(length=3), server_default='INR', nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint('email', name='uq_users_email'),
    )
    op.create_index('idx_users_email', 'users', ['email'])

    # 3. Clients Table
    op.create_table(
        'clients',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text('gen_random_uuid()')),
        sa.Column('user_id', postgresql.UUID(as_uuid=True), sa.ForeignKey('users.id', ondelete='RESTRICT'), nullable=False),
        sa.Column('name', sa.String(length=150), nullable=False),
        sa.Column('email', sa.String(length=255), nullable=True),
        sa.Column('phone', sa.String(length=50), nullable=True),
        sa.Column('billing_address', sa.Text(), nullable=True),
        sa.Column('is_archived', sa.Boolean(), server_default='false', nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint('user_id', 'name', name='uq_user_client_name'),
    )
    op.create_index('idx_clients_user_id', 'clients', ['user_id'])
    op.create_index('idx_clients_archived', 'clients', ['user_id', 'is_archived'])

    # 4. Projects Table
    op.create_table(
        'projects',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text('gen_random_uuid()')),
        sa.Column('user_id', postgresql.UUID(as_uuid=True), sa.ForeignKey('users.id', ondelete='RESTRICT'), nullable=False),
        sa.Column('client_id', postgresql.UUID(as_uuid=True), sa.ForeignKey('clients.id', ondelete='RESTRICT'), nullable=False),
        sa.Column('name', sa.String(length=200), nullable=False),
        sa.Column('description', sa.Text(), nullable=True),
        sa.Column('contract_value', sa.Numeric(14, 2), server_default='0.00', nullable=False),
        sa.Column('estimated_remaining_costs', sa.Numeric(14, 2), server_default='0.00', nullable=False),
        sa.Column('currency', sa.String(length=3), server_default='INR', nullable=False),
        sa.Column('status', postgresql.ENUM('draft', 'active', 'on_hold', 'completed', 'cancelled', name='project_status', create_type=False), server_default='active', nullable=False),
        sa.Column('start_date', sa.Date(), nullable=True),
        sa.Column('end_date', sa.Date(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint('contract_value >= 0', name='chk_contract_value_positive'),
        sa.CheckConstraint('estimated_remaining_costs >= 0', name='chk_est_costs_positive'),
    )
    op.create_index('idx_projects_user_id', 'projects', ['user_id'])
    op.create_index('idx_projects_client_id', 'projects', ['client_id'])
    op.create_index('idx_projects_status', 'projects', ['user_id', 'status'])

    # 5. Invoices Table
    op.create_table(
        'invoices',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text('gen_random_uuid()')),
        sa.Column('user_id', postgresql.UUID(as_uuid=True), sa.ForeignKey('users.id', ondelete='RESTRICT'), nullable=False),
        sa.Column('project_id', postgresql.UUID(as_uuid=True), sa.ForeignKey('projects.id', ondelete='RESTRICT'), nullable=False),
        sa.Column('client_id', postgresql.UUID(as_uuid=True), sa.ForeignKey('clients.id', ondelete='RESTRICT'), nullable=False),
        sa.Column('invoice_number', sa.String(length=100), nullable=False),
        sa.Column('issue_date', sa.Date(), nullable=False),
        sa.Column('due_date', sa.Date(), nullable=False),
        sa.Column('subtotal', sa.Numeric(14, 2), server_default='0.00', nullable=False),
        sa.Column('tax_amount', sa.Numeric(14, 2), server_default='0.00', nullable=False),
        sa.Column('total_amount', sa.Numeric(14, 2), nullable=False),
        sa.Column('status', postgresql.ENUM('draft', 'issued', 'disputed', 'cancelled', 'written_off', name='invoice_status', create_type=False), server_default='issued', nullable=False),
        sa.Column('currency', sa.String(length=3), server_default='INR', nullable=False),
        sa.Column('notes', sa.Text(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint('user_id', 'invoice_number', name='uq_user_invoice_number'),
        sa.CheckConstraint('subtotal >= 0', name='chk_subtotal_positive'),
        sa.CheckConstraint('tax_amount >= 0', name='chk_tax_positive'),
        sa.CheckConstraint('total_amount >= 0', name='chk_total_positive'),
        sa.CheckConstraint('due_date >= issue_date', name='chk_due_date_after_issue'),
    )
    op.create_index('idx_invoices_user_id', 'invoices', ['user_id'])
    op.create_index('idx_invoices_project_id', 'invoices', ['project_id'])
    op.create_index('idx_invoices_client_id', 'invoices', ['client_id'])
    op.create_index('idx_invoices_due_date', 'invoices', ['due_date'])

    # 6. Invoice Items Table
    op.create_table(
        'invoice_items',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text('gen_random_uuid()')),
        sa.Column('invoice_id', postgresql.UUID(as_uuid=True), sa.ForeignKey('invoices.id', ondelete='CASCADE'), nullable=False),
        sa.Column('description', sa.Text(), nullable=False),
        sa.Column('quantity', sa.Numeric(10, 2), server_default='1.00', nullable=False),
        sa.Column('unit_price', sa.Numeric(14, 2), nullable=False),
        sa.Column('tax_rate', sa.Numeric(5, 2), server_default='0.00', nullable=False),
        sa.Column('total_amount', sa.Numeric(14, 2), nullable=False),
        sa.CheckConstraint('quantity > 0', name='chk_qty_positive'),
        sa.CheckConstraint('unit_price >= 0', name='chk_unit_price_positive'),
        sa.CheckConstraint('total_amount >= 0', name='chk_item_total_positive'),
    )
    op.create_index('idx_invoice_items_invoice_id', 'invoice_items', ['invoice_id'])

    # 7. Payments Table
    op.create_table(
        'payments',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text('gen_random_uuid()')),
        sa.Column('user_id', postgresql.UUID(as_uuid=True), sa.ForeignKey('users.id', ondelete='RESTRICT'), nullable=False),
        sa.Column('client_id', postgresql.UUID(as_uuid=True), sa.ForeignKey('clients.id', ondelete='RESTRICT'), nullable=False),
        sa.Column('amount', sa.Numeric(14, 2), nullable=False),
        sa.Column('payment_date', sa.Date(), nullable=False),
        sa.Column('payment_method', sa.String(length=50), nullable=True),
        sa.Column('reference_number', sa.String(length=100), nullable=True),
        sa.Column('currency', sa.String(length=3), server_default='INR', nullable=False),
        sa.Column('notes', sa.Text(), nullable=True),
        sa.Column('idempotency_key', sa.String(length=100), unique=True, nullable=True),
        sa.Column('is_reversed', sa.Boolean(), server_default='false', nullable=False),
        sa.Column('reversed_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint('amount > 0', name='chk_payment_amount_positive'),
    )
    op.create_index('idx_payments_user_id', 'payments', ['user_id'])
    op.create_index('idx_payments_client_id', 'payments', ['client_id'])
    op.create_index('idx_payments_date', 'payments', ['payment_date'])

    # 8. Payment Allocations Table
    op.create_table(
        'payment_allocations',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text('gen_random_uuid()')),
        sa.Column('payment_id', postgresql.UUID(as_uuid=True), sa.ForeignKey('payments.id', ondelete='RESTRICT'), nullable=False),
        sa.Column('invoice_id', postgresql.UUID(as_uuid=True), sa.ForeignKey('invoices.id', ondelete='RESTRICT'), nullable=False),
        sa.Column('allocated_amount', sa.Numeric(14, 2), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint('payment_id', 'invoice_id', name='uq_payment_invoice'),
        sa.CheckConstraint('allocated_amount > 0', name='chk_allocated_amount_positive'),
    )
    op.create_index('idx_allocations_payment_id', 'payment_allocations', ['payment_id'])
    op.create_index('idx_allocations_invoice_id', 'payment_allocations', ['invoice_id'])

    # 9. Expenses Table
    op.create_table(
        'expenses',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text('gen_random_uuid()')),
        sa.Column('user_id', postgresql.UUID(as_uuid=True), sa.ForeignKey('users.id', ondelete='RESTRICT'), nullable=False),
        sa.Column('vendor_name', sa.String(length=150), nullable=False),
        sa.Column('category', postgresql.ENUM('subcontractor', 'software_license', 'hosting_cloud', 'equipment', 'marketing', 'travel', 'office_supplies', 'other', name='expense_category', create_type=False), server_default='other', nullable=False),
        sa.Column('description', sa.Text(), nullable=True),
        sa.Column('total_amount', sa.Numeric(14, 2), nullable=False),
        sa.Column('currency', sa.String(length=3), server_default='INR', nullable=False),
        sa.Column('incurred_date', sa.Date(), nullable=False),
        sa.Column('status', postgresql.ENUM('incurred', 'paid', 'partially_paid', 'cancelled', name='expense_status', create_type=False), server_default='incurred', nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint('total_amount > 0', name='chk_expense_total_positive'),
    )
    op.create_index('idx_expenses_user_id', 'expenses', ['user_id'])
    op.create_index('idx_expenses_incurred_date', 'expenses', ['incurred_date'])

    # 10. Expense Allocations Table
    op.create_table(
        'expense_allocations',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text('gen_random_uuid()')),
        sa.Column('expense_id', postgresql.UUID(as_uuid=True), sa.ForeignKey('expenses.id', ondelete='CASCADE'), nullable=False),
        sa.Column('project_id', postgresql.UUID(as_uuid=True), sa.ForeignKey('projects.id', ondelete='RESTRICT'), nullable=False),
        sa.Column('allocated_amount', sa.Numeric(14, 2), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint('expense_id', 'project_id', name='uq_expense_project'),
        sa.CheckConstraint('allocated_amount > 0', name='chk_exp_allocated_positive'),
    )
    op.create_index('idx_exp_alloc_expense_id', 'expense_allocations', ['expense_id'])
    op.create_index('idx_exp_alloc_project_id', 'expense_allocations', ['project_id'])

    # 11. Expense Payments Table
    op.create_table(
        'expense_payments',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text('gen_random_uuid()')),
        sa.Column('expense_id', postgresql.UUID(as_uuid=True), sa.ForeignKey('expenses.id', ondelete='RESTRICT'), nullable=False),
        sa.Column('amount', sa.Numeric(14, 2), nullable=False),
        sa.Column('paid_date', sa.Date(), nullable=False),
        sa.Column('payment_method', sa.String(length=50), nullable=True),
        sa.Column('reference_number', sa.String(length=100), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint('amount > 0', name='chk_exp_paid_positive'),
    )
    op.create_index('idx_exp_payments_expense_id', 'expense_payments', ['expense_id'])

    # 12. Documents Table
    op.create_table(
        'documents',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text('gen_random_uuid()')),
        sa.Column('user_id', postgresql.UUID(as_uuid=True), sa.ForeignKey('users.id', ondelete='RESTRICT'), nullable=False),
        sa.Column('storage_path', sa.String(length=500), nullable=False),
        sa.Column('original_filename', sa.String(length=255), nullable=False),
        sa.Column('file_size_bytes', sa.BigInteger(), nullable=False),
        sa.Column('mime_type', sa.String(length=100), nullable=False),
        sa.Column('sha256_hash', sa.String(length=64), nullable=False),
        sa.Column('status', postgresql.ENUM('uploaded', 'queued', 'processing', 'needs_review', 'confirmed', 'failed', 'rejected', name='document_status', create_type=False), server_default='uploaded', nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index('idx_documents_user_id', 'documents', ['user_id'])
    op.create_index('idx_documents_hash', 'documents', ['user_id', 'sha256_hash'])

    # 13. Document Extractions Table
    op.create_table(
        'document_extractions',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text('gen_random_uuid()')),
        sa.Column('document_id', postgresql.UUID(as_uuid=True), sa.ForeignKey('documents.id', ondelete='CASCADE'), nullable=False),
        sa.Column('extracted_data', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column('warnings', postgresql.JSONB(astext_type=sa.Text()), server_default='[]', nullable=False),
        sa.Column('confidence_score', sa.Numeric(5, 2), nullable=True),
        sa.Column('parser_version', sa.String(length=50), nullable=False),
        sa.Column('confirmed_target_type', sa.String(length=50), nullable=True),
        sa.Column('confirmed_target_id', postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column('confirmed_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index('idx_extractions_document_id', 'document_extractions', ['document_id'])

    # 14. Forecasts Table
    op.create_table(
        'forecasts',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text('gen_random_uuid()')),
        sa.Column('user_id', postgresql.UUID(as_uuid=True), sa.ForeignKey('users.id', ondelete='RESTRICT'), nullable=False),
        sa.Column('target_period', sa.String(length=7), nullable=False),
        sa.Column('predicted_receipts', sa.Numeric(14, 2), nullable=False),
        sa.Column('confidence_interval_low', sa.Numeric(14, 2), nullable=True),
        sa.Column('confidence_interval_high', sa.Numeric(14, 2), nullable=True),
        sa.Column('method', sa.String(length=50), server_default='moving_average_3', nullable=False),
        sa.Column('is_machine_learning', sa.Boolean(), server_default='false', nullable=False),
        sa.Column('history_months_used', sa.Integer(), server_default='0', nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint('predicted_receipts >= 0', name='chk_predicted_positive'),
    )
    op.create_index('idx_forecasts_user_period', 'forecasts', ['user_id', 'target_period'])

    # 15. Audit Events Table
    op.create_table(
        'audit_events',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text('gen_random_uuid()')),
        sa.Column('user_id', postgresql.UUID(as_uuid=True), sa.ForeignKey('users.id', ondelete='RESTRICT'), nullable=False),
        sa.Column('entity_name', sa.String(length=100), nullable=False),
        sa.Column('entity_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('action', sa.String(length=50), nullable=False),
        sa.Column('changes', postgresql.JSONB(astext_type=sa.Text()), server_default='{}', nullable=False),
        sa.Column('ip_address', sa.String(length=45), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index('idx_audit_user_entity', 'audit_events', ['user_id', 'entity_name', 'entity_id'])


def downgrade() -> None:
    # Drop tables in reverse order of dependencies
    op.drop_table('audit_events')
    op.drop_table('forecasts')
    op.drop_table('document_extractions')
    op.drop_table('documents')
    op.drop_table('expense_payments')
    op.drop_table('expense_allocations')
    op.drop_table('expenses')
    op.drop_table('payment_allocations')
    op.drop_table('payments')
    op.drop_table('invoice_items')
    op.drop_table('invoices')
    op.drop_table('projects')
    op.drop_table('clients')
    op.drop_table('users')

    # Drop enums
    op.execute('DROP TYPE IF EXISTS document_status CASCADE')
    op.execute('DROP TYPE IF EXISTS expense_status CASCADE')
    op.execute('DROP TYPE IF EXISTS expense_category CASCADE')
    op.execute('DROP TYPE IF EXISTS invoice_status CASCADE')
    op.execute('DROP TYPE IF EXISTS project_status CASCADE')

