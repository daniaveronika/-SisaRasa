import streamlit as st

st.set_page_config(
    page_title="Test SisaRasa",
    page_icon="🥗",
    layout="wide"
)

st.title("SisaRasa Dashboard")
st.success("Streamlit berhasil berjalan!")

st.metric("Total Transaksi", 370)
st.metric("Total Pendapatan", "Rp 10.150.000")

st.write("Jika tulisan ini muncul, Streamlit berjalan normal.")
