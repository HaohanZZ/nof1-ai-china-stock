"""
A-Stock Monitor Application - NiceGUI Desktop Application Entry Point
Entry point for the A-share market monitoring application
"""

import signal
import sys
import asyncio
import atexit
from nicegui import ui, app

# Global reference to astock_service for cleanup
astock_service_ref = None

def signal_handler(signum, frame):
    """Handle shutdown signals gracefully"""
    print("\n[INFO] Shutting down gracefully...")
    cleanup()
    sys.exit(0)

def cleanup():
    """Cleanup function called on exit"""
    global astock_service_ref
    if astock_service_ref and astock_service_ref.is_running():
        print("[INFO] Stopping A-Stock monitor engine...")
        try:
            try:
                loop = asyncio.get_running_loop()
                asyncio.create_task(astock_service_ref.stop())
            except RuntimeError:
                asyncio.run(astock_service_ref.stop())
            print("[INFO] Monitor stopped successfully")
        except Exception as e:
            print(f"[WARN] Error stopping monitor: {e}")

if __name__ in {"__main__", "__mp_main__"}:
    # Setup signal handlers for graceful shutdown
    signal.signal(signal.SIGINT, signal_handler)
    signal.signal(signal.SIGTERM, signal_handler)

    # Register cleanup on exit
    atexit.register(cleanup)

    # Import and setup app on startup
    from src.gui.app_astock import create_app, astock_service

    # Save reference to astock_service for cleanup
    astock_service_ref = astock_service

    # Call create_app to register all pages
    create_app()

    # Register shutdown handler with NiceGUI app
    async def on_app_shutdown():
        """Called when NiceGUI app is shutting down"""
        print("[INFO] NiceGUI app shutdown event triggered")
        cleanup()

    app.on_shutdown(on_app_shutdown)

    # Run in native desktop mode
    ui.run(
        native=True,              # Desktop mode via pywebview
        window_size=(1400, 900),  # Window dimensions
        fullscreen=False,
        title="A-Stock Monitor",
        favicon="📈",
        dark=True,                # Dark theme
        reload=False,             # Disable hot reload in production
        show=True,                # Show window immediately
        port=8081,                # Different port from crypto bot (8080)
        binding_refresh_interval=0.1  # Faster UI updates
    )