import streamlit as st
import requests
import pandas as pd
import altair as alt


API_URL = "http://127.0.0.1:8000"


def main():
    st.set_page_config(
        page_title="NeurSQL",
        page_icon="🔍",
        layout="wide"
    )

    st.title("NeurSQL - 自然语言 SQL 查询")

    with st.sidebar:
        st.header("设置")
        
        try:
            response = requests.get(f"{API_URL}/databases")
            response.raise_for_status()
            databases = response.json()
            
            db_names = [db["name"] for db in databases]
            if db_names:
                db_name = st.selectbox("选择数据库", db_names)
            else:
                st.warning("暂无数据库连接")
                db_name = None
        except Exception as e:
            st.error(f"获取数据库列表失败: {str(e)}")
            db_name = None
        
        use_rag = st.checkbox("启用 RAG 增强", value=True)

    question = st.text_input("输入你的问题", placeholder="例如：查询所有产品")

    if st.button("查询"):
        if question and db_name:
            with st.spinner("正在查询..."):
                payload = {
                    "question": question,
                    "db_name": db_name,
                    "use_rag": use_rag
                }
                
                try:
                    response = requests.post(f"{API_URL}/query", json=payload)
                    response.raise_for_status()
                    result = response.json()
                    
                    if result["success"]:
                        st.success("查询成功！")
                        
                        with st.expander("SQL 代码"):
                            st.code(result["sql"], language="sql")
                        
                        if result["result"] and result["result"]["rows"]:
                            df = pd.DataFrame(
                                result["result"]["rows"],
                                columns=result["result"]["columns"]
                            )
                            st.dataframe(df)
                            
                            if len(df.columns) == 2:
                                try:
                                    df[df.columns[1]] = pd.to_numeric(df[df.columns[1]])
                                    
                                    chart = alt.Chart(df).mark_bar().encode(
                                        x=alt.X(df.columns[0], sort=None),
                                        y=df.columns[1]
                                    ).properties(
                                        title="查询结果图表"
                                    )
                                    st.altair_chart(chart, use_container_width=True)
                                except:
                                    pass
                        
                        if result["explanation"]:
                            st.subheader("结果解释")
                            st.write(result["explanation"])
                    else:
                        st.error(f"错误: {result['error']}")
                        if result.get("error_code"):
                            st.info(f"错误代码: {result['error_code']}")
                        
                except Exception as e:
                    st.error(f"请求失败: {str(e)}")
        else:
            st.warning("请输入问题并选择数据库")

    st.markdown("---")
    st.markdown("NeurSQL v0.1.0")


if __name__ == "__main__":
    main()
