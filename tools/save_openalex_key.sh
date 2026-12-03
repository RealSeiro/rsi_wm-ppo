#!/bin/bash
# Saves an OpenAlex API key to ~/rsi/.openalex_key (owner-only). The key is read without echo and never printed.
printf 'Paste your OpenAlex API key and press Enter: '
read -rs K
echo
if [ -z "$K" ]; then echo "No key entered; nothing saved."; exit 1; fi
umask 077
printf '%s' "$K" > "$HOME/rsi/.openalex_key"
chmod 600 "$HOME/rsi/.openalex_key"
echo "saved ($(wc -c < "$HOME/rsi/.openalex_key") characters)"
