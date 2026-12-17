"""
scraper_gestao.py — Módulo isolado de Automação Web (RPA) com Playwright
para coleta do Quadro de Efetivo no sistema "Gestão de Processos".

COMO PERSONALIZAR PARA O SEU SITE REAL:
1. Abra o arquivo `.env` na raiz do projeto (ou use a aba "Config. RPA" no app).
2. Preencha GESTAO_URL, GESTAO_USUARIO, GESTAO_SENHA e defina RPA_MOCK_MODE=false.
3. Inspecione o HTML do sistema "Gestão de Processos" (F12 no Chrome/Edge) e ajuste
   os seletores CSS/XPath no dicionário `SELECTORS` logo abaixo.
4. Opcionalmente, defina RPA_HEADLESS=false no `.env` para ver o navegador abrindo
   e validar o preenchimento dos campos passo a passo.
"""

import os
import random
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional

from dotenv import load_dotenv

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
ENV_PATH = os.path.join(BASE_DIR, ".env")
DATA_DIR = os.path.join(BASE_DIR, "data")

# =============================================================================
# SELETORES CSS / XPATH DO SISTEMA "GESTÃO DE PROCESSOS"
# Ajuste os valores abaixo conforme o HTML real do sistema da sua empresa.
# =============================================================================
SELECTORS = {
    # --- Tela de Login ---
    "campo_usuario": "input[name='usuario'], input#usuario, input[type='text']",
    "campo_senha": "input[name='senha'], input#senha, input[type='password']",
    "botao_entrar": "button[type='submit'], input[type='submit'], button:has-text('Entrar')",
    "indicador_logado": ".navbar, #menu-principal, a:has-text('Sair')",

    # --- Navegação até o Quadro de Efetivo / Frota em Operação ---
    # Se o sistema tiver URL direta para a tela de efetivo, informe GESTAO_URL_EFETIVO no .env.
    # Caso contrário, use cliques no menu:
    "menu_operacional": "a:has-text('Operacional'), li:has-text('Monitoramento')",
    "submenu_efetivo": "a:has-text('Efetivo'), a:has-text('Quadro de Frota')",
    "filtro_data": "input[name='data'], input#data_operacao",
    "filtro_linha": "input[name='linha'], select#linha",
    "botao_pesquisar": "button:has-text('Pesquisar'), button:has-text('Filtrar')",

    # --- Tabela de Efetivo por Linha ---
    "tabela_efetivo_linhas": "table#tabela-efetivo tbody tr, table.efetivo tbody tr",
    "col_codigo_linha": "td:nth-child(1)",       # Ex: "101"
    "col_carros_previstos": "td:nth-child(2)",   # Ex: "14"
    "col_carros_realizados": "td:nth-child(3)",  # Ex: "13"

    # --- Detalhamento de Horário de Pegada (modal, sub-tabela ou expansão da linha) ---
    "botao_expandir_pegadas": "button.ver-pegadas, a.detalhes-linha",
    "tabela_pegadas_linhas": "table#tabela-pegadas tbody tr, .modal-pegadas tbody tr",
    "col_prefixo_carro": "td:nth-child(1)",      # Ex: "4012"
    "col_tabela_carro": "td:nth-child(2)",       # Ex: "T01"
    "col_horario_pegada": "td:nth-child(3)",     # Ex: "04:45"
    "col_status_carro": "td:nth-child(4)",       # Ex: "EM OPERAÇÃO" / "ATRASADO"
    "botao_fechar_modal": "button.close, button:has-text('Fechar')",
}


def carregar_config_rpa() -> Dict[str, Any]:
    """Recarrega o arquivo .env local para refletir alterações feitas na UI."""
    load_dotenv(ENV_PATH, override=True)
    return {
        "url": os.getenv("GESTAO_URL", "").strip(),
        "url_efetivo": os.getenv("GESTAO_URL_EFETIVO", "").strip(),
        "usuario": os.getenv("GESTAO_USUARIO", "").strip(),
        "senha": os.getenv("GESTAO_SENHA", "").strip(),
        "mock_mode": os.getenv("RPA_MOCK_MODE", "true").strip().lower() in ("1", "true", "sim", "yes"),
        "headless": os.getenv("RPA_HEADLESS", "true").strip().lower() in ("1", "true", "sim", "yes"),
        "timeout_ms": int(os.getenv("RPA_TIMEOUT_MS", "25000")),
    }


def coletar_efetivo_gestao(
    linhas_alvo: List[Dict[str, Any]],
    data_ref: str,
    forcar_mock: Optional[bool] = None,
) -> Dict[str, Any]:
    """
    Executa a coleta de efetivo para a lista de linhas informada.

    Parâmetros:
        linhas_alvo: lista de dicts com ao menos {id, area_id, codigo, descricao, frota_padrao}
        data_ref: data no formato 'YYYY-MM-DD'
        forcar_mock: se True/False, sobrescreve RPA_MOCK_MODE do .env

    Retorno:
        {
            "ok": bool,
            "modo": "MOCK" | "PRODUCAO",
            "mensagem": str,
            "itens": [
                {
                    "area_id": int,
                    "linha_id": int,
                    "linha_codigo": str,
                    "previstos": int,
                    "realizados": int,
                    "pegadas": [
                        {"prefixo_carro": "4012", "tabela": "T01", "horario_pegada": "04:45", "status": "EM_OPERACAO"}
                    ]
                }
            ]
        }
    """
    cfg = carregar_config_rpa()
    usar_mock = cfg["mock_mode"] if forcar_mock is None else forcar_mock

    if not linhas_alvo:
        return {
            "ok": False,
            "modo": "MOCK" if usar_mock else "PRODUCAO",
            "mensagem": "Nenhuma linha cadastrada para a área selecionada.",
            "itens": [],
        }

    if usar_mock:
        return _executar_coleta_mock(linhas_alvo, data_ref)

    return _executar_coleta_playwright(linhas_alvo, data_ref, cfg)


# =============================================================================
# MODO MOCK (TESTE / SIMULAÇÃO REALISTA)
# =============================================================================

def _executar_coleta_mock(linhas_alvo: List[Dict[str, Any]], data_ref: str) -> Dict[str, Any]:
    """
    Gera dados operacionais realistas (previsto, realizado e horários de pegada)
    para validar o app completo antes de plugar os seletores reais do Gestão de Processos.
    """
    itens: List[Dict[str, Any]] = []
    rng = random.Random()

    for idx, linha in enumerate(linhas_alvo):
        frota_base = int(linha.get("frota_padrao") or 0)
        previstos = frota_base if frota_base > 0 else rng.randint(8, 16)

        # Simula efetivo realista entre 80% e 100%
        faltas_sim = rng.choices([0, 1, 2, 3], weights=[40, 35, 18, 7], k=1)[0]
        faltas_sim = min(faltas_sim, max(0, previstos - 1))
        realizados = max(0, previstos - faltas_sim)

        # Gera lista detalhada de horários de pegada para os carros que entraram na linha
        pegadas = []
        hora_base = datetime.strptime("04:30", "%H:%M") + timedelta(minutes=(idx * 7) % 30)
        prefixo_base = 4000 + ((int(linha["id"]) * 100) % 5000)

        for i in range(realizados):
            horario = (hora_base + timedelta(minutes=i * rng.randint(10, 16))).strftime("%H:%M")
            atrasado = rng.random() < 0.12
            pegadas.append(
                {
                    "prefixo_carro": str(prefixo_base + i * 3 + rng.randint(1, 2)),
                    "tabela": f"T{i + 1:02d}",
                    "horario_pegada": horario,
                    "status": "ATRASADO" if atrasado else "EM_OPERACAO",
                }
            )

        # Registra as tabelas descobertas (faltas) para conferência visual no detalhe
        for j in range(faltas_sim):
            horario_prev = (hora_base + timedelta(minutes=(realizados + j) * 14)).strftime("%H:%M")
            pegadas.append(
                {
                    "prefixo_carro": "—",
                    "tabela": f"T{realizados + j + 1:02d}",
                    "horario_pegada": horario_prev,
                    "status": "FALTA",
                }
            )

        itens.append(
            {
                "area_id": int(linha["area_id"]),
                "linha_id": int(linha["id"]),
                "linha_codigo": str(linha["codigo"]),
                "previstos": previstos,
                "realizados": realizados,
                "pegadas": pegadas,
            }
        )

    return {
        "ok": True,
        "modo": "MOCK",
        "mensagem": f"Coleta simulada (Modo Mock) concluída com sucesso para {len(itens)} linha(s) em {data_ref}.",
        "itens": itens,
    }


# =============================================================================
# MODO PRODUÇÃO (PLAYWRIGHT REAL — GESTÃO DE PROCESSOS)
# =============================================================================

def _executar_coleta_playwright(
    linhas_alvo: List[Dict[str, Any]],
    data_ref: str,
    cfg: Dict[str, Any],
) -> Dict[str, Any]:
    """
    Acessa o site "Gestão de Processos" com Playwright, realiza login e raspa
    os dados de efetivo e horários de pegada das linhas da área selecionada.
    """
    if not cfg["url"] or not cfg["usuario"] or not cfg["senha"]:
        return {
            "ok": False,
            "modo": "PRODUCAO",
            "mensagem": (
                "Credenciais incompletas para modo Produção. Configure GESTAO_URL, "
                "GESTAO_USUARIO e GESTAO_SENHA na aba 'Config. RPA' ou no arquivo .env."
            ),
            "itens": [],
        }

    try:
        from playwright.sync_api import sync_playwright, TimeoutError as PlaywrightTimeout
    except ImportError:
        return {
            "ok": False,
            "modo": "PRODUCAO",
            "mensagem": (
                "Playwright não está instalado. Execute 'pip install playwright' "
                "e 'playwright install chromium' no ambiente Python."
            ),
            "itens": [],
        }

    linhas_por_codigo = {str(l["codigo"]).strip().upper(): l for l in linhas_alvo}
    itens_coletados: List[Dict[str, Any]] = []
    timeout_ms = cfg["timeout_ms"]

    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=cfg["headless"])
            context = browser.new_context(viewport={"width": 1366, "height": 900})
            page = context.new_page()
            page.set_default_timeout(timeout_ms)

            try:
                # 1. Acessa a URL de login do Gestão de Processos
                page.goto(cfg["url"], wait_until="domcontentloaded")

                # 2. Preenche credenciais e faz login
                page.fill(SELECTORS["campo_usuario"], cfg["usuario"])
                page.fill(SELECTORS["campo_senha"], cfg["senha"])
                page.click(SELECTORS["botao_entrar"])
                page.wait_for_selector(SELECTORS["indicador_logado"], timeout=timeout_ms)

                # 3. Navega até a tela de Quadro de Efetivo
                if cfg["url_efetivo"]:
                    page.goto(cfg["url_efetivo"], wait_until="networkidle")
                else:
                    page.click(SELECTORS["menu_operacional"])
                    page.click(SELECTORS["submenu_efetivo"])

                # 4. Aplica filtro de data (formato BR DD/MM/YYYY — ajuste se o site usar ISO)
                data_br = datetime.strptime(data_ref, "%Y-%m-%d").strftime("%d/%m/%Y")
                if page.locator(SELECTORS["filtro_data"]).count() > 0:
                    page.fill(SELECTORS["filtro_data"], data_br)
                if page.locator(SELECTORS["botao_pesquisar"]).count() > 0:
                    page.click(SELECTORS["botao_pesquisar"])

                page.wait_for_selector(SELECTORS["tabela_efetivo_linhas"], timeout=timeout_ms)

                # 5. Lê as linhas da tabela de efetivo
                linhas_tr = page.locator(SELECTORS["tabela_efetivo_linhas"])
                total_tr = linhas_tr.count()

                for i in range(total_tr):
                    tr = linhas_tr.nth(i)
                    cod_txt = tr.locator(SELECTORS["col_codigo_linha"]).inner_text().strip().upper()

                    # Filtra apenas as linhas pertencentes à área selecionada
                    if cod_txt not in linhas_por_codigo:
                        continue

                    linha_db = linhas_por_codigo[cod_txt]
                    prev_txt = tr.locator(SELECTORS["col_carros_previstos"]).inner_text().strip()
                    real_txt = tr.locator(SELECTORS["col_carros_realizados"]).inner_text().strip()

                    previstos = _extrair_inteiro(prev_txt)
                    realizados = _extrair_inteiro(real_txt)

                    # 6. Coleta horários de pegada de cada carro (se botão de detalhe existir)
                    pegadas = []
                    btn_detalhe = tr.locator(SELECTORS["botao_expandir_pegadas"])
                    if btn_detalhe.count() > 0:
                        btn_detalhe.first.click()
                        page.wait_for_selector(SELECTORS["tabela_pegadas_linhas"], timeout=8000)
                        peg_trs = page.locator(SELECTORS["tabela_pegadas_linhas"])
                        for j in range(peg_trs.count()):
                            ptr = peg_trs.nth(j)
                            prefixo = ptr.locator(SELECTORS["col_prefixo_carro"]).inner_text().strip()
                            tabela = (
                                ptr.locator(SELECTORS["col_tabela_carro"]).inner_text().strip()
                                if ptr.locator(SELECTORS["col_tabela_carro"]).count() > 0
                                else ""
                            )
                            horario = ptr.locator(SELECTORS["col_horario_pegada"]).inner_text().strip()
                            status_raw = (
                                ptr.locator(SELECTORS["col_status_carro"]).inner_text().strip().upper()
                                if ptr.locator(SELECTORS["col_status_carro"]).count() > 0
                                else "EM_OPERACAO"
                            )
                            status_norm = _normalizar_status_pegada(status_raw)
                            pegadas.append(
                                {
                                    "prefixo_carro": prefixo,
                                    "tabela": tabela,
                                    "horario_pegada": horario,
                                    "status": status_norm,
                                }
                            )
                        if page.locator(SELECTORS["botao_fechar_modal"]).count() > 0:
                            page.locator(SELECTORS["botao_fechar_modal"]).first.click()

                    itens_coletados.append(
                        {
                            "area_id": int(linha_db["area_id"]),
                            "linha_id": int(linha_db["id"]),
                            "linha_codigo": cod_txt,
                            "previstos": previstos,
                            "realizados": realizados,
                            "pegadas": pegadas,
                        }
                    )

            except PlaywrightTimeout as exc:
                os.makedirs(DATA_DIR, exist_ok=True)
                screenshot_path = os.path.join(DATA_DIR, "rpa_erro.png")
                page.screenshot(path=screenshot_path, full_page=True)
                return {
                    "ok": False,
                    "modo": "PRODUCAO",
                    "mensagem": (
                        f"Tempo esgotado aguardando elemento no Gestão de Processos. "
                        f"Verifique os seletores em scraper_gestao.py (print salvo em data/rpa_erro.png). Detalhe: {exc}"
                    ),
                    "itens": [],
                }
            finally:
                browser.close()

        return {
            "ok": True,
            "modo": "PRODUCAO",
            "mensagem": f"Coleta RPA concluída: {len(itens_coletados)} linha(s) atualizada(s) em {data_ref}.",
            "itens": itens_coletados,
        }

    except Exception as exc:
        return {
            "ok": False,
            "modo": "PRODUCAO",
            "mensagem": f"Falha na execução do robô Playwright: {exc}",
            "itens": [],
        }


def _extrair_inteiro(texto: str) -> int:
    digitos = "".join(ch for ch in texto if ch.isdigit())
    return int(digitos) if digitos else 0


def _normalizar_status_pegada(status_raw: str) -> str:
    if "FALTA" in status_raw or "DESCOB" in status_raw:
        return "FALTA"
    if "ATRAS" in status_raw:
        return "ATRASADO"
    return "EM_OPERACAO"
