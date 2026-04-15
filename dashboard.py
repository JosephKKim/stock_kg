import streamlit as st
import pandas as pd
import sqlite3
import networkx as nx
from pyvis.network import Network
import streamlit.components.v1 as components
import os

# 페이지 설정
st.set_page_config(layout="wide", page_title="StockKG Dashboard")
st.title("StockKG: Local Bitemporal Knowledge Graph")

DB_PATH = "data/stockkg.db"

@st.cache_data
def load_data(query: str):
    if not os.path.exists(DB_PATH):
        return pd.DataFrame()
    with sqlite3.connect(DB_PATH) as conn:
        return pd.read_sql_query(query, conn)

tab1, tab2, tab3 = st.tabs(["테이블 데이터 조회", "Knowledge Graph 시각화", "최신 뉴스 목록"])

with tab1:
    st.header("🗄️ Database Tables")
    table_choice = st.selectbox("조회할 테이블을 선택하세요", ["Company", "Fact", "News"])
    
    if table_choice == "Company":
        df = load_data("SELECT * FROM Company")
        st.dataframe(df, use_container_width=True)
    elif table_choice == "Fact":
        status_filter = st.radio("상태 필터", ["ALL", "ACTIVE", "SUPERSEDED"], horizontal=True)
        query = "SELECT * FROM Fact"
        if status_filter != "ALL":
            query += f" WHERE status = '{status_filter}'"
        df = load_data(query)
        st.dataframe(df, use_container_width=True)
    elif table_choice == "News":
        df = load_data("SELECT * FROM News ORDER BY collected_at DESC")
        st.dataframe(df, use_container_width=True)

with tab2:
    st.header("🕸️ Knowledge Graph (ACTIVE Facts)")
    
    # 그래프 생성을 위한 데이터 로드 (ACTIVE 팩트와 회사 이름 조인)
    graph_query = """
    SELECT 
        c.name as subject_name,
        c.node_id as subject_id,
        f.predicate,
        f.object_value,
        f.confidence
    FROM Fact f
    JOIN Company c ON f.subject_id = c.node_id
    WHERE f.status = 'ACTIVE'
    """
    
    df_graph = load_data(graph_query)
    
    if df_graph.empty:
        st.info("시각화할 그래프 데이터(ACTIVE 팩트)가 없습니다. 먼저 파이프라인을 실행하여 데이터를 적재해주세요.")
    else:
        # PyVis 렌더링
        net = Network(height="700px", width="100%", directed=True, bgcolor="#ffffff", font_color="black")
        
        # Neo4j와 유사한 Physics 효과 설정
        net.barnes_hut(gravity=-8000, central_gravity=0.3, spring_length=150, spring_strength=0.05, damping=0.09)

        edges_added = set()
        
        for _, row in df_graph.iterrows():
            subj = row['subject_name']
            obj = row['object_value']
            pred = row['predicate']
            
            # 노드 추가 (Company 노드는 파란색, Value 노드는 주황색)
            net.add_node(subj, label=subj, color="#4CAF50", shape="dot", size=25, title=f"Company: {subj}")
            net.add_node(obj, label=obj, color="#FF9800", shape="box", size=15, title=f"Value: {obj}")
            
            # 중복 엣지 방지
            edge_key = (subj, obj, pred)
            if edge_key not in edges_added:
                # 엣지 추가 (관계 라벨)
                net.add_edge(subj, obj, title=pred, label=pred, color="#9E9E9E", arrows="to")
                edges_added.add(edge_key)

        # HTML로 저장 후 Streamlit에 임베드
        try:
            path = "graph.html"
            net.save_graph(path)
            
            with open(path, "r", encoding="utf-8") as f:
                html_data = f.read()
                
            components.html(html_data, height=710)
        except Exception as e:
            st.error(f"그래프 렌더링 중 오류 발생: {e}")

with tab3:
    st.header("📰 실시간 데이터 상태")
    st.markdown("로컬 DB에 적재된 최신 뉴스와 팩트를 확인할 수 있습니다.")
    news_df = load_data("SELECT title, source_name, collected_at FROM News ORDER BY collected_at DESC LIMIT 10")
    if not news_df.empty:
        for _, row in news_df.iterrows():
            st.markdown(f"- **{row['title']}** ({row['source_name']}, {row['collected_at']})")
