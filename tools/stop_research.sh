#!/bin/bash
pkill -f "autoresearch/loop.py"; sleep 1; pgrep -f "autoresearch/loop.py" || echo stopped
