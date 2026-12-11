"""Schéma initial : toutes les tables de la plateforme.

Revision ID: 0001
Revises: -
Create Date: 2026-11-25 23:03:02.265300
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

tone_enum = postgresql.ENUM(
    "professionnel", "emotionnel", "humoristique", "commercial", name="tone", create_type=False
)
objective_enum = postgresql.ENUM(
    "notoriete", "engagement", "conversion", "fidelisation", name="objective", create_type=False
)
calendar_status_enum = postgresql.ENUM(
    "draft", "validated", "scheduled", "published", name="calendar_status", create_type=False
)
ENUMS = (tone_enum, objective_enum, calendar_status_enum)

# contents.current_version_id <-> content_versions.content_id forment un cycle :
# cette clé étrangère est ajoutée une fois les deux tables créées.
CURRENT_VERSION_FK = "fk_contents_current_version_id_content_versions"


def upgrade() -> None:
    bind = op.get_bind()
    for enum in ENUMS:
        enum.create(bind, checkfirst=True)

    op.create_table('users',
    sa.Column('id', sa.UUID(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('email', sa.String(length=320), nullable=False),
    sa.Column('password_hash', sa.String(length=255), nullable=False),
    sa.Column('full_name', sa.String(length=120), nullable=False),
    sa.Column('role', sa.String(length=30), server_default='user', nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_users'))
    )
    op.create_index(op.f('ix_users_email'), 'users', ['email'], unique=True)
    op.create_table('brands',
    sa.Column('id', sa.UUID(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('owner_id', sa.UUID(), nullable=False),
    sa.Column('name', sa.String(length=120), nullable=False),
    sa.Column('sector', sa.String(length=120), server_default='', nullable=False),
    sa.Column('description', sa.Text(), server_default='', nullable=False),
    sa.Column('tone', tone_enum, nullable=False),
    sa.Column('languages', postgresql.ARRAY(sa.String()), server_default='{}', nullable=False),
    sa.Column('objectives', postgresql.ARRAY(sa.String()), server_default='{}', nullable=False),
    sa.Column('brand_guidelines', postgresql.JSONB(astext_type=sa.Text()), server_default='{}', nullable=False),
    sa.Column('brand_brief', sa.Text(), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['owner_id'], ['users.id'], name=op.f('fk_brands_owner_id_users'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_brands'))
    )
    op.create_index(op.f('ix_brands_owner_id'), 'brands', ['owner_id'], unique=False)
    op.create_table('llm_calls',
    sa.Column('id', sa.UUID(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('user_id', sa.UUID(), nullable=True),
    sa.Column('task', sa.String(length=50), nullable=False),
    sa.Column('model', sa.String(length=100), nullable=False),
    sa.Column('prompt_tokens', sa.Integer(), server_default='0', nullable=False),
    sa.Column('completion_tokens', sa.Integer(), server_default='0', nullable=False),
    sa.Column('latency_ms', sa.Integer(), server_default='0', nullable=False),
    sa.Column('cost', sa.Numeric(precision=12, scale=6), server_default='0', nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], name=op.f('fk_llm_calls_user_id_users'), ondelete='SET NULL'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_llm_calls'))
    )
    op.create_index(op.f('ix_llm_calls_user_id'), 'llm_calls', ['user_id'], unique=False)
    op.create_table('audiences',
    sa.Column('id', sa.UUID(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('brand_id', sa.UUID(), nullable=False),
    sa.Column('label', sa.String(length=120), nullable=False),
    sa.Column('age_min', sa.Integer(), nullable=False),
    sa.Column('age_max', sa.Integer(), nullable=False),
    sa.Column('interests', postgresql.ARRAY(sa.String()), server_default='{}', nullable=False),
    sa.Column('needs', postgresql.ARRAY(sa.String()), server_default='{}', nullable=False),
    sa.ForeignKeyConstraint(['brand_id'], ['brands.id'], name=op.f('fk_audiences_brand_id_brands'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_audiences'))
    )
    op.create_index(op.f('ix_audiences_brand_id'), 'audiences', ['brand_id'], unique=False)
    op.create_table('campaigns',
    sa.Column('id', sa.UUID(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('brand_id', sa.UUID(), nullable=False),
    sa.Column('name', sa.String(length=160), nullable=False),
    sa.Column('objective', objective_enum, nullable=False),
    sa.Column('start_date', sa.Date(), nullable=True),
    sa.Column('end_date', sa.Date(), nullable=True),
    sa.Column('status', sa.String(length=30), server_default='draft', nullable=False),
    sa.ForeignKeyConstraint(['brand_id'], ['brands.id'], name=op.f('fk_campaigns_brand_id_brands'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_campaigns'))
    )
    op.create_index(op.f('ix_campaigns_brand_id'), 'campaigns', ['brand_id'], unique=False)
    op.create_table('products',
    sa.Column('id', sa.UUID(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('brand_id', sa.UUID(), nullable=False),
    sa.Column('name', sa.String(length=160), nullable=False),
    sa.Column('description', sa.Text(), server_default='', nullable=False),
    sa.Column('benefits', postgresql.ARRAY(sa.String()), server_default='{}', nullable=False),
    sa.Column('price', sa.Numeric(precision=12, scale=2), nullable=True),
    sa.ForeignKeyConstraint(['brand_id'], ['brands.id'], name=op.f('fk_products_brand_id_brands'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_products'))
    )
    op.create_index(op.f('ix_products_brand_id'), 'products', ['brand_id'], unique=False)
    op.create_table('briefs',
    sa.Column('id', sa.UUID(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('campaign_id', sa.UUID(), nullable=True),
    sa.Column('brand_id', sa.UUID(), nullable=False),
    sa.Column('product_id', sa.UUID(), nullable=True),
    sa.Column('audience_id', sa.UUID(), nullable=True),
    sa.Column('objective', objective_enum, nullable=False),
    sa.Column('platforms', postgresql.ARRAY(sa.String()), server_default='{}', nullable=False),
    sa.Column('language', sa.String(length=10), nullable=False),
    sa.Column('content_type', sa.String(length=50), nullable=False),
    sa.Column('extra_instructions', sa.Text(), nullable=True),
    sa.ForeignKeyConstraint(['audience_id'], ['audiences.id'], name=op.f('fk_briefs_audience_id_audiences'), ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['brand_id'], ['brands.id'], name=op.f('fk_briefs_brand_id_brands'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['campaign_id'], ['campaigns.id'], name=op.f('fk_briefs_campaign_id_campaigns'), ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['product_id'], ['products.id'], name=op.f('fk_briefs_product_id_products'), ondelete='SET NULL'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_briefs'))
    )
    op.create_index(op.f('ix_briefs_audience_id'), 'briefs', ['audience_id'], unique=False)
    op.create_index(op.f('ix_briefs_brand_id'), 'briefs', ['brand_id'], unique=False)
    op.create_index(op.f('ix_briefs_campaign_id'), 'briefs', ['campaign_id'], unique=False)
    op.create_index(op.f('ix_briefs_product_id'), 'briefs', ['product_id'], unique=False)
    op.create_table('contents',
    sa.Column('id', sa.UUID(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('brief_id', sa.UUID(), nullable=False),
    sa.Column('platform', sa.String(length=50), nullable=False),
    sa.Column('content_type', sa.String(length=50), nullable=False),
    sa.Column('variant_type', sa.String(length=50), nullable=True),
    sa.Column('title', sa.String(length=255), server_default='', nullable=False),
    sa.Column('current_version_id', sa.UUID(), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['brief_id'], ['briefs.id'], name=op.f('fk_contents_brief_id_briefs'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_contents'))
    )
    op.create_index(op.f('ix_contents_brief_id'), 'contents', ['brief_id'], unique=False)
    op.create_index(op.f('ix_contents_current_version_id'), 'contents', ['current_version_id'], unique=False)
    op.create_table('calendar_entries',
    sa.Column('id', sa.UUID(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('content_id', sa.UUID(), nullable=False),
    sa.Column('scheduled_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('platform', sa.String(length=50), nullable=False),
    sa.Column('status', calendar_status_enum, server_default='draft', nullable=False),
    sa.Column('pillar', sa.String(length=80), nullable=True),
    sa.ForeignKeyConstraint(['content_id'], ['contents.id'], name=op.f('fk_calendar_entries_content_id_contents'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_calendar_entries'))
    )
    op.create_index(op.f('ix_calendar_entries_content_id'), 'calendar_entries', ['content_id'], unique=False)
    op.create_table('content_versions',
    sa.Column('id', sa.UUID(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('content_id', sa.UUID(), nullable=False),
    sa.Column('version_no', sa.Integer(), nullable=False),
    sa.Column('body', sa.Text(), nullable=False),
    sa.Column('cta', sa.String(length=255), nullable=True),
    sa.Column('hashtags', postgresql.JSONB(astext_type=sa.Text()), server_default='[]', nullable=False),
    sa.Column('keywords', postgresql.JSONB(astext_type=sa.Text()), server_default='[]', nullable=False),
    sa.Column('source', sa.String(length=30), nullable=False),
    sa.Column('llm_call_id', sa.UUID(), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['content_id'], ['contents.id'], name=op.f('fk_content_versions_content_id_contents'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['llm_call_id'], ['llm_calls.id'], name=op.f('fk_content_versions_llm_call_id_llm_calls'), ondelete='SET NULL'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_content_versions')),
    sa.UniqueConstraint('content_id', 'version_no', name=op.f('uq_content_versions_content_id'))
    )
    op.create_index(op.f('ix_content_versions_content_id'), 'content_versions', ['content_id'], unique=False)
    op.create_index(op.f('ix_content_versions_llm_call_id'), 'content_versions', ['llm_call_id'], unique=False)
    op.create_foreign_key(
        op.f(CURRENT_VERSION_FK), 'contents', 'content_versions',
        ['current_version_id'], ['id'], ondelete='SET NULL',
    )
    op.create_table('performance_metrics',
    sa.Column('id', sa.UUID(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('content_id', sa.UUID(), nullable=False),
    sa.Column('date', sa.Date(), nullable=False),
    sa.Column('impressions', sa.Integer(), server_default='0', nullable=False),
    sa.Column('reach', sa.Integer(), server_default='0', nullable=False),
    sa.Column('clicks', sa.Integer(), server_default='0', nullable=False),
    sa.Column('likes', sa.Integer(), server_default='0', nullable=False),
    sa.Column('comments', sa.Integer(), server_default='0', nullable=False),
    sa.Column('shares', sa.Integer(), server_default='0', nullable=False),
    sa.Column('source', sa.String(length=50), nullable=False),
    sa.ForeignKeyConstraint(['content_id'], ['contents.id'], name=op.f('fk_performance_metrics_content_id_contents'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_performance_metrics'))
    )
    op.create_index(op.f('ix_performance_metrics_content_id'), 'performance_metrics', ['content_id'], unique=False)
    op.create_table('quality_scores',
    sa.Column('id', sa.UUID(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('version_id', sa.UUID(), nullable=False),
    sa.Column('total', sa.Numeric(precision=5, scale=2), nullable=False),
    sa.Column('criteria', postgresql.JSONB(astext_type=sa.Text()), server_default='{}', nullable=False),
    sa.Column('rubric_version', sa.String(length=20), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['version_id'], ['content_versions.id'], name=op.f('fk_quality_scores_version_id_content_versions'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_quality_scores'))
    )
    op.create_index(op.f('ix_quality_scores_version_id'), 'quality_scores', ['version_id'], unique=False)
    op.create_table('recommendations',
    sa.Column('id', sa.UUID(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('version_id', sa.UUID(), nullable=False),
    sa.Column('category', sa.String(length=50), nullable=False),
    sa.Column('message', sa.Text(), nullable=False),
    sa.Column('severity', sa.String(length=20), nullable=False),
    sa.Column('applied', sa.Boolean(), server_default='false', nullable=False),
    sa.ForeignKeyConstraint(['version_id'], ['content_versions.id'], name=op.f('fk_recommendations_version_id_content_versions'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_recommendations'))
    )
    op.create_index(op.f('ix_recommendations_version_id'), 'recommendations', ['version_id'], unique=False)
    op.create_table('visuals',
    sa.Column('id', sa.UUID(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('version_id', sa.UUID(), nullable=False),
    sa.Column('prompt', sa.Text(), nullable=False),
    sa.Column('format', sa.String(length=30), nullable=False),
    sa.Column('image_url', sa.Text(), nullable=True),
    sa.Column('provider', sa.String(length=50), nullable=True),
    sa.Column('status', sa.String(length=30), server_default='pending', nullable=False),
    sa.ForeignKeyConstraint(['version_id'], ['content_versions.id'], name=op.f('fk_visuals_version_id_content_versions'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_visuals'))
    )
    op.create_index(op.f('ix_visuals_version_id'), 'visuals', ['version_id'], unique=False)


def downgrade() -> None:
    op.drop_constraint(op.f(CURRENT_VERSION_FK), 'contents', type_='foreignkey')
    op.drop_index(op.f('ix_visuals_version_id'), table_name='visuals')
    op.drop_table('visuals')
    op.drop_index(op.f('ix_recommendations_version_id'), table_name='recommendations')
    op.drop_table('recommendations')
    op.drop_index(op.f('ix_quality_scores_version_id'), table_name='quality_scores')
    op.drop_table('quality_scores')
    op.drop_index(op.f('ix_performance_metrics_content_id'), table_name='performance_metrics')
    op.drop_table('performance_metrics')
    op.drop_index(op.f('ix_content_versions_llm_call_id'), table_name='content_versions')
    op.drop_index(op.f('ix_content_versions_content_id'), table_name='content_versions')
    op.drop_table('content_versions')
    op.drop_index(op.f('ix_calendar_entries_content_id'), table_name='calendar_entries')
    op.drop_table('calendar_entries')
    op.drop_index(op.f('ix_contents_current_version_id'), table_name='contents')
    op.drop_index(op.f('ix_contents_brief_id'), table_name='contents')
    op.drop_table('contents')
    op.drop_index(op.f('ix_briefs_product_id'), table_name='briefs')
    op.drop_index(op.f('ix_briefs_campaign_id'), table_name='briefs')
    op.drop_index(op.f('ix_briefs_brand_id'), table_name='briefs')
    op.drop_index(op.f('ix_briefs_audience_id'), table_name='briefs')
    op.drop_table('briefs')
    op.drop_index(op.f('ix_products_brand_id'), table_name='products')
    op.drop_table('products')
    op.drop_index(op.f('ix_campaigns_brand_id'), table_name='campaigns')
    op.drop_table('campaigns')
    op.drop_index(op.f('ix_audiences_brand_id'), table_name='audiences')
    op.drop_table('audiences')
    op.drop_index(op.f('ix_llm_calls_user_id'), table_name='llm_calls')
    op.drop_table('llm_calls')
    op.drop_index(op.f('ix_brands_owner_id'), table_name='brands')
    op.drop_table('brands')
    op.drop_index(op.f('ix_users_email'), table_name='users')
    op.drop_table('users')

    bind = op.get_bind()
    for enum in ENUMS:
        enum.drop(bind, checkfirst=True)
