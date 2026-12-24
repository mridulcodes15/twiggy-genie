"""Database connection. SQLite unless DATABASE_URL is set."""
from sqlalchemy import create_engine, event
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from .settings import DATABASE_URL

if DATABASE_URL.startswith("sqlite"):
    # SQLite refuses to share a connection across threads unless told otherwise.
    options = {"connect_args": {"check_same_thread": False}}
else:
    # On Vercel many copies of the app can run at once, each with its own pool. Neon's smallest database takes about
    # 105 direct connections, so a copy may use 5 at most. DECISIONS.md 126 has the sums.
    options = {
        "pool_size": 2,  # kept open between requests
        "max_overflow": 3,  # opened when it is busy, closed right after use
        "pool_timeout": 15,  # seconds a request waits for a free connection
        "pool_recycle": 240,  # replaced after 4 minutes, because Neon goes to sleep after 5 and drops them
        "connect_args": {"connect_timeout": 10},
    }

# pool_pre_ping: test each connection before using it, in case the other side has closed it.
engine = create_engine(DATABASE_URL, pool_pre_ping=True, **options)
SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)


@event.listens_for(engine, "connect")
def free_forgotten_locks(connection, _record):
    """Vercel can freeze or stop a copy of the app halfway through a transaction, while it holds a user's lock.
    After 30 seconds of silence, Postgres then undoes that transaction, and the user can go on."""
    if engine.dialect.name == "postgresql":
        connection.execute("SET idle_in_transaction_session_timeout = '30s'")
        connection.commit()


class Base(DeclarativeBase):
    pass


def get_db():
    """One database session per request, always closed afterwards."""
    with SessionLocal() as session:
        yield session
