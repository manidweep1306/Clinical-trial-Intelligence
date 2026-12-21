##############################################################################
# api/rate_limit.py
#
# PURPOSE:
#   One slowapi Limiter for the whole API.
#
# WHY A SEPARATE MODULE:
#   api/main.py imports the routers, and the routers need the limiter. Putting
#   the limiter here avoids a circular import between main and the routers.
##############################################################################

from slowapi import Limiter
from slowapi.util import get_remote_address

# Keyed by client IP. The demo limit is applied per route in the router.
limiter = Limiter(key_func=get_remote_address)
