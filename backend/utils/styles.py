# Theme color constants — import these in all pages
PRIMARY       = "#2563EB"   # main blue
PRIMARY_DARK  = "#1D4ED8"   # darker blue for hover
PRIMARY_LIGHT = "#EFF6FF"   # light blue background
PRIMARY_BORDER = "#BFDBFE"  # light blue border


def get_light_theme_css() -> str:
    return f"""
    <style>
    .stApp {{
        background-color: #F5F5F5 !important;
    }}

    [data-testid="stSidebar"] {{
        background-color: #FFFFFF !important;
        border-right: 1px solid #D0D0D0 !important;
    }}

    [data-testid="stMetric"] {{
        background-color: #FFFFFF;
        border: 1px solid #D0D0D0;
        border-radius: 10px;
        padding: 16px;
    }}

    .stApp, .stMarkdown, p, span, label {{
        color: #111111 !important;
    }}

    .stCaption {{
        color: #757575 !important;
    }}

    .stTextInput input, .stTextArea textarea {{
        background-color: #FFFFFF !important;
        border: 1.5px solid #BDBDBD !important;
        border-radius: 6px !important;
        color: #111111 !important;
    }}

    .stSelectbox > div > div {{
        background-color: #FFFFFF !important;
        border: 1.5px solid #BDBDBD !important;
        color: #111111 !important;
    }}

    /* Primary buttons — blue */
    div[data-testid="stButton"] > button[kind="primary"] {{
        background-color: {PRIMARY} !important;
        color: #FFFFFF !important;
        border: none !important;
        border-radius: 8px !important;
        font-weight: 600 !important;
    }}

    div[data-testid="stButton"] > button[kind="primary"]:hover {{
        background-color: {PRIMARY_DARK} !important;
    }}

    /* Secondary buttons */
    div[data-testid="stButton"] > button[kind="secondary"] {{
        background-color: #FFFFFF !important;
        color: #3D3D3D !important;
        border: 1.5px solid #BDBDBD !important;
        border-radius: 6px !important;
    }}

    /* Progress bars — blue */
    .stProgress > div > div > div > div {{
        background-color: {PRIMARY} !important;
    }}

    [data-testid="stExpander"] {{
        background-color: #FFFFFF !important;
        border: 1px solid #D0D0D0 !important;
        border-radius: 10px !important;
    }}

    hr {{
        border-color: #D0D0D0 !important;
    }}

    h1, h2, h3 {{
        color: #111111 !important;
        font-family: "Inter", "Helvetica Neue", Arial, sans-serif !important;
    }}

    [data-testid="stMetricLabel"] {{
        color: #757575 !important;
        font-size: 9px !important;
    }}

    [data-testid="stMetricValue"] {{
        color: #111111 !important;
        font-weight: 800 !important;
    }}

    .stCode {{
        background-color: #F0F0F0 !important;
        border: 1px solid #D0D0D0 !important;
        border-radius: 8px !important;
    }}
    </style>
    """


def inject_card_button_css():
    import streamlit as st
    st.markdown(
        f"""
        <style>
        [data-testid="column"] div[data-testid="stButton"] > button {{
            border-radius: 12px !important;
            padding: 20px 16px !important;
            min-height: 110px !important;
            width: 100% !important;
            white-space: pre-wrap !important;
            font-size: 13px !important;
            line-height: 1.6 !important;
            font-weight: 600 !important;
            text-align: center !important;
            transition: all 0.15s ease !important;
        }}

        [data-testid="column"] div[data-testid="stButton"] > button[kind="primary"] {{
            background-color: {PRIMARY} !important;
            color: #FFFFFF !important;
            border: 2px solid {PRIMARY} !important;
        }}

        [data-testid="column"] div[data-testid="stButton"] > button[kind="secondary"] {{
            background-color: #FFFFFF !important;
            color: #111111 !important;
            border: 1.5px solid #BDBDBD !important;
        }}

        [data-testid="column"] div[data-testid="stButton"] > button[kind="secondary"]:hover {{
            border-color: {PRIMARY} !important;
            color: {PRIMARY} !important;
        }}
        </style>
        """,
        unsafe_allow_html=True
    )


def render_brand_header(page_title: str, page_subtitle: str):
    import streamlit as st
    st.markdown(
        f"""
        <div style="
            background:#FFFFFF;
            border-bottom:1px solid #D0D0D0;
            padding:12px 24px;
            margin-bottom:16px;
        ">
            <div style="display:flex;align-items:center;
            justify-content:space-between;">
                <div>
                    <div style="font-size:16px;font-weight:700;
                    color:#111111;">{page_title}</div>
                    <div style="font-size:10px;color:#757575;margin-top:2px;">
                    {page_subtitle}</div>
                </div>
                <div style="display:flex;gap:8px;">
                    <div style="background:#EFF6FF;border:1px solid #BFDBFE;
                    border-radius:10px;padding:4px 10px;font-size:9px;
                    color:#2563EB;display:flex;align-items:center;gap:4px;">
                        <span style="width:8px;height:8px;border-radius:50%;
                        background:#2563EB;display:inline-block;"></span>
                        All agents active
                    </div>
                    <div style="background:#EFF6FF;border:1px solid #BFDBFE;
                    border-radius:10px;padding:4px 10px;
                    font-size:9px;color:#2563EB;">
                        GPT-4o-mini · ChromaDB
                    </div>
                </div>
            </div>
        </div>
        """,
        unsafe_allow_html=True
    )


def render_sidebar_brand():
    import streamlit as st
    st.sidebar.markdown(
        f"""
        <div style="display:flex;align-items:center;gap:10px;
        padding:14px 0 14px;border-bottom:1px solid #D0D0D0;
        margin-bottom:8px;">
            <div style="width:36px;height:36px;background:{PRIMARY};
            border-radius:8px;display:flex;align-items:center;
            justify-content:center;font-size:16px;flex-shrink:0;">🧭</div>
            <div>
                <div style="font-size:13px;font-weight:700;color:#111111;">
                    CareerPath AI
                </div>
                <div style="font-size:9px;color:#757575;">
                    Multi-Agent System
                </div>
            </div>
        </div>
        """,
        unsafe_allow_html=True
    )

    user = st.session_state.get("user")
    if user:
        initials = "".join(
            w[0].upper() for w in user["name"].split()[:2]
        )
        st.sidebar.markdown(
            f"""
            <div style="background:{PRIMARY_LIGHT};border:1px solid {PRIMARY_BORDER};
            border-radius:8px;padding:10px 12px;margin-bottom:8px;">
                <div style="display:flex;align-items:center;gap:8px;">
                    <div style="width:32px;height:32px;background:{PRIMARY};
                    border-radius:6px;display:flex;align-items:center;
                    justify-content:center;font-size:11px;font-weight:700;
                    color:#FFFFFF;flex-shrink:0;">{initials}</div>
                    <div>
                        <div style="font-size:11px;font-weight:600;
                        color:#111111;">{user['name']}</div>
                        <div style="font-size:9px;color:#757575;">
                        {user['email']}</div>
                    </div>
                </div>
            </div>
            """,
            unsafe_allow_html=True
        )
        if st.sidebar.button("Sign Out →", key="sidebar_signout"):
            for key in list(st.session_state.keys()):
                del st.session_state[key]
            st.rerun()