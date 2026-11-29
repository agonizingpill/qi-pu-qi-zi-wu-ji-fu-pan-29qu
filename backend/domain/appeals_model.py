from sqlalchemy import CheckConstraint, Column, ForeignKey, Integer, JSON, String, Table, Text

from core.db import metadata


appeals = Table('appeals', metadata,
    Column('code', String(64), primary_key=True),
    Column('flag', String(160), ForeignKey('referee_flags.code'), nullable=False, unique=True),
    Column('status', String(32), nullable=False),
    Column('outcome', String(48), nullable=False),
    Column('detail', Text, nullable=False),
    Column('model_version', String(64), nullable=True),
    Column('source', JSON, nullable=False),
    Column('items', JSON, nullable=False),
    Column('candidates', JSON, nullable=False),
    Column('verified', JSON, nullable=False),
    Column('revision', Integer, nullable=False),
    Column('token', String(64), nullable=True),
    Column('min_changes', Integer, nullable=True),
    Column('combinations', JSON, nullable=True),
    CheckConstraint("status in ('open','closed','unrecomputable')"),
    CheckConstraint('revision >= 1'),
)
