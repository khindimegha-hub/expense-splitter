"""add users and group ownership

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-08 13:45:22.263163

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = '0002'
down_revision = '0001'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table('users',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('email', sa.String(length=255), nullable=False),
    sa.Column('name', sa.String(length=100), nullable=False),
    sa.Column('password_hash', sa.String(length=255), nullable=False),
    sa.Column('created_at', sa.DateTime(), nullable=False),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_users')),
    sa.UniqueConstraint('email', name=op.f('uq_users_email'))
    )
    with op.batch_alter_table('groups', schema=None) as batch_op:
        batch_op.add_column(sa.Column('owner_id', sa.Integer(), nullable=True))
        batch_op.create_index(batch_op.f('ix_groups_owner_id'), ['owner_id'], unique=False)
        batch_op.create_foreign_key(batch_op.f('fk_groups_owner_id_users'), 'users', ['owner_id'], ['id'])

    with op.batch_alter_table('members', schema=None) as batch_op:
        batch_op.add_column(sa.Column('user_id', sa.Integer(), nullable=True))
        batch_op.create_index(batch_op.f('ix_members_user_id'), ['user_id'], unique=False)
        batch_op.create_unique_constraint('uq_members_group_user', ['group_id', 'user_id'])
        batch_op.create_foreign_key(batch_op.f('fk_members_user_id_users'), 'users', ['user_id'], ['id'])



def downgrade():
    with op.batch_alter_table('members', schema=None) as batch_op:
        batch_op.drop_constraint(batch_op.f('fk_members_user_id_users'), type_='foreignkey')
        batch_op.drop_constraint('uq_members_group_user', type_='unique')
        batch_op.drop_index(batch_op.f('ix_members_user_id'))
        batch_op.drop_column('user_id')

    with op.batch_alter_table('groups', schema=None) as batch_op:
        batch_op.drop_constraint(batch_op.f('fk_groups_owner_id_users'), type_='foreignkey')
        batch_op.drop_index(batch_op.f('ix_groups_owner_id'))
        batch_op.drop_column('owner_id')

    op.drop_table('users')
