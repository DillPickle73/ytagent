from loguru import logger


def notify_approval_ready(topic_slug: str) -> None:
    """Fire desktop notification + terminal bell when a video reaches PENDING_APPROVAL.

    Terminal bell always fires. plyer is lazy-imported to avoid ImportError in
    environments where it is not installed (matching project-wide lazy import pattern).
    """
    print("\a", end="", flush=True)
    try:
        from plyer import notification
        notification.notify(
            title="YTAgent: Review Ready",
            message=f"Video '{topic_slug}' is waiting for approval.",
            app_name="YTAgent",
            timeout=10,
        )
    except Exception as exc:
        logger.debug(f"[notify] plyer notification failed: {exc}")
