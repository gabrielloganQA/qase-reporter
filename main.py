import os
import requests
import pandas as pd
import streamlit as st
import plotly.express as px
from datetime import datetime
from dotenv import load_dotenv

# -------------------- Carregar ENV --------------------
load_dotenv()

QASE_API_URL = os.getenv("QASE_API_URL", "https://api.qase.io/v1")
QASE_API_TOKEN = os.getenv("QASE_API_TOKEN")

HEADERS = {"Token": QASE_API_TOKEN, "accept": "application/json"}

# -------------------- Funções --------------------
def get_projects():
    url = f"{QASE_API_URL}/project?limit=100"
    r = requests.get(url, headers=HEADERS)
    r.raise_for_status()
    return r.json()["result"]["entities"]

def get_last_test_run_stats(project_code):
    url = f"{QASE_API_URL}/run/{project_code}?limit=1&offset=0&sort=-id"
    r = requests.get(url, headers=HEADERS)
    r.raise_for_status()
    runs = r.json()["result"]["entities"]
    if not runs:
        return {}
    return runs[0].get("stats", {}) or {}

def load_data():
    projects = get_projects()
    if not projects:
        return pd.DataFrame()

    metrics = []
    for project in projects:
        code = project.get("code")
        title = project.get("title", code)

        # Totais do PROJETO (denominador único)
        total_cases = int(project.get("counts", {}).get("cases", 0))

        # Stats do ÚLTIMO RUN (podem cobrir só parte dos casos)
        stats = get_last_test_run_stats(code)

        passed  = int(stats.get("passed", 0))
        failed  = int(stats.get("failed", 0))
        blocked = int(stats.get("blocked", 0))

        # Executados = apenas os que tiveram resultado
        executed_raw = passed + failed + blocked
        executed = min(executed_raw, total_cases)  # nunca maior que o total do projeto

        # Não executados calculado SEM misturar com "untested"/"skipped" do run
        nao_executados = max(total_cases - executed, 0)

        # Cobertura em %
        cobertura = round((executed / total_cases * 100), 2) if total_cases > 0 else 0.0

        # Defeitos
        defects = project.get("counts", {}).get("defects", {}) or {}
        total_defects = int(defects.get("total", 0))
        open_ = int(defects.get("open", 0))
        resolved = max(total_defects - open_, 0)

        metrics.append({
            "Projeto": title,
            "Casos Totais": total_cases,
            "Executados": executed,
            "Passaram": passed,
            "Falharam": failed,
            "Bloqueados": blocked,
            "Não Executados": nao_executados,
            "Cobertura (%)": cobertura,
            "Defeitos Totais": total_defects,
            "Resolvidos": resolved,
            "Abertos": open_
        })

    # Garantia extra de consistência por linha
    df = pd.DataFrame(metrics)
    if not df.empty:
        df["Executados"] = df[["Executados", "Casos Totais"]].min(axis=1)
        df["Não Executados"] = (df["Casos Totais"] - df["Executados"]).clip(lower=0)
        df["Cobertura (%)"] = df.apply(
            lambda r: round((r["Executados"] / r["Casos Totais"] * 100), 2) if r["Casos Totais"] > 0 else 0.0,
            axis=1
        )
    return df

# -------------------- Streamlit Dashboard --------------------
st.set_page_config(page_title="Dashboard QA", page_icon="📊", layout="wide")
st.title("📊 Dashboard QA - Projetos Qase.io")

# -------------------- Botão de atualização --------------------
if "reload" not in st.session_state:
    st.session_state.reload = False

if st.button("🔄 Atualizar Dashboard"):
    st.session_state.reload = True

if st.session_state.reload:
    st.session_state.reload = False
    st.query_params["reload"] = [str(datetime.now())]

# -------------------- Carregar Dados --------------------
with st.spinner("Carregando dados..."):
    df = load_data()

if df.empty:
    st.warning("Nenhum dado disponível para exibir.")
else:
    # -------------------- Cards Principais --------------------
    totals = df.sum(numeric_only=True)
    cols = st.columns(3)
    total_cases = int(totals.get("Casos Totais", 0))
    total_executed = int(totals.get("Executados", 0))
    cobertura_global = round((total_executed / total_cases * 100), 2) if total_cases > 0 else 0.0
    cols[0].metric("Casos Totais", total_cases)
    cols[1].metric("Casos Executados", total_executed)
    cols[2].metric("Cobertura Global (%)", cobertura_global)

    cols = st.columns(3)
    cols[0].metric("Passaram", int(totals.get("Passaram", 0)))
    cols[1].metric("Falharam", int(totals.get("Falharam", 0)))
    cols[2].metric("Bloqueados", int(totals.get("Bloqueados", 0)))

    cols = st.columns(3)
    cols[0].metric("Não Executados", int(totals.get("Não Executados", 0)))
    cols[1].metric("Defeitos Totais", int(totals.get("Defeitos Totais", 0)))
    cols[2].metric("Defeitos Abertos", int(totals.get("Abertos", 0)))

    # -------------------- Gráficos --------------------
    st.subheader("📈 Execução de Testes por Projeto")
    if df[["Passaram","Falharam","Bloqueados","Não Executados"]].sum().sum() == 0:
        st.info("Nenhum dado de execução disponível para os projetos.")
    else:
        fig_exec = px.bar(
            df,
            x="Projeto",
            y=["Passaram", "Falharam", "Bloqueados", "Não Executados"],
            title="Resultados de Testes por Projeto",
            barmode="group",
            color_discrete_map={
                "Passaram": "green",
                "Falharam": "red",
                "Bloqueados": "orange",
                "Não Executados": "gray"
            }
        )
        st.plotly_chart(fig_exec, use_container_width=True)

    st.subheader("🐞 Defeitos por Projeto")
    if df[["Abertos","Resolvidos","Defeitos Totais"]].sum().sum() == 0:
        st.info("Nenhum dado de defeitos disponível para os projetos.")
    else:
        fig_def = px.bar(
            df,
            x="Projeto",
            y=["Abertos", "Resolvidos", "Defeitos Totais"],
            title="Defeitos Totais / Abertos / Resolvidos",
            barmode="group",
            color_discrete_map={
                "Abertos": "red",
                "Resolvidos": "green",
                "Defeitos Totais": "blue"
            }
        )
        st.plotly_chart(fig_def, use_container_width=True)

    st.subheader("🥧 Cobertura de Testes (%)")
    if df["Cobertura (%)"].sum() == 0:
        st.info("Nenhum dado de cobertura disponível para os projetos.")
    else:
        fig_cov = px.bar(
            df,
            x="Projeto",
            y="Cobertura (%)",
            title="Cobertura de Testes por Projeto (%)",
            text="Cobertura (%)",
            color="Cobertura (%)",
            color_continuous_scale=px.colors.sequential.Teal
        )
        st.plotly_chart(fig_cov, use_container_width=True)

    # -------------------- Tabela Detalhada --------------------
    st.subheader("📋 Tabela Detalhada")
    st.dataframe(df, use_container_width=True)
