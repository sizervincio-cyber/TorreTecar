"""segmentacao de mercado: correcoes manuais por cliente e historico imutavel

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-03 18:00:00

Reversível: o downgrade remove só estas duas tabelas; usuários, sessões, leads, OAuth e Fenatran não são tocados.
"""
from alembic import op
import sqlalchemy as sa

revision = '0004'
down_revision = '0003'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table('segmentacao_correcoes',
    sa.Column('raiz', sa.String(length=8), nullable=False),
    sa.Column('segmento', sa.String(length=40), nullable=False),
    sa.Column('observacao', sa.Text(), nullable=False),
    sa.Column('por', sa.String(length=120), nullable=False),
    sa.Column('em', sa.DateTime(timezone=True), nullable=False),
    sa.Column('versao', sa.Integer(), nullable=False),
    sa.PrimaryKeyConstraint('raiz')
    )
    op.create_table('segmentacao_historico',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('raiz', sa.String(length=8), nullable=False),
    sa.Column('acao', sa.String(length=10), nullable=False),
    sa.Column('segmento_anterior', sa.String(length=40), nullable=True),
    sa.Column('segmento_novo', sa.String(length=40), nullable=True),
    sa.Column('observacao', sa.Text(), nullable=False),
    sa.Column('usuario', sa.String(length=120), nullable=False),
    sa.Column('em', sa.DateTime(timezone=True), nullable=False),
    sa.CheckConstraint("acao IN ('definir','alterar','remover')", name='ck_segmentacao_historico_acao'),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_segmentacao_historico_raiz'), 'segmentacao_historico', ['raiz'], unique=False)
    op.create_index(op.f('ix_segmentacao_historico_em'), 'segmentacao_historico', ['em'], unique=False)


def downgrade() -> None:
    op.drop_index(op.f('ix_segmentacao_historico_em'), table_name='segmentacao_historico')
    op.drop_index(op.f('ix_segmentacao_historico_raiz'), table_name='segmentacao_historico')
    op.drop_table('segmentacao_historico')
    op.drop_table('segmentacao_correcoes')
