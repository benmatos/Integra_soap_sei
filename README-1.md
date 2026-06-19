# SEI — Inclusão de Contratos via Web Service (SOAP)

Ferramenta para gerar contratos em HTML a partir de um template Jinja2 e
incluí-los em processos do SEI usando a operação `incluirDocumento` do
web service SOAP (`mod-wssei`). Inclui interface gráfica desktop (Tkinter)
para uso sem linha de comando.

---

## Estrutura do projeto

```
sei_contrato/
├── sei_incluir_contrato.py   # Motor: dados, template, cliente SOAP
├── config_store.py           # Persistência local da configuração de conexão
├── sei_contrato_gui.py       # Interface gráfica (Tkinter/ttk)
└── templates/
    └── contrato.html.j2      # Template Jinja2 do contrato
```

---

## Pré-requisitos

- Python 3.10+
- Tkinter (já incluso na instalação padrão do Python no Windows; em Linux
  pode exigir `sudo apt install python3-tk`)
- Acesso de rede ao endpoint SOAP do SEI (`controlador_ws.php`)

### Instalação de dependências

```bash
pip install jinja2 zeep requests
```

Em ambientes corporativos com restrição de proxy/pip (ex.: rede da CEF),
pode ser necessário usar `pip install --user` ou apontar para um mirror
interno autorizado.

---

## Configuração prévia no SEI (feita uma única vez pelo Administrador)

Antes de usar a ferramenta, alguém com acesso ao módulo de Administração
do SEI precisa:

1. **Cadastrar o sistema externo**
   `Administração > Sistemas > Novo`

2. **Criar um serviço de integração** vinculado a esse sistema
   `Administração > Sistemas > Listar > [Sistema] > Serviços > Novo`
   — definir os IPs/servidores autorizados a chamar o WS

3. **Liberar a operação `Incluir Documento`** para esse serviço

4. Anotar os seguintes valores, que serão usados na configuração da
   ferramenta:
   - **Sigla do Sistema**
   - **Identificação do Serviço**
   - **ID da Unidade** (a unidade SEI em nome da qual os documentos serão
     incluídos)

---

## Uso — Interface Gráfica

```bash
python sei_contrato_gui.py
```

### 1. Configurar a conexão

No menu **Configuração > Configurar conexão SEI...**, preencha:

| Campo | Descrição |
|---|---|
| URL do WSDL | `http://[servidor]/sei/controlador_ws.php?servico=sei` |
| Sigla do Sistema | Valor cadastrado no SEI Admin |
| Identificação do Serviço | Valor cadastrado no SEI Admin |
| ID da Unidade | ID numérico da unidade SEI |
| Verificar certificado SSL | Desmarque apenas se o certificado corporativo não estiver importado na máquina |

A configuração é salva em `~/.sei_contrato_config.json` e recarregada
automaticamente nas próximas execuções.

### 2. Descobrir o ID da Série (tipo de documento)

Na aba **Séries / Tipos de Documento**, clique em **Listar Séries** para
ver os tipos de documento liberados para a unidade configurada. Dê duplo
clique sobre o tipo "Contrato" (ou equivalente) para copiar o ID
automaticamente para o formulário da aba de contrato.

### 3. Preencher e enviar o contrato

Na aba **Novo Contrato**, preencha os dados do contrato:

- Número do contrato e do processo SEI
- ID da Série (obtido no passo anterior)
- Contratante, Contratado e CNPJ
- Objeto, valor total, datas de início e fim
- Nível de acesso (Público / Restrito / Sigiloso)
- Cláusulas extras (opcional) — adicione quantas forem necessárias

Use **Pré-visualizar HTML** para conferir o documento antes de enviar.

Clique em **Incluir Documento no SEI** para enviar. Em caso de sucesso,
o **Protocolo** e o **IdDocumento** retornados são exibidos e o protocolo
é copiado automaticamente para a aba de consulta.

> O documento é incluído como **rascunho gerado** (`Tipo=G`) no processo.
> A assinatura digital deve ser feita manualmente por um usuário com
> acesso à unidade, diretamente na interface web do SEI — não é possível
> assinar via web service.

### 4. Consultar status de assinatura

Na aba **Consultar Assinatura**, informe o protocolo do documento (ou
use o valor preenchido automaticamente após um envio) e clique em
**Consultar Status** para ver se e por quem o documento já foi assinado.

---

## Uso — Linha de comando / script

Para automações sem interface gráfica, edite os valores em `main()` no
arquivo `sei_incluir_contrato.py` e execute:

```bash
python sei_incluir_contrato.py
```

Ou importe os componentes em outro script:

```python
from datetime import date
from sei_incluir_contrato import SeiConfig, DadosContrato, SeiSoapClient, renderizar_contrato

config = SeiConfig(
    wsdl_url="http://SEU_SERVIDOR/sei/controlador_ws.php?servico=sei",
    sigla_sistema="SIGLA_DO_SISTEMA",
    identificacao_servico="NOME_DO_SERVICO",
    id_unidade="100000000",
    verify_ssl=False,
)

dados = DadosContrato(
    numero_contrato="001/2024",
    numero_processo="00190.000001/2024-01",
    id_serie="100000050",
    contratante="Caixa Econômica Federal",
    contratado="Empresa Exemplo Ltda",
    cnpj_contratado="00.000.000/0001-00",
    objeto="Prestação de serviços...",
    valor_total=150_000.00,
    data_inicio=date(2024, 1, 1),
    data_fim=date(2024, 12, 31),
)

html = renderizar_contrato(dados)
sei = SeiSoapClient(config)
retorno = sei.incluir_documento(dados, html)
print(retorno.ProtocoloDocumento)
```

---

## Personalizando o template do contrato

O arquivo `templates/contrato.html.j2` é renderizado com Jinja2 e aceita
as seguintes variáveis (já preenchidas automaticamente a partir de
`DadosContrato`):

| Variável | Tipo | Descrição |
|---|---|---|
| `numero_contrato` | str | Número do contrato |
| `numero_processo` | str | Protocolo do processo SEI |
| `contratante` | str | Nome da contratante |
| `contratado` | str | Nome do contratado |
| `cnpj_contratado` | str | CNPJ do contratado |
| `objeto` | str | Texto da Cláusula Primeira |
| `valor_fmt` | str | Valor já formatado (`R$ 150.000,00`) |
| `data_inicio_fmt` / `data_fim_fmt` | str | Datas no formato `dd/mm/aaaa` |
| `vigencia_meses` | int | Calculado automaticamente |
| `cidade` | str | Cidade para o local de assinatura |
| `data_assinatura_fmt` | str | Data por extenso (ex: `19 de junho de 2026`) |
| `clausulas_extras` | list[dict] | Lista de `{titulo, texto}` inseridas entre a Cláusula Terceira e as Disposições Gerais |

Filtros Jinja2 customizados disponíveis:
- `{{ numero | vigencia_extenso }}` → `11` → `"onze"`
- `{{ numero | numero_romano }}` → `5` → `"V"`

Para criar um novo tipo de documento (ex: aditivo contratual), copie o
template para `templates/aditivo.html.j2` e chame:

```python
renderizar_contrato(dados, template_name="aditivo.html.j2")
```

### Restrições de HTML para o editor do SEI

O conteúdo é inserido diretamente no CKEditor do SEI, portanto:

- **Não incluir** `<!DOCTYPE>`, `<html>`, `<head>` ou `<body>` — apenas
  o conteúdo do corpo
- Evitar `<style>` e CSS externo complexo — o SEI aplica formatação
  própria
- Tabelas (`<table>`, `<tr>`, `<td>`) são bem suportadas

---

## Limitações conhecidas

- **Assinatura digital não é possível via SOAP.** O documento é incluído
  como rascunho; a assinatura é sempre um passo manual na interface web
  do SEI.
- **Variáveis de modelo do SEI (`@VARIAVEL@`) não são suportadas pelo
  WS.** Toda substituição de dados deve ser feita no template Jinja2
  antes do envio — o SEI recebe o HTML já pronto.
- O `Conteudo` deve ser enviado em Base64 apenas no campo `Conteudo`;
  o campo `ConteudoMTOM` deve permanecer `None`, ou o SEI rejeita a
  requisição.
- O número máximo de documentos por chamada de outras operações (como
  `gerarProcedimento`) é limitado pelo parâmetro `SEI_WS_NUM_MAX_DOCS`,
  configurável em `Administração > Parâmetros` no SEI.

---

## Solução de problemas

| Erro | Causa provável |
|---|---|
| `Call to a member function getAttribute() on a non-object` | Campo `ConteudoMTOM` enviado junto com `Conteudo` — remova/deixe `None` |
| `Para documento gerado utilizar o "Conteudo" codificado em Base64` | Conteúdo não foi codificado em Base64, ou foi enviado em `ConteudoMTOM` |
| Erro de SSL / certificado | Desmarque "Verificar certificado SSL" na configuração, ou importe o certificado corporativo na máquina |
| `IdSerie` inválido | Use a aba **Séries** para confirmar o ID correto liberado para a unidade |
| Timeout / WSDL não encontrado | Confirme se a URL do WSDL está acessível a partir da rede onde o script roda (pode exigir VPN ou estar dentro da rede corporativa) |
