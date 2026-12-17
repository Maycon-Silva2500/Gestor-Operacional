# Gestor Operacional CCO — App Local de Apoio Operacional e Diário de Bordo

Aplicativo **100% local (Windows)** para rotina de monitoramento operacional de frota de ônibus (estilo CCO), com banco **SQLite local**, **Diário de Bordo**, **Quadro de Efetivo com Robô RPA (Playwright)**, **Relatórios Consolidados** e **Dashboard Interativo (Chart.js)**.

---

## Estrutura do Projeto

```text
Gestor-Operacional/
├── app.py                  # Servidor Flask, API REST, agendador RPA e exportação CSV/WhatsApp
├── database.py             # Schema SQLite local, seed inicial e consultas consolidadas
├── scraper_gestao.py       # Robô RPA isolado (Playwright) com seletores comentados + Modo Mock
├── requirements.txt        # Dependências Python
├── iniciar.bat             # Executável de 2 cliques no Windows (cria venv, instala e abre o app)
├── .env.example            # Modelo de configuração local (.env)
├── data/                   # Banco operacional.db criado automaticamente na primeira execução
└── static/
    ├── index.html          # Interface SPA Dark Mode CCO
    ├── css/styles.css      # Design System Dark Mode de alto contraste
    └── js/
        ├── api.js          # Cliente HTTP para a API local
        ├── charts.js       # Gráficos Chart.js (Efetivo + Meta, Distribuição, Evolução Diária)
        └── app.js          # Controlador da interface
```

---

## Instalação e Execução no Windows (Passo a Passo)

1. **Pré-requisito:** Instale o **Python 3.10+** em [python.org/downloads](https://www.python.org/downloads/) (na tela de instalação, marque **"Add Python to PATH"**).
2. **Baixe ou extraia** esta pasta em qualquer local do seu PC (ex: `C:\CCO\Gestor-Operacional`).
3. **Dê dois cliques em `iniciar.bat`**:
   - Na primeira vez, ele cria automaticamente o ambiente virtual `.venv`, instala o `Flask`, `python-dotenv`, `Playwright` e baixa o navegador Chromium do robô.
   - Em seguida, inicia o servidor local e abre automaticamente o navegador em **`http://localhost:5000`**.
4. Nas próximas vezes, o `iniciar.bat` abre o aplicativo em cerca de 2 segundos.

---

## Como Configurar o Robô RPA ("Gestão de Processos")

Por padrão, o app inicia em **Modo Mock (`RPA_MOCK_MODE=true`)** para você testar imediatamente o botão **"Atualizar Efetivo (Gestão de Processos)"** e visualizar os horários de pegada, faltas e gráficos.

Quando quiser conectar ao site real **Gestão de Processos**:

1. No app, acesse **Áreas, Linhas & RPA → Robô RPA (Gestão de Processos)**.
2. Informe a **URL de login**, **URL direta do efetivo** (se houver), **usuário** e **senha** (tudo fica salvo somente no arquivo `.env` local da sua pasta).
3. Desmarque **"Modo Mock / Teste"** e (na primeira validação) desmarque **"Headless"** para assistir o navegador preenchendo a tela.
4. Abra o arquivo `scraper_gestao.py` e ajuste o dicionário `SELECTORS` conforme o HTML real do site (use `F12` no navegador para inspecionar os campos e colunas da tabela).
5. Caso algum seletor falhe por tempo esgotado, o robô salva automaticamente uma captura de tela em `data/rpa_erro.png` para facilitar o diagnóstico.
