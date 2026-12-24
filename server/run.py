#!/usr/bin/env python3
"""Ponto de entrada do servidor OrangeView.

Exemplos:
    python run.py --demo                  # modo demonstração (câmeras virtuais)
    python run.py --port 8000             # servidor normal
    python run.py --data-dir /var/lib/orangeview
"""
from __future__ import annotations

import argparse
import sys


def parse_args(argv=None):
    parser = argparse.ArgumentParser(
        prog="orangeview",
        description="OrangeView - monitoramento de câmeras compatível com Yoosee")
    parser.add_argument("--host", default=None,
                        help="endereço de escuta (padrão: 0.0.0.0)")
    parser.add_argument("--port", type=int, default=None,
                        help="porta HTTP (padrão: 8000)")
    parser.add_argument("--data-dir", default=None,
                        help="pasta de dados (banco, HLS, gravações)")
    parser.add_argument("--demo", action="store_true",
                        help="modo demonstração: cria 3 câmeras virtuais")
    parser.add_argument("--token", default=None,
                        help="exige o token na API (header X-OrangeView-Token, "
                             "Bearer ou ?token=) - protege API, mídia e WebSocket")
    parser.add_argument("--ssl-certfile", default=None,
                        help="certificado PEM para habilitar HTTPS")
    parser.add_argument("--ssl-keyfile", default=None,
                        help="chave privada do certificado")
    parser.add_argument("--log-level", default="info",
                        choices=["critical", "error", "warning", "info", "debug"])
    return parser.parse_args(argv)


def main() -> int:
    args = parse_args()
    try:
        import uvicorn
        from orangeview.config import Config
        from orangeview.main import create_app
    except ImportError as exc:
        print(f"[orangeview] dependências ausentes: {exc}")
        print("             instale com:  pip install -r requirements.txt")
        return 1

    cfg = Config.from_args(args)
    app = create_app(cfg)

    banner = r"""
  ____          _                       _  ___
 / __ \ _   _ (_)  _ __   ___  _ __    / |/ _ \ ___  _ __   __ _  _ __   _   _
| |  | | | | || || '_ \ / _ \| '_ \   | | | | |/ _ \| '_ \ / _` || '_ \ | | | |
| |__| | |_| || || | | | (_) | | | |  | | |_| | (_) | | | | (_| || |_) || |_| |
 \___\_\__,__|_||_| |_|\___/|_| |_|  |_|\___/ \___/|_| |_|\__,_|| .__/  \__, |
                                                                |_|    |___/
"""
    print(banner)
    scheme = "https" if (args.ssl_certfile and args.ssl_keyfile) else "http"
    print(f"  OrangeView v1.1.0  |  {scheme}://{cfg.host}:{cfg.port}"
          f"  |  modo demo: {'SIM' if cfg.demo else 'não'}"
          f"  |  token: {'ativo' if cfg.token else 'não'}")
    print(f"  dados: {cfg.data_dir.resolve()}\n")

    uvicorn.run(app, host=cfg.host, port=cfg.port, log_level=args.log_level,
                ssl_certfile=args.ssl_certfile, ssl_keyfile=args.ssl_keyfile)
    return 0


if __name__ == "__main__":
    sys.exit(main())
