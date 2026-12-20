"""End-of-cycle report email — disabled; Twitter progress goes to ntfy only."""


def send_report_email(subject: str, text_content: str) -> bool:
    # Kept as a no-op: Twitter progress goes to ntfy only (no Gmail report).
    return True
