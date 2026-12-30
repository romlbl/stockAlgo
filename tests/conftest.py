import pytest
import streamlit as st


@pytest.fixture(autouse=True)
def fresh_streamlit_cache():
    st.cache_resource.clear()
