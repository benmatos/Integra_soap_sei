"""
sei_incluir_contrato.py
Inclui um contrato HTML em um processo SEI via SOAP.
O HTML é renderizado via Jinja2 a partir de templates/contrato.html.j2.
"""

import base64
import locale
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, select_autoescape
from zeep import Client, Settings
from zeep.transports import Transport
import requests


# ---------------------------------------------------------------------------
# Configuração
# ---------------------------------------------------------------------------

@dataclass
class SeiConfig:
    wsdl_url: str               # http://[servidor]/sei/controlador_ws.php?servico=sei
    sigla_sistema: str          # Sigla cadastrada em Administração > Sistemas
    identificacao_servico: str  # Nome do serviço cadastrado
    id_unidade: str             # ID numérico da unidade SEI
    verify_ssl: bool = True     # False apenas em ambientes com cert corporativo não importado


# ---------------------------------------------------------------------------
# Dados do contrato
# ---------------------------------------------------------------------------

@dataclass
class DadosContrato:
    numero_contrato: str
    numero_processo: str        # Protocolo visível, ex: 00190.000001/2024-01
    id_serie: str               # ID do tipo "Contrato" — obter via listarSeries()
    contratante: str
    contratado: str
    cnpj_contratado: str
    objeto: str
    valor_total: float
    data_inicio: date
    data_fim: date
    cidade: str = "Brasília"
    nivel_acesso: str = "0"     # 0=público, 1=restrito, 2=sigiloso
    observacao: str = ""
    clausulas_extras: list = field(default_factory=list)
    # Exemplo de clausulas_extras:
    # [{"titulo": "CLÁUSULA QUARTA – DA GARANTIA", "texto": "..."}]


# ---------------------------------------------------------------------------
# Filtros Jinja2
# ---------------------------------------------------------------------------

_MESES_PT = [
    "", "janeiro", "fevereiro", "março", "abril", "maio", "junho",
    "julho", "agosto", "setembro", "outubro", "novembro", "dezembro"
]

_NUMERAIS = [
    "", "um", "dois", "três", "quatro", "cinco", "seis",
    "sete", "oito", "nove", "dez", "onze", "doze",
]

_ROMANOS = [
    (1000, "M"), (900, "CM"), (500, "D"), (400, "CD"),
    (100, "C"), (90, "XC"), (50, "L"), (40, "XL"),
    (10, "X"), (9, "IX"), (5, "V"), (4, "IV"), (1, "I"),
]


def filtro_vigencia_extenso(meses: int) -> str:
    if 1 <= meses <= 12:
        return _NUMERAIS[meses]
    return str(meses)


def filtro_numero_romano(numero: int) -> str:
    resultado = ""
    for valor, simbolo in _ROMANOS:
        while numero >= valor:
            resultado += simbolo
            numero -= valor
    return resultado


def data_pt(d: date) -> str:
    return f"{d.day} de {_MESES_PT[d.month]} de {d.year}"


# ---------------------------------------------------------------------------
# Motor de templates
# ---------------------------------------------------------------------------

TEMPLATES_DIR = Path(__file__).parent / "templates"


def criar_jinja_env() -> Environment:
    env = Environment(
        loader=FileSystemLoader(str(TEMPLATES_DIR)),
        autoescape=select_autoescape(["html"]),
        trim_blocks=True,
        lstrip_blocks=True,
    )
    env.filters["vigencia_extenso"] = filtro_vigencia_extenso
    env.filters["numero_romano"] = filtro_numero_romano
    return env


def renderizar_contrato(dados: DadosContrato, template_name: str = "contrato.html.j2") -> str:
    """Renderiza o template Jinja2 com os dados do contrato."""
    env = criar_jinja_env()
    template = env.get_template(template_name)

    vigencia_meses = (
        (dados.data_fim.year - dados.data_inicio.year) * 12
        + (dados.data_fim.month - dados.data_inicio.month)
    )

    valor_fmt = (
        f"R$ {dados.valor_total:,.2f}"
        .replace(",", "X").replace(".", ",").replace("X", ".")
    )

    contexto = {
        "numero_contrato":     dados.numero_contrato,
        "numero_processo":     dados.numero_processo,
        "contratante":         dados.contratante,
        "contratado":          dados.contratado,
        "cnpj_contratado":     dados.cnpj_contratado,
        "objeto":              dados.objeto,
        "valor_fmt":           valor_fmt,
        "data_inicio_fmt":     dados.data_inicio.strftime("%d/%m/%Y"),
        "data_fim_fmt":        dados.data_fim.strftime("%d/%m/%Y"),
        "vigencia_meses":      vigencia_meses,
        "cidade":              dados.cidade,
        "data_assinatura_fmt": data_pt(date.today()),
        "clausulas_extras":    dados.clausulas_extras,
    }

    return template.render(**contexto).strip()


# ---------------------------------------------------------------------------
# Cliente SEI SOAP
# ---------------------------------------------------------------------------

class SeiSoapClient:
    def __init__(self, config: SeiConfig):
        self.config = config
        session = requests.Session()
        session.verify = config.verify_ssl
        transport = Transport(session=session)
        settings = Settings(strict=False, xml_huge_tree=True)
        self.client = Client(
            wsdl=config.wsdl_url,
            transport=transport,
            settings=settings,
        )

    def _auth(self) -> dict:
        return {
            "SiglaSistema":        self.config.sigla_sistema,
            "IdentificacaoServico": self.config.identificacao_servico,
            "IdUnidade":           self.config.id_unidade,
        }

    def listar_series(self, id_tipo_procedimento: str = None) -> list:
        """Lista os tipos de documento disponíveis — use para descobrir id_serie."""
        return self.client.service.listarSeries(
            **self._auth(),
            IdTipoProcedimento=id_tipo_procedimento,
        )

    def incluir_documento(self, dados: DadosContrato, html: str) -> object:
        """Inclui o HTML renderizado como documento gerado (Tipo=G) no processo."""
        conteudo_b64 = base64.b64encode(html.encode("utf-8")).decode("ascii")

        documento = {
            "Tipo":               "G",
            "IdSerie":            dados.id_serie,
            "ProtocoloProcedimento": dados.numero_processo,
            "Descricao":          f"Contrato {dados.numero_contrato}",
            "NomeArquivo":        None,
            "Conteudo":           conteudo_b64,
            "ConteudoMTOM":       None,
            "Destinatarios":      [],
            "NivelAcesso":        dados.nivel_acesso,
            "IdHipoteseLegal":    None,
            "Observacao":         dados.observacao or None,
        }

        return self.client.service.incluirDocumento(
            **self._auth(),
            Documento=documento,
        )

    def consultar_documento(self, protocolo_documento: str) -> object:
        """Consulta o documento para verificar status de assinatura."""
        return self.client.service.consultarDocumento(
            **self._auth(),
            ProtocoloDocumento=protocolo_documento,
            SinRetornarAndamentos="N",
            SinRetornarAssinaturas="S",
            SinRetornarPublicacoes="N",
            SinRetornarCampos="N",
        )


# ---------------------------------------------------------------------------
# Execução principal
# ---------------------------------------------------------------------------

def main():
    config = SeiConfig(
        wsdl_url="http://SEU_SERVIDOR/sei/controlador_ws.php?servico=sei",
        sigla_sistema="SIGLA_DO_SISTEMA",
        identificacao_servico="NOME_DO_SERVICO",
        id_unidade="100000000",
        verify_ssl=False,  # Ajustar para o cert corporativo da CEF se necessário
    )

    dados = DadosContrato(
        numero_contrato="001/2024",
        numero_processo="00190.000001/2024-01",
        id_serie="100000050",   # Obter via listarSeries()
        contratante="Caixa Econômica Federal / Superintendência Regional SP",
        contratado="Empresa Exemplo Ltda",
        cnpj_contratado="00.000.000/0001-00",
        objeto="Prestação de serviços de desenvolvimento de sistemas de informação.",
        valor_total=150_000.00,
        data_inicio=date(2024, 1, 1),
        data_fim=date(2024, 12, 31),
        cidade="São Paulo",
        nivel_acesso="0",
        clausulas_extras=[
            {
                "titulo": "CLÁUSULA QUARTA – DA GARANTIA",
                "texto": (
                    "A contratada prestará garantia de 5% (cinco por cento) do valor "
                    "total do contrato, nos termos do art. 96 da Lei nº 14.133/2021."
                ),
            },
        ],
    )

    # 1. Renderiza o template
    html = renderizar_contrato(dados)
    print("=== HTML renderizado (primeiros 600 chars) ===")
    print(html[:600], "\n...")

    # 2. Envia ao SEI
    sei = SeiSoapClient(config)

    # Opcional: descobrir id_serie
    # for s in sei.listar_series():
    #     print(s.IdSerie, s.Nome)

    print("\nIncluindo documento no SEI...")
    try:
        retorno = sei.incluir_documento(dados, html)

        print(f"\n✓ Documento incluído com sucesso!")
        print(f"  Protocolo  : {retorno.ProtocoloDocumento}")
        print(f"  IdDocumento: {retorno.IdDocumento}")
        print(f"\n  Acesse o SEI para assinar o documento.")

    except Exception as e:
        print(f"\n✗ Erro: {e}")
        raise


if __name__ == "__main__":
    main()
