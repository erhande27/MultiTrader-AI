"""Optional daily Telegram report scheduler."""
import os
from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger
from .telegram_report import send_telegram_report

def scheduler_configured(env=None) -> bool:
    env = os.environ if env is None else env
    return (
        env.get("GTSI_TELEGRAM_ENABLED", "false").lower() == "true"
        and bool(env.get("GTSI_TELEGRAM_BOT_TOKEN", "").strip())
        and bool(env.get("GTSI_TELEGRAM_CHAT_ID", "").strip())
    )

def start_report_scheduler():
    if not scheduler_configured():
        return None
    timezone = os.getenv("GTSI_REPORT_TIMEZONE", "Europe/Istanbul")
    hour = int(os.getenv("GTSI_REPORT_HOUR", "9"))
    minute = int(os.getenv("GTSI_REPORT_MINUTE", "0"))
    if not 0 <= hour <= 23 or not 0 <= minute <= 59:
        raise ValueError("GTSI report time must be a valid 24-hour time.")
    scheduler = BackgroundScheduler(timezone=timezone)
    scheduler.add_job(
        send_telegram_report,
        CronTrigger(hour=hour, minute=minute, timezone=timezone),
        id="gtsi_daily_telegram_report",
        replace_existing=True,
        max_instances=1,
        coalesce=True,
    )
    scheduler.start()
    return scheduler

def stop_report_scheduler(scheduler):
    if scheduler and scheduler.running:
        scheduler.shutdown(wait=False)
