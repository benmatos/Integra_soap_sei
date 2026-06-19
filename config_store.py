"""
config_store.py
Persiste a configuração de conexão SEI em um arquivo JSON local,
para o usuário não precisar redigitar a cada execução.
"""

import json
from dataclasses import asdict
from pathlib import Path

from sei_incluir_contrato import SeiConfig

CONFIG_PATH = Path.home() / ".sei_contrato_config.json"


def salvar_config(config: SeiConfig) -> None:
    CONFIG_PATH.write_text(
        json.dumps(asdict(config), indent=2, ensure_ascii=False),
        encoding="utf-8",
    )


def carregar_config() -> SeiConfig | None:
    if not CONFIG_PATH.exists():
        return None
    try:
        dados = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
        return SeiConfig(**dados)
    except Exception:
        return None
