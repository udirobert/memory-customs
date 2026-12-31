#!/bin/sh
# localhost-only Minico extraction sidecar for the Memory Customs Sprite.
# The GGUF and llama.cpp build live outside the git repository on the Sprite.
exec /home/sprite/minico/bin/llama-b13735/llama-server \
  -m /home/sprite/minico/models/Minico-M2.1-1.7B-Q4_K_M.gguf \
  --host 127.0.0.1 \
  --port 8082 \
  -c 8192 \
  --threads 7 \
  --parallel 1 \
  --jinja \
  --no-reasoning-preserve \
  --reasoning-budget 0
