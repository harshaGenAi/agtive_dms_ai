"""partner / activities: tools (tools) and their helpers.

actions.py holds the approve/reject activity tools. They change data, so they are built but never
imported here: nothing registers them and the model is never offered them.
"""
from . import tools  # noqa: F401  (imported to register the tools)
