# Inicia o servidor OrangeView no Linux/macOS
# uso: ./scripts/start_linux.sh [--demo]
cd "$(dirname "$0")/../server"

if [ ! -d ".venv" ]; then
    echo "[orangeview] criando ambiente virtual..."
    python3 -m venv .venv
    .venv/bin/pip install -r requirements.txt
fi

# hls.js (vendor do painel web) - baixa automaticamente se estiver ausente
VENDOR="web/js/vendor/hls.min.js"
if [ ! -s "$VENDOR" ]; then
    echo "[orangeview] baixando hls.js para o painel web..."
    mkdir -p web/js/vendor
    curl -fsSL https://cdn.jsdelivr.net/npm/hls.js@1.5.20/dist/hls.min.js \
        -o "$VENDOR" \
    || curl -fsSL https://unpkg.com/hls.js@1.5.20/dist/hls.min.js \
        -o "$VENDOR" \
    || echo "[orangeview] AVISO: não foi possível baixar o hls.js (o painel precisa dele)."
fi

.venv/bin/python run.py "$@"
