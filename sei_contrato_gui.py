"""
sei_contrato_gui.py
Interface gráfica (Tkinter/ttk) para incluir contratos em formato HTML
em processos SEI via SOAP, listar séries e consultar status de assinatura.

Rodar com: python sei_contrato_gui.py
Sem dependências externas além de: jinja2, zeep, requests
"""

import threading
import tkinter as tk
from datetime import date, datetime
from tkinter import ttk, messagebox, scrolledtext

from config_store import carregar_config, salvar_config
from sei_incluir_contrato import (
    SeiConfig,
    DadosContrato,
    SeiSoapClient,
    renderizar_contrato,
)


# ---------------------------------------------------------------------------
# Janela de configuração de conexão
# ---------------------------------------------------------------------------

class JanelaConfig(tk.Toplevel):
    def __init__(self, master, config_atual: SeiConfig | None, on_save):
        super().__init__(master)
        self.title("Configuração de Conexão SEI")
        self.geometry("520x320")
        self.resizable(False, False)
        self.on_save = on_save

        campos = [
            ("wsdl_url", "URL do WSDL", "http://SEU_SERVIDOR/sei/controlador_ws.php?servico=sei"),
            ("sigla_sistema", "Sigla do Sistema", ""),
            ("identificacao_servico", "Identificação do Serviço", ""),
            ("id_unidade", "ID da Unidade", ""),
        ]

        self.vars = {}
        frame = ttk.Frame(self, padding=16)
        frame.pack(fill="both", expand=True)

        for i, (chave, label, placeholder) in enumerate(campos):
            ttk.Label(frame, text=label + ":").grid(row=i, column=0, sticky="w", pady=6)
            var = tk.StringVar(
                value=getattr(config_atual, chave) if config_atual else placeholder
            )
            self.vars[chave] = var
            entry = ttk.Entry(frame, textvariable=var, width=45)
            entry.grid(row=i, column=1, pady=6, padx=(8, 0))

        self.var_ssl = tk.BooleanVar(
            value=config_atual.verify_ssl if config_atual else False
        )
        ttk.Checkbutton(
            frame, text="Verificar certificado SSL", variable=self.var_ssl
        ).grid(row=len(campos), column=0, columnspan=2, sticky="w", pady=(10, 0))

        aviso = ttk.Label(
            frame,
            text="Desmarque a verificação SSL apenas se o certificado\n"
                 "corporativo da CEF não estiver importado na máquina.",
            foreground="#777777",
            justify="left",
        )
        aviso.grid(row=len(campos) + 1, column=0, columnspan=2, sticky="w", pady=(4, 16))

        botoes = ttk.Frame(frame)
        botoes.grid(row=len(campos) + 2, column=0, columnspan=2, sticky="e")
        ttk.Button(botoes, text="Cancelar", command=self.destroy).pack(side="right", padx=4)
        ttk.Button(botoes, text="Salvar", command=self._salvar).pack(side="right", padx=4)

    def _salvar(self):
        config = SeiConfig(
            wsdl_url=self.vars["wsdl_url"].get().strip(),
            sigla_sistema=self.vars["sigla_sistema"].get().strip(),
            identificacao_servico=self.vars["identificacao_servico"].get().strip(),
            id_unidade=self.vars["id_unidade"].get().strip(),
            verify_ssl=self.var_ssl.get(),
        )
        if not all([config.wsdl_url, config.sigla_sistema,
                    config.identificacao_servico, config.id_unidade]):
            messagebox.showwarning("Campos obrigatórios", "Preencha todos os campos.")
            return
        salvar_config(config)
        self.on_save(config)
        self.destroy()


# ---------------------------------------------------------------------------
# Aplicação principal
# ---------------------------------------------------------------------------

class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("SEI — Inclusão de Contratos via Web Service")
        self.geometry("900x720")
        self.minsize(820, 640)

        self.config_sei: SeiConfig | None = carregar_config()
        self.clausulas_extras: list[dict] = []

        self._montar_menu()
        self._montar_layout()
        self._atualizar_status_conexao()

    # ----- menu -----

    def _montar_menu(self):
        menubar = tk.Menu(self)
        menu_config = tk.Menu(menubar, tearoff=0)
        menu_config.add_command(label="Configurar conexão SEI...", command=self._abrir_config)
        menubar.add_cascade(label="Configuração", menu=menu_config)
        self.config(menu=menubar)

    def _abrir_config(self):
        JanelaConfig(self, self.config_sei, self._on_config_salva)

    def _on_config_salva(self, config: SeiConfig):
        self.config_sei = config
        self._atualizar_status_conexao()
        self._log(f"Configuração salva. WSDL: {config.wsdl_url}")

    def _atualizar_status_conexao(self):
        if self.config_sei:
            self.lbl_status_conexao.config(
                text=f"Conectado a: {self.config_sei.wsdl_url}  |  Unidade: {self.config_sei.id_unidade}",
                foreground="#1a7a1a",
            )
        else:
            self.lbl_status_conexao.config(
                text="Conexão não configurada — use o menu Configuração",
                foreground="#b00020",
            )

    # ----- layout -----

    def _montar_layout(self):
        # Barra de status de conexão
        self.lbl_status_conexao = ttk.Label(self, padding=(12, 8))
        self.lbl_status_conexao.pack(fill="x")

        notebook = ttk.Notebook(self)
        notebook.pack(fill="both", expand=True, padx=10, pady=(0, 10))

        self.aba_contrato = ttk.Frame(notebook, padding=12)
        self.aba_series = ttk.Frame(notebook, padding=12)
        self.aba_consulta = ttk.Frame(notebook, padding=12)

        notebook.add(self.aba_contrato, text="  Novo Contrato  ")
        notebook.add(self.aba_series, text="  Séries / Tipos de Documento  ")
        notebook.add(self.aba_consulta, text="  Consultar Assinatura  ")

        self._montar_aba_contrato(self.aba_contrato)
        self._montar_aba_series(self.aba_series)
        self._montar_aba_consulta(self.aba_consulta)

        # Log inferior comum
        ttk.Label(self, text="Log:").pack(anchor="w", padx=12)
        self.txt_log = scrolledtext.ScrolledText(self, height=7, state="disabled", font=("Consolas", 9))
        self.txt_log.pack(fill="x", padx=10, pady=(0, 10))

    # ----- aba: novo contrato -----

    def _montar_aba_contrato(self, parent):
        parent.columnconfigure(1, weight=1)
        parent.columnconfigure(3, weight=1)

        self.vars_contrato = {}

        def campo(row, col, chave, label, largura=22, colspan=1):
            ttk.Label(parent, text=label + ":").grid(row=row, column=col, sticky="w", pady=4)
            var = tk.StringVar()
            self.vars_contrato[chave] = var
            ttk.Entry(parent, textvariable=var, width=largura).grid(
                row=row, column=col + 1, sticky="ew", pady=4, padx=(6, 16), columnspan=colspan
            )
            return var

        campo(0, 0, "numero_contrato", "Nº do Contrato")
        campo(0, 2, "numero_processo", "Nº do Processo SEI")

        campo(1, 0, "id_serie", "ID da Série")
        campo(1, 2, "cidade", "Cidade", )
        self.vars_contrato["cidade"].set("Brasília")

        campo(2, 0, "contratante", "Contratante", largura=50, colspan=3)
        campo(3, 0, "contratado", "Contratado", largura=50, colspan=3)
        campo(4, 0, "cnpj_contratado", "CNPJ Contratado")

        ttk.Label(parent, text="Nível de Acesso:").grid(row=4, column=2, sticky="w", pady=4)
        self.var_nivel_acesso = tk.StringVar(value="0 - Público")
        ttk.Combobox(
            parent, textvariable=self.var_nivel_acesso, state="readonly", width=20,
            values=["0 - Público", "1 - Restrito", "2 - Sigiloso"],
        ).grid(row=4, column=3, sticky="w", pady=4)

        ttk.Label(parent, text="Objeto:").grid(row=5, column=0, sticky="nw", pady=4)
        self.txt_objeto = tk.Text(parent, height=3, width=70)
        self.txt_objeto.grid(row=5, column=1, columnspan=3, sticky="ew", pady=4)

        ttk.Label(parent, text="Valor Total (R$):").grid(row=6, column=0, sticky="w", pady=4)
        self.var_valor = tk.StringVar()
        ttk.Entry(parent, textvariable=self.var_valor, width=22).grid(row=6, column=1, sticky="w", pady=4)

        ttk.Label(parent, text="Data Início (dd/mm/aaaa):").grid(row=6, column=2, sticky="w", pady=4)
        self.var_data_inicio = tk.StringVar(value=date.today().strftime("%d/%m/%Y"))
        ttk.Entry(parent, textvariable=self.var_data_inicio, width=20).grid(row=6, column=3, sticky="w", pady=4)

        ttk.Label(parent, text="Data Fim (dd/mm/aaaa):").grid(row=7, column=2, sticky="w", pady=4)
        self.var_data_fim = tk.StringVar()
        ttk.Entry(parent, textvariable=self.var_data_fim, width=20).grid(row=7, column=3, sticky="w", pady=4)

        # Cláusulas extras
        ttk.Separator(parent, orient="horizontal").grid(row=8, column=0, columnspan=4, sticky="ew", pady=10)
        ttk.Label(parent, text="Cláusulas Extras", font=("", 10, "bold")).grid(
            row=9, column=0, columnspan=2, sticky="w"
        )

        frame_clausula = ttk.Frame(parent)
        frame_clausula.grid(row=10, column=0, columnspan=4, sticky="ew", pady=4)
        frame_clausula.columnconfigure(1, weight=1)

        ttk.Label(frame_clausula, text="Título:").grid(row=0, column=0, sticky="w")
        self.var_clausula_titulo = tk.StringVar()
        ttk.Entry(frame_clausula, textvariable=self.var_clausula_titulo, width=40).grid(
            row=0, column=1, sticky="ew", padx=6
        )

        ttk.Label(frame_clausula, text="Texto:").grid(row=1, column=0, sticky="nw", pady=4)
        self.txt_clausula_texto = tk.Text(frame_clausula, height=2, width=60)
        self.txt_clausula_texto.grid(row=1, column=1, sticky="ew", padx=6)

        ttk.Button(frame_clausula, text="+ Adicionar cláusula", command=self._adicionar_clausula).grid(
            row=0, column=2, rowspan=2, padx=8
        )

        self.lista_clausulas = tk.Listbox(parent, height=4)
        self.lista_clausulas.grid(row=11, column=0, columnspan=3, sticky="ew", pady=4)
        ttk.Button(parent, text="Remover selecionada", command=self._remover_clausula).grid(
            row=11, column=3, sticky="w"
        )

        # Botões de ação
        ttk.Separator(parent, orient="horizontal").grid(row=12, column=0, columnspan=4, sticky="ew", pady=10)
        frame_botoes = ttk.Frame(parent)
        frame_botoes.grid(row=13, column=0, columnspan=4, sticky="ew")

        ttk.Button(frame_botoes, text="Pré-visualizar HTML", command=self._previsualizar).pack(
            side="left", padx=(0, 8)
        )
        self.btn_enviar = ttk.Button(
            frame_botoes, text="Incluir Documento no SEI", command=self._enviar_documento
        )
        self.btn_enviar.pack(side="left")

        self.barra_progresso = ttk.Progressbar(frame_botoes, mode="indeterminate", length=200)
        self.barra_progresso.pack(side="left", padx=16)

    def _adicionar_clausula(self):
        titulo = self.var_clausula_titulo.get().strip()
        texto = self.txt_clausula_texto.get("1.0", "end").strip()
        if not titulo or not texto:
            messagebox.showwarning("Cláusula incompleta", "Preencha título e texto da cláusula.")
            return
        self.clausulas_extras.append({"titulo": titulo, "texto": texto})
        self.lista_clausulas.insert("end", titulo)
        self.var_clausula_titulo.set("")
        self.txt_clausula_texto.delete("1.0", "end")

    def _remover_clausula(self):
        sel = self.lista_clausulas.curselection()
        if not sel:
            return
        idx = sel[0]
        self.lista_clausulas.delete(idx)
        del self.clausulas_extras[idx]

    def _coletar_dados_contrato(self) -> DadosContrato | None:
        try:
            data_inicio = datetime.strptime(self.var_data_inicio.get().strip(), "%d/%m/%Y").date()
            data_fim = datetime.strptime(self.var_data_fim.get().strip(), "%d/%m/%Y").date()
        except ValueError:
            messagebox.showerror("Data inválida", "Use o formato dd/mm/aaaa para as datas.")
            return None

        try:
            valor_total = float(self.var_valor.get().strip().replace(".", "").replace(",", "."))
        except ValueError:
            messagebox.showerror("Valor inválido", "Informe o valor total em formato numérico (ex: 150000,00).")
            return None

        obrigatorios = {
            "Nº do Contrato": self.vars_contrato["numero_contrato"].get().strip(),
            "Nº do Processo": self.vars_contrato["numero_processo"].get().strip(),
            "ID da Série": self.vars_contrato["id_serie"].get().strip(),
            "Contratante": self.vars_contrato["contratante"].get().strip(),
            "Contratado": self.vars_contrato["contratado"].get().strip(),
        }
        faltando = [nome for nome, valor in obrigatorios.items() if not valor]
        if faltando:
            messagebox.showwarning("Campos obrigatórios", "Preencha: " + ", ".join(faltando))
            return None

        nivel_acesso = self.var_nivel_acesso.get().split(" - ")[0]

        return DadosContrato(
            numero_contrato=obrigatorios["Nº do Contrato"],
            numero_processo=obrigatorios["Nº do Processo"],
            id_serie=obrigatorios["ID da Série"],
            contratante=obrigatorios["Contratante"],
            contratado=obrigatorios["Contratado"],
            cnpj_contratado=self.vars_contrato["cnpj_contratado"].get().strip(),
            objeto=self.txt_objeto.get("1.0", "end").strip(),
            valor_total=valor_total,
            data_inicio=data_inicio,
            data_fim=data_fim,
            cidade=self.vars_contrato["cidade"].get().strip() or "Brasília",
            nivel_acesso=nivel_acesso,
            clausulas_extras=list(self.clausulas_extras),
        )

    def _previsualizar(self):
        dados = self._coletar_dados_contrato()
        if dados is None:
            return
        html = renderizar_contrato(dados)

        janela = tk.Toplevel(self)
        janela.title(f"Pré-visualização — Contrato {dados.numero_contrato}")
        janela.geometry("700x600")
        txt = scrolledtext.ScrolledText(janela, font=("Consolas", 9))
        txt.pack(fill="both", expand=True, padx=8, pady=8)
        txt.insert("1.0", html)
        txt.config(state="disabled")
        self._log(f"Pré-visualização gerada para contrato {dados.numero_contrato}.")

    def _enviar_documento(self):
        if not self.config_sei:
            messagebox.showwarning("Conexão não configurada", "Configure a conexão SEI primeiro (menu Configuração).")
            return
        dados = self._coletar_dados_contrato()
        if dados is None:
            return

        self._executar_em_thread(self._tarefa_enviar_documento, dados)

    def _tarefa_enviar_documento(self, dados: DadosContrato):
        html = renderizar_contrato(dados)
        self._log(f"HTML renderizado ({len(html)} caracteres). Conectando ao SEI...")
        sei = SeiSoapClient(self.config_sei)
        retorno = sei.incluir_documento(dados, html)
        protocolo = retorno.ProtocoloDocumento
        id_documento = retorno.IdDocumento
        self._log(f"✓ Documento incluído. Protocolo: {protocolo} | IdDocumento: {id_documento}")
        self.after(0, lambda: messagebox.showinfo(
            "Documento incluído",
            f"Documento incluído com sucesso!\n\n"
            f"Protocolo: {protocolo}\n"
            f"IdDocumento: {id_documento}\n\n"
            f"Acesse o SEI para assinar o documento."
        ))
        # Preenche automaticamente a aba de consulta
        self.after(0, lambda: self.var_consulta_protocolo.set(protocolo))

    # ----- aba: séries -----

    def _montar_aba_series(self, parent):
        ttk.Label(
            parent,
            text="Lista os tipos de documento (séries) disponíveis para a unidade configurada.\n"
                 "Use o ID retornado no campo 'ID da Série' da aba de contrato.",
            justify="left",
        ).pack(anchor="w", pady=(0, 10))

        frame_filtro = ttk.Frame(parent)
        frame_filtro.pack(fill="x", pady=(0, 10))
        ttk.Label(frame_filtro, text="ID Tipo de Procedimento (opcional):").pack(side="left")
        self.var_filtro_tipo_proc = tk.StringVar()
        ttk.Entry(frame_filtro, textvariable=self.var_filtro_tipo_proc, width=20).pack(side="left", padx=8)
        ttk.Button(frame_filtro, text="Listar Séries", command=self._listar_series).pack(side="left", padx=8)

        colunas = ("id", "nome")
        self.tree_series = ttk.Treeview(parent, columns=colunas, show="headings", height=18)
        self.tree_series.heading("id", text="ID da Série")
        self.tree_series.heading("nome", text="Nome")
        self.tree_series.column("id", width=140, anchor="w")
        self.tree_series.column("nome", width=500, anchor="w")
        self.tree_series.pack(fill="both", expand=True)

        # Duplo clique copia o ID para a aba de contrato
        self.tree_series.bind("<Double-1>", self._copiar_id_serie)

        ttk.Label(
            parent, text="Dica: dê duplo clique em uma série para copiar o ID para o formulário de contrato.",
            foreground="#777777"
        ).pack(anchor="w", pady=(6, 0))

    def _listar_series(self):
        if not self.config_sei:
            messagebox.showwarning("Conexão não configurada", "Configure a conexão SEI primeiro (menu Configuração).")
            return
        id_tipo = self.var_filtro_tipo_proc.get().strip() or None
        self._executar_em_thread(self._tarefa_listar_series, id_tipo)

    def _tarefa_listar_series(self, id_tipo):
        sei = SeiSoapClient(self.config_sei)
        self._log("Consultando séries disponíveis...")
        series = sei.listar_series(id_tipo)

        def atualizar():
            for item in self.tree_series.get_children():
                self.tree_series.delete(item)
            for s in series:
                self.tree_series.insert("", "end", values=(s.IdSerie, s.Nome))
            self._log(f"✓ {len(series)} série(s) encontrada(s).")

        self.after(0, atualizar)

    def _copiar_id_serie(self, event):
        sel = self.tree_series.selection()
        if not sel:
            return
        valores = self.tree_series.item(sel[0], "values")
        self.vars_contrato["id_serie"].set(valores[0])
        self._log(f"ID da série {valores[0]} copiado para o formulário de contrato.")

    # ----- aba: consulta de assinatura -----

    def _montar_aba_consulta(self, parent):
        ttk.Label(parent, text="Protocolo do Documento:").grid(row=0, column=0, sticky="w", pady=6)
        self.var_consulta_protocolo = tk.StringVar()
        ttk.Entry(parent, textvariable=self.var_consulta_protocolo, width=30).grid(
            row=0, column=1, sticky="w", padx=8
        )
        ttk.Button(parent, text="Consultar Status", command=self._consultar_status).grid(
            row=0, column=2, padx=8
        )

        self.txt_resultado_consulta = scrolledtext.ScrolledText(parent, height=20, font=("Consolas", 9))
        self.txt_resultado_consulta.grid(row=1, column=0, columnspan=3, sticky="nsew", pady=10)
        parent.rowconfigure(1, weight=1)
        parent.columnconfigure(2, weight=1)

    def _consultar_status(self):
        if not self.config_sei:
            messagebox.showwarning("Conexão não configurada", "Configure a conexão SEI primeiro (menu Configuração).")
            return
        protocolo = self.var_consulta_protocolo.get().strip()
        if not protocolo:
            messagebox.showwarning("Protocolo vazio", "Informe o protocolo do documento.")
            return
        self._executar_em_thread(self._tarefa_consultar_status, protocolo)

    def _tarefa_consultar_status(self, protocolo):
        sei = SeiSoapClient(self.config_sei)
        self._log(f"Consultando status do documento {protocolo}...")
        resultado = sei.consultar_documento(protocolo)

        assinaturas = getattr(resultado, "Assinaturas", None)
        linhas = [f"Documento: {protocolo}", ""]

        if assinaturas:
            assinaturas_lista = getattr(assinaturas, "_value_1", assinaturas)
            if isinstance(assinaturas_lista, list) and assinaturas_lista:
                linhas.append(f"{len(assinaturas_lista)} assinatura(s) encontrada(s):\n")
                for a in assinaturas_lista:
                    nome = getattr(a, "Nome", "—")
                    cargo = getattr(a, "Cargo", "—")
                    data_hora = getattr(a, "DataHora", "—")
                    linhas.append(f"  • {nome} ({cargo}) — {data_hora}")
            else:
                linhas.append("Nenhuma assinatura registrada ainda.")
        else:
            linhas.append("Nenhuma assinatura registrada ainda.")

        texto_final = "\n".join(linhas)

        def atualizar():
            self.txt_resultado_consulta.delete("1.0", "end")
            self.txt_resultado_consulta.insert("1.0", texto_final)

        self.after(0, atualizar)
        self._log("✓ Consulta concluída.")

    # ----- utilitários -----

    def _executar_em_thread(self, func, *args):
        self.btn_enviar.config(state="disabled")
        self.barra_progresso.start(10)

        def wrapper():
            try:
                func(*args)
            except Exception as e:
                self._log(f"✗ Erro: {e}")
                self.after(0, lambda: messagebox.showerror("Erro", str(e)))
            finally:
                self.after(0, lambda: self.barra_progresso.stop())
                self.after(0, lambda: self.btn_enviar.config(state="normal"))

        threading.Thread(target=wrapper, daemon=True).start()

    def _log(self, mensagem: str):
        timestamp = datetime.now().strftime("%H:%M:%S")
        linha = f"[{timestamp}] {mensagem}\n"

        def atualizar():
            self.txt_log.config(state="normal")
            self.txt_log.insert("end", linha)
            self.txt_log.see("end")
            self.txt_log.config(state="disabled")

        if threading.current_thread() is threading.main_thread():
            atualizar()
        else:
            self.after(0, atualizar)


if __name__ == "__main__":
    app = App()
    app.mainloop()
