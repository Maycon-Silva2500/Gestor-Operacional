"""
scraper_gestao.py — Módulo isolado de Automação Web (RPA) com Playwright
para coleta do Quadro de Efetivo no sistema "Gestão de Processos" (Grupo JAL).

FLUXO REAL MAPEADO (http://192.168.0.122):
1. Acessa http://192.168.0.122/login, preenche Usuário e Senha e clica em "Entrar".
2. Se aparecer a tela "/cadastrar_email", clica automaticamente em "Continuar sem cadastrar e-mail".
3. Para cada linha da Área ativa, navega direto para a URL de consulta do 2º turno:
   http://192.168.0.122/geope_gepco/efr/consultar_operacao?data_inicial=YYYY-MM-DD&data_final=YYYY-MM-DD&turno=2&linha=CODIGO&matricula=&carro=
4. Lê o total de carros realizados (card "Carros por turno" ou tabela) e extrai
   o Escalonamento (ESC.), Prefixo do Carro (incluindo CONT. e TU) e Horário de Pegada (HR. PEG.).
5. Calcula Faltas = Previstos (Frota Padrão da linha no app) - Realizados.
"""

import os
import random
import re
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional
from urllib.parse import urlencode, urlsplit

from dotenv import load_dotenv

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
ENV_PATH = os.path.join(BASE_DIR, ".env")
DATA_DIR = os.path.join(BASE_DIR, "data")

# =============================================================================
# SELETORES DO SISTEMA "GESTÃO DE PROCESSOS" (192.168.0.122)
# =============================================================================
SELECTORS = {
    # --- Tela de Login (/login) ---
    "campo_usuario": "input[name='usuario'], input[name='username'], input[name='login'], input[type='text']",
    "campo_senha": "input[name='senha'], input[name='password'], input[type='password']",
    "botao_entrar": "button:has-text('Entrar'), button[type='submit'], input[type='submit']",

    # --- Tela intermediária opcional (/cadastrar_email) ---
    "pular_email": "a:has-text('Continuar sem cadastrar e-mail'), button:has-text('Continuar sem cadastrar e-mail'), text=Continuar sem cadastrar e-mail",

    # --- Tela Consulta na Operação (/geope_gepco/efr/consultar_operacao) ---
    "tabela_operacao_linhas": "table tbody tr",
    "cabecalho_tabela": "table thead th",
}


def carregar_config_rpa() -> Dict[str, Any]:
    """Recarrega o arquivo .env local para refletir alterações feitas na UI."""
    load_dotenv(ENV_PATH, override=True)
    return {
        "url": os.getenv("GESTAO_URL", "http://192.168.0.122/login").strip(),
        "url_efetivo": os.getenv("GESTAO_URL_EFETIVO", "").strip(),
        "usuario": os.getenv("GESTAO_USUARIO", "").strip(),
        "senha": os.getenv("GESTAO_SENHA", "").strip(),
        "turno": os.getenv("GESTAO_TURNO", "2").strip() or "2",
        "mock_mode": os.getenv("RPA_MOCK_MODE", "true").strip().lower() in ("1", "true", "sim", "yes"),
        "headless": os.getenv("RPA_HEADLESS", "false").strip().lower() in ("1", "true", "sim", "yes"),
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
        linhas_alvo: lista de dicts com {id, area_id, codigo, descricao, frota_padrao}
        data_ref: data no formato 'YYYY-MM-DD'
        forcar_mock: se True/False, sobrescreve RPA_MOCK_MODE do .env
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
# MODO MOCK (TESTE / SIMULAÇÃO REALISTA — 2º TURNO)
# =============================================================================

def _executar_coleta_mock(linhas_alvo: List[Dict[str, Any]], data_ref: str) -> Dict[str, Any]:
    """Gera dados realistas no formato do 2º turno (Escalonamento + Carro + HR. PEG.)."""
    itens: List[Dict[str, Any]] = []
    rng = random.Random()

    for idx, linha in enumerate(linhas_alvo):
        frota_base = int(linha.get("frota_padrao") or 0)
        previstos = frota_base if frota_base > 0 else rng.randint(10, 18)

        faltas_sim = rng.choices([0, 1, 2, 3], weights=[40, 35, 18, 7], k=1)[0]
        faltas_sim = min(faltas_sim, max(0, previstos - 1))
        realizados = max(0, previstos - faltas_sim)

        pegadas = []
        hora_base = datetime.strptime("11:20", "%H:%M") + timedelta(minutes=(idx * 9) % 35)
        prefixo_base = 128010 + ((int(linha["id"]) * 17) % 300)

        for i in range(realizados):
            horario = (hora_base + timedelta(minutes=i * rng.randint(12, 18))).strftime("%H:%M")
            tag = "TU" if rng.random() < 0.15 else "EM_OPERACAO"
            prefixo = str(prefixo_base + i * 4)
            if tag == "TU":
                prefixo = f"{prefixo} TU"
            pegadas.append(
                {
                    "prefixo_carro": prefixo,
                    "tabela": f"ESC {i + 1}",
                    "horario_pegada": horario,
                    "status": tag,
                }
            )

        for j in range(faltas_sim):
            horario_prev = (hora_base + timedelta(minutes=(realizados + j) * 15)).strftime("%H:%M")
            pegadas.append(
                {
                    "prefixo_carro": "—",
                    "tabela": f"ESC {realizados + j + 1}",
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
        "mensagem": f"Coleta simulada (2º Turno / Modo Mock) concluída para {len(itens)} linha(s) em {data_ref}.",
        "itens": itens,
    }


# =============================================================================
# MODO PRODUÇÃO (PLAYWRIGHT REAL — GESTÃO DE PROCESSOS 192.168.0.122)
# =============================================================================

def _extrair_base_url(url_login: str) -> str:
    parts = urlsplit(url_login)
    if parts.scheme and parts.netloc:
        return f"{parts.scheme}://{parts.netloc}"
    return "http://192.168.0.122"


def _montar_url_consulta(cfg: Dict[str, Any], data_ref: str, codigo_linha: str) -> str:
    """
    Monta a URL direta da Consulta na Operação (2º turno):
    http://192.168.0.122/geope_gepco/efr/consultar_operacao?data_inicial=2026-12-17&data_final=2026-12-17&turno=2&linha=128001&matricula=&carro=
    """
    if cfg["url_efetivo"]:
        base_consulta = cfg["url_efetivo"].split("?")[0]
    else:
        base_consulta = f"{_extrair_base_url(cfg['url'])}/geope_gepco/efr/consultar_operacao"

    params = urlencode(
        {
            "data_inicial": data_ref,
            "data_final": data_ref,
            "turno": cfg["turno"],  # Padrão: "2" (2º turno)
            "linha": codigo_linha,
            "matricula": "",
            "carro": "",
        }
    )
    return f"{base_consulta}?{params}"


def _lancar_navegador(p, headless: bool):
    """
    Abre o navegador já instalado no Windows (Chrome ou Edge) sem precisar baixar
    o Chromium do Playwright (evita bloqueios de firewall/permissão em PCs de trabalho).
    Ordem de tentativa: Google Chrome -> Microsoft Edge -> Chromium do Playwright.
    """
    base_kwargs: Dict[str, Any] = {
        "headless": headless,
        "slow_mo": 0 if headless else 150,
    }
    if not headless:
        base_kwargs["args"] = ["--start-maximized"]

    erros = []
    for canal in ("chrome", "msedge", None):
        try:
            kwargs = dict(base_kwargs)
            if canal:
                kwargs["channel"] = canal
            return p.chromium.launch(**kwargs)
        except Exception as exc:
            erros.append(f"{canal or 'chromium'}: {exc}")

    raise RuntimeError(
        "Não foi possível abrir Google Chrome, Microsoft Edge ou Chromium. "
        f"Detalhes: {' | '.join(erros)}"
    )


def _executar_coleta_playwright(
    linhas_alvo: List[Dict[str, Any]],
    data_ref: str,
    cfg: Dict[str, Any],
) -> Dict[str, Any]:
    """
    Acessa o Gestão de Processos (192.168.0.122), faz login, pula a tela de
    cadastro de e-mail se aparecer, e consulta cada linha da área no 2º turno.
    """
    if not cfg["url"] or not cfg["usuario"] or not cfg["senha"]:
        return {
            "ok": False,
            "modo": "PRODUCAO",
            "mensagem": (
                "Credenciais incompletas para modo Produção. Configure URL (ex: http://192.168.0.122/login), "
                "Usuário e Senha na aba 'Áreas, Linhas & RPA → Robô RPA'."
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
                "e 'playwright install chromium'."
            ),
            "itens": [],
        }

    itens_coletados: List[Dict[str, Any]] = []
    timeout_ms = cfg["timeout_ms"]

    try:
        with sync_playwright() as p:
            browser = _lancar_navegador(p, headless=cfg["headless"])
            context_kwargs: Dict[str, Any] = {"ignore_https_errors": True}
            if cfg["headless"]:
                context_kwargs["viewport"] = {"width": 1440, "height": 900}
            else:
                context_kwargs["no_viewport"] = True

            context = browser.new_context(**context_kwargs)
            page = context.new_page()
            page.set_default_timeout(timeout_ms)

            try:
                # 1. Acessa a tela de Login
                page.goto(cfg["url"], wait_until="domcontentloaded")
                page.wait_for_selector(SELECTORS["campo_senha"], timeout=timeout_ms)

                # 2. Preenche Usuário e Senha e entra
                page.locator(SELECTORS["campo_usuario"]).first.fill(cfg["usuario"])
                page.locator(SELECTORS["campo_senha"]).first.fill(cfg["senha"])
                page.locator(SELECTORS["botao_entrar"]).first.click()

                # Aguarda sair da tela /login
                page.wait_for_load_state("networkidle")
                page.wait_for_timeout(800)

                # 3. Se cair na tela "Cadastre seu e-mail" (/cadastrar_email), clica em pular
                if "/cadastrar_email" in page.url or page.locator(SELECTORS["pular_email"]).count() > 0:
                    try:
                        page.locator(SELECTORS["pular_email"]).first.click()
                        page.wait_for_load_state("networkidle")
                        page.wait_for_timeout(600)
                    except Exception:
                        pass

                # Verifica se ainda está travado no login (usuário/senha inválidos)
                if "/login" in page.url:
                    os.makedirs(DATA_DIR, exist_ok=True)
                    page.screenshot(path=os.path.join(DATA_DIR, "rpa_erro.png"), full_page=True)
                    return {
                        "ok": False,
                        "modo": "PRODUCAO",
                        "mensagem": "Não foi possível entrar no Gestão de Processos. Verifique usuário e senha (print salvo em data/rpa_erro.png).",
                        "itens": [],
                    }

                # 4. Consulta cada linha da Área selecionada diretamente pela URL do 2º turno
                for linha_db in linhas_alvo:
                    cod_linha = str(linha_db["codigo"]).strip()
                    url_consulta = _montar_url_consulta(cfg, data_ref, cod_linha)

                    page.goto(url_consulta, wait_until="networkidle")
                    page.wait_for_timeout(700)

                    # Extrai cabeçalhos dinamicamente para não depender da ordem fixa das colunas
                    col_map = _mapear_colunas_tabela(page)
                    pegadas, escalonamentos_unicos = _extrair_pegadas_tabela(page, col_map)

                    # Tenta ler o total oficial do card "Carros por turno" (ex: "2º turno 17")
                    realizados_card = _extrair_carros_card(page, cfg["turno"])
                    if realizados_card is not None:
                        realizados = realizados_card
                    else:
                        realizados = len(escalonamentos_unicos) if escalonamentos_unicos else len(pegadas)

                    frota_padrao = int(linha_db.get("frota_padrao") or 0)
                    previstos = frota_padrao if frota_padrao > 0 else realizados

                    itens_coletados.append(
                        {
                            "area_id": int(linha_db["area_id"]),
                            "linha_id": int(linha_db["id"]),
                            "linha_codigo": cod_linha,
                            "previstos": previstos,
                            "realizados": realizados,
                            "pegadas": pegadas,
                        }
                    )

            except PlaywrightTimeout as exc:
                os.makedirs(DATA_DIR, exist_ok=True)
                page.screenshot(path=os.path.join(DATA_DIR, "rpa_erro.png"), full_page=True)
                return {
                    "ok": False,
                    "modo": "PRODUCAO",
                    "mensagem": (
                        f"Tempo esgotado no Gestão de Processos (print salvo em data/rpa_erro.png). Detalhe: {exc}"
                    ),
                    "itens": [],
                }
            finally:
                browser.close()

        return {
            "ok": True,
            "modo": "PRODUCAO",
            "mensagem": f"Coleta RPA (2º Turno) concluída: {len(itens_coletados)} linha(s) atualizada(s) em {data_ref}.",
            "itens": itens_coletados,
        }

    except Exception as exc:
        return {
            "ok": False,
            "modo": "PRODUCAO",
            "mensagem": f"Falha na execução do robô Playwright: {exc}",
            "itens": [],
        }


def _mapear_colunas_tabela(page) -> Dict[str, int]:
    """
    Identifica os índices das colunas ESC., CARRO, MOTORISTA e HR. PEG. pelo cabeçalho da tabela.
    Caso o cabeçalho não seja encontrado, usa os índices observados no sistema (0, 2, 7, 8).
    """
    padrao = {"esc": 0, "carro": 2, "motorista": 7, "hr_peg": 8}
    ths = page.locator(SELECTORS["cabecalho_tabela"])
    total = ths.count()
    if total == 0:
        return padrao

    mapa = dict(padrao)
    for idx in range(total):
        txt = ths.nth(idx).inner_text().strip().upper()
        if txt.startswith("ESC"):
            mapa["esc"] = idx
        elif "CARRO" in txt:
            mapa["carro"] = idx
        elif "MOTORISTA" in txt:
            mapa["motorista"] = idx
        elif "HR. PEG" in txt or "HR PEG" in txt or "PEGADA" in txt:
            mapa["hr_peg"] = idx
    return mapa


def _extrair_pegadas_tabela(page, col_map: Dict[str, int]):
    """Lê todas as linhas da tabela de operação (Escalonamento, Carro, Horário de Pegada)."""
    pegadas: List[Dict[str, Any]] = []
    escalonamentos_unicos = set()

    trs = page.locator(SELECTORS["tabela_operacao_linhas"])
    total_tr = trs.count()

    for i in range(total_tr):
        tds = trs.nth(i).locator("td")
        qtd_cols = tds.count()
        if qtd_cols < 4:
            continue

        esc_txt = tds.nth(col_map["esc"]).inner_text().strip() if col_map["esc"] < qtd_cols else ""
        carro_txt = tds.nth(col_map["carro"]).inner_text().strip() if col_map["carro"] < qtd_cols else ""
        carro_txt = re.sub(r"\s+", " ", carro_txt).strip()
        hr_peg_txt = tds.nth(col_map["hr_peg"]).inner_text().strip() if col_map["hr_peg"] < qtd_cols else ""

        if not carro_txt and not esc_txt:
            continue

        upper_carro = carro_txt.upper()
        if "CONT" in upper_carro:
            status = "CONTINUACAO"
        elif "TU" in upper_carro.split():
            status = "TU"
        else:
            status = "EM_OPERACAO"

        # Para contagem de carros/escalonamentos realizados sem duplicar CONT. no mesmo escalonamento
        if esc_txt:
            escalonamentos_unicos.add(esc_txt)
        else:
            escalonamentos_unicos.add(f"ROW_{i}")

        pegadas.append(
            {
                "prefixo_carro": carro_txt or "—",
                "tabela": f"ESC {esc_txt}" if esc_txt else f"#{i + 1}",
                "horario_pegada": hr_peg_txt or "--:--",
                "status": status,
            }
        )

    return pegadas, escalonamentos_unicos


def _extrair_carros_card(page, turno: str) -> Optional[int]:
    """
    Lê o número exibido no card 'Carros por turno' (ex: '2º turno 17').
    """
    try:
        body_text = page.locator("body").inner_text()
        # Procura padrão como "2º turno 17" ou "2° turno\n17" perto de "Carros por turno"
        match_secao = re.search(r"Carros por turno(.{0,120})", body_text, re.IGNORECASE | re.DOTALL)
        trecho = match_secao.group(1) if match_secao else ""
        if trecho:
            match_num = re.search(rf"{re.escape(turno)}[º°o]?\s*turno\s*[:\-]?\s*(\d+)", trecho, re.IGNORECASE)
            if match_num:
                return int(match_num.group(1))
    except Exception:
        pass
    return None
