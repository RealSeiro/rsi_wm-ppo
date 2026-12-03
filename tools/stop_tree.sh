#!/bin/bash
pkill -f "autoresearch/tree_loop.py"; sleep 1; pgrep -f "autoresearch/tree_loop.py" >/dev/null && echo still-running || echo stopped
