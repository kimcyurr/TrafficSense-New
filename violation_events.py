
import asyncio

violation_manager = None
violation_event_loop = None


def configure_violation_events(manager, event_loop):
    global violation_manager, violation_event_loop
    violation_manager = manager
    violation_event_loop = event_loop


def broadcast_violation(data: dict):
    if violation_manager is None or violation_event_loop is None:
        print("WebSocket broadcast skipped: not configured.")
        return

    try:
        asyncio.run_coroutine_threadsafe(
            violation_manager.broadcast(data),
            violation_event_loop
        )
    except Exception as e:
        print(f"WebSocket broadcast error: {e}")
