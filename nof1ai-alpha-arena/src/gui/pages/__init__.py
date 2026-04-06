"""GUI Pages Module"""

# A-Stock specific pages (independent, no crypto dependencies)
from . import astock_dashboard
from . import watchlist
from . import alerts
from . import astock_settings

# Crypto trading pages (lazy load to avoid dependency issues)
# Import these directly when needed: from src.gui.pages.dashboard import ...
# from . import dashboard
# from . import positions
# from . import history
# from . import market
# from . import reasoning
# from . import settings
# from . import recommendations

__all__ = [
    # A-Stock pages (always available)
    'astock_dashboard',
    'watchlist',
    'alerts',
    'astock_settings',
    # Crypto pages (lazy load)
    # 'dashboard',
    # 'positions',
    # 'history',
    # 'market',
    # 'reasoning',
    # 'settings',
    # 'recommendations',
]
