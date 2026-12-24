"""Opt-in scheduler for research summaries and authorized metadata collection."""
import os
from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger
from .telegram_report import send_telegram_report
from .collector import collect_youtube_daily, youtube_collection_configured

def scheduler_configured(env=None) -> bool:
    env = os.environ if env is None else env
    telegram = (
        env.get("GTSI_TELEGRAM_ENABLED", "false").lower() == "true"
        and bool(env.get("GTSI_TELEGRAM_BOT_TOKEN", "").strip())
        and bool(env.get("GTSI_TELEGRAM_CHAT_ID", "").strip())
    )
    return telegram or youtube_collection_configured(env)

def start_report_scheduler():
    if not scheduler_configured():
        return None
    timezone = os.getenv("GTSI_REPORT_TIMEZONE", "Europe/Istanbul")
    scheduler = BackgroundScheduler(timezone=timezone)
    if (
        os.getenv("GTSI_TELEGRAM_ENABLED", "false").lower() == "true"
        and os.getenv("GTSI_TELEGRAM_BOT_TOKEN", "").strip()
        and os.getenv("GTSI_TELEGRAM_CHAT_ID", "").strip()
    ):
        hour = int(os.getenv("GTSI_REPORT_HOUR", "9"))
        minute = int(os.getenv("GTSI_REPORT_MINUTE", "0"))
        if not 0 <= hour <= 23 or not 0 <= minute <= 59:
            raise ValueError("GTSI report time must be a valid 24-hour time.")
        scheduler.add_job(
            send_telegram_report,
            CronTrigger(hour=hour, minute=minute, timezone=timezone),
            id="gtsi_daily_telegram_report",
            replace_existing=True,
            max_instances=1,
            coalesce=True,
        )
    if youtube_collection_configured():
        hour = int(os.getenv("GTSI_YOUTUBE_COLLECTION_HOUR", "7"))
        minute = int(os.getenv("GTSI_YOUTUBE_COLLECTION_MINUTE", "0"))
        if not 0 <= hour <= 23 or not 0 <= minute <= 59:
            raise ValueError("GTSI collection time must be a valid 24-hour time.")
        scheduler.add_job(
            collect_youtube_daily,
            CronTrigger(hour=hour, minute=minute, timezone=timezone),
            id="gtsi_daily_youtube_collection",
            replace_existing=True,
            max_instances=1,
            coalesce=True,
        )
    scheduler.start()
    return scheduler

def stop_report_scheduler(scheduler):
    if scheduler and scheduler.running:
        scheduler.shutdown(wait=False)
