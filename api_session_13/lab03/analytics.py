from datetime import datetime, timedelta, timezone
from time import perf_counter

from flask import g, request
from sqlalchemy import String, URL, case, create_engine, func, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker


REPORT_TZ = timezone(timedelta(hours=7))


class Base(DeclarativeBase):
    pass


class ApiEvent(Base):
    __tablename__ = "api_events"

    id: Mapped[int] = mapped_column(primary_key=True)
    requested_at: Mapped[int] = mapped_column(index=True)
    customer_id: Mapped[str | None] = mapped_column(String(64))
    endpoint: Mapped[str] = mapped_column(String(128))
    method: Mapped[str] = mapped_column(String(16))
    status: Mapped[int]
    latency_ms: Mapped[float]


def utc_now():
    return datetime.now(timezone.utc)


def install_analytics(app, db_path):
    engine = create_engine(URL.create("sqlite", database=str(db_path)))
    Base.metadata.create_all(engine)
    sessions = sessionmaker(engine)

    @app.before_request
    def start_timer():
        g.analytics_started = perf_counter()
        g.analytics_time = utc_now()

    @app.after_request
    def record_event(response):
        path = request.path
        if not path.startswith("/api/v1/") or path.startswith("/api/v1/admin/"):
            return response

        duration = (perf_counter() - g.analytics_started) * 1000
        try:
            with sessions.begin() as db:
                db.add(ApiEvent(
                    requested_at=int(g.analytics_time.timestamp()),
                    customer_id=g.get("customer_id"),
                    endpoint=request.url_rule.rule if request.url_rule else "unmatched",
                    method=request.method,
                    status=response.status_code,
                    latency_ms=duration,
                ))
        except SQLAlchemyError:
            app.logger.exception("Could not record API analytics event")
        return response

    @app.get("/api/v1/admin/metrics")
    def metrics():
        now = g.analytics_time
        midnight = now.astimezone(REPORT_TZ).replace(hour=0, minute=0, second=0, microsecond=0)
        day_start = int(midnight.timestamp())
        month_start = int((now - timedelta(days=30)).timestamp())
        query = select(
            func.count(case((ApiEvent.requested_at >= day_start, 1))).label("today_calls"),
            func.count(ApiEvent.id).label("calls_30d"),
            func.count(func.distinct(ApiEvent.customer_id)).label("api_mau_30d"),
            func.coalesce(func.round(func.avg(ApiEvent.latency_ms), 2), 0.0).label("avg_latency_ms_30d"),
        ).where(ApiEvent.requested_at.between(month_start, int(now.timestamp())))
        with sessions() as db:
            snapshot = db.execute(query).mappings().one()
        return dict(snapshot), {"Cache-Control": "no-store"}
