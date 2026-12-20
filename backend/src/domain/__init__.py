"""Pure domain modules (docs/CODE_RULES.md §1.1): rules and data shapes with no I/O, no session,
no HTTP, no Redis and no process state. Any layer may import them; they import nothing above
``config`` and ``timezone``. ``tests/test_layering.py`` keeps them so."""
