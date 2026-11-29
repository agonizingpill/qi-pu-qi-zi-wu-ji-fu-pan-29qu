from contextlib import contextmanager

from sqlalchemy import MetaData, create_engine, inspect, text

from core.config import DATABASE_URL

metadata = MetaData()
engine = create_engine(DATABASE_URL, pool_pre_ping=True)


@contextmanager
def transaction():
    with engine.begin() as conn:
        yield conn


def ensure_schema():
    """create_all does not alter existing tables; add late columns once."""
    metadata.create_all(engine)
    wanted = {'referee_flags': {'model_version': 'VARCHAR(64)'}}
    inspector = inspect(engine)
    with engine.begin() as conn:
        for table, columns in wanted.items():
            present = {column['name'] for column in inspector.get_columns(table)}
            for name, ddl in columns.items():
                if name not in present:
                    conn.execute(text(f'ALTER TABLE {table} ADD COLUMN {name} {ddl}'))
