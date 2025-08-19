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
    response = requests.get(url, headers=HEADERS)
    response.raise_for_status()
    return response.json()["result"]["entities"]

def get_last_test_run_stats(project_code):
    url = f"{QASE_API_URL}/run/{project_code}?limit=1&offset=0&sort=-id"
    response = requests.get(url, headers=HEADERS)
    response.raise_for_status()
    runs = response.json()["result"]["entities"]
    if not runs:
        return None
    return runs[0].get("stats", {})

def load_data():
    projects = get_projects()
    if not projects:
        return pd.DataFrame()  # Sem dados

    metrics = []
    for project in projects:
        code = project["code"]
        title = project["title"]

        total_cases = project["counts"]["cases"]

        stats = get_last_test_run_stats(code) or {}
        passed = stats.get("passed", 0)
        failed = stats.get("failed", 0)
        blocked = stats.get("blocked", 0)
        skipped = stats.get("skipped", 0)
        untested = stats.get("untested", total_cases - (passed + failed + blocked))

        executed = passed + failed + blocked
        cobertura = (executed / total_cases * 100) if total_cases > 0 else 0
        cobertura = min(round(cobertura, 2), 100)  # Cap 100%

        total_defects = project["counts"]["defects"]["total"]
        open_ = project["counts"]["defects"]["open"]
        resolved = total_defects - open_

        metrics.append({
            "Projeto": title,
            "Casos Totais": total_cases,
            "Executados": executed,
            "Passaram": passed,
            "Falharam": failed,
            "Bloqueados": blocked,
            "Não Executados": untested,
            "Cobertura (%)": cobertura,
            "Defeitos Totais": total_defects,
            "Resolvidos": resolved,
            "Abertos": open_
        })

    return pd.DataFrame(metrics)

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
    cols[0].metric("Casos Totais", int(totals["Casos Totais"]))
    cols[1].metric("Casos Executados", int(totals["Executados"]))
    cols[2].metric("Cobertura Média (%)", round(df["Cobertura (%)"].mean(), 2))

    cols = st.columns(3)
    cols[0].metric("Passaram", int(totals["Passaram"]))
    cols[1].metric("Falharam", int(totals["Falharam"]))
    cols[2].metric("Bloqueados", int(totals["Bloqueados"]))

    cols = st.columns(3)
    cols[0].metric("Não Executados", int(totals["Não Executados"]))
    cols[1].metric("Defeitos Totais", int(totals["Defeitos Totais"]))
    cols[2].metric("Defeitos Abertos", int(totals["Abertos"]))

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
