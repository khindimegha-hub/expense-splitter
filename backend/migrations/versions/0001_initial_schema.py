"""initial schema with integer paise money

Revision ID: 0001
Revises: 
Create Date: 2026-12-08 13:42:14.526847

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = '0001'
down_revision = None
branch_labels = None
depends_on = None


def upgrade():
    op.create_table('groups',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('name', sa.String(length=100), nullable=False),
    sa.Column('created_at', sa.DateTime(), nullable=False),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_groups'))
    )
    op.create_table('members',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('name', sa.String(length=100), nullable=False),
    sa.Column('group_id', sa.Integer(), nullable=False),
    sa.ForeignKeyConstraint(['group_id'], ['groups.id'], name=op.f('fk_members_group_id_groups')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_members'))
    )
    with op.batch_alter_table('members', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_members_group_id'), ['group_id'], unique=False)

    op.create_table('expenses',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('description', sa.String(length=200), nullable=False),
    sa.Column('amount_paise', sa.BigInteger(), nullable=False),
    sa.Column('paid_by_id', sa.Integer(), nullable=False),
    sa.Column('group_id', sa.Integer(), nullable=False),
    sa.Column('created_at', sa.DateTime(), nullable=False),
    sa.CheckConstraint('amount_paise > 0', name=op.f('ck_expenses_amount_positive')),
    sa.ForeignKeyConstraint(['group_id'], ['groups.id'], name=op.f('fk_expenses_group_id_groups')),
    sa.ForeignKeyConstraint(['paid_by_id'], ['members.id'], name=op.f('fk_expenses_paid_by_id_members')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_expenses'))
    )
    with op.batch_alter_table('expenses', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_expenses_group_id'), ['group_id'], unique=False)

    op.create_table('expense_splits',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('expense_id', sa.Integer(), nullable=False),
    sa.Column('member_id', sa.Integer(), nullable=False),
    sa.Column('share_paise', sa.BigInteger(), nullable=False),
    sa.CheckConstraint('share_paise >= 0', name=op.f('ck_expense_splits_share_non_negative')),
    sa.ForeignKeyConstraint(['expense_id'], ['expenses.id'], name=op.f('fk_expense_splits_expense_id_expenses')),
    sa.ForeignKeyConstraint(['member_id'], ['members.id'], name=op.f('fk_expense_splits_member_id_members')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_expense_splits')),
    sa.UniqueConstraint('expense_id', 'member_id', name='uq_expense_splits_expense_member')
    )
    with op.batch_alter_table('expense_splits', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_expense_splits_expense_id'), ['expense_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_expense_splits_member_id'), ['member_id'], unique=False)



def downgrade():
    with op.batch_alter_table('expense_splits', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_expense_splits_member_id'))
        batch_op.drop_index(batch_op.f('ix_expense_splits_expense_id'))

    op.drop_table('expense_splits')
    with op.batch_alter_table('expenses', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_expenses_group_id'))

    op.drop_table('expenses')
    with op.batch_alter_table('members', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_members_group_id'))

    op.drop_table('members')
    op.drop_table('groups')
