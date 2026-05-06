import streamlit as st
import auth
import uuid
import conversations
from agents.coordinator_agent import create_coordinator_agent

st.set_page_config(
    page_title="AiTravelPlanner",
    page_icon="✈️",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ===========================================================================
# CUSTOM CSS — Grafica migliorata
# ===========================================================================
CUSTOM_CSS = """
<style>
    /* === FONTS & GLOBAL === */
    @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap');

    html, body, [class*="css"] {
        font-family: 'Inter', -apple-system, BlinkMacSystemFont, sans-serif;
    }

    /* === SIDEBAR === */
    [data-testid="stSidebar"] {
        background: linear-gradient(180deg, #0f0c29 0%, #302b63 50%, #24243e 100%);
    }
    [data-testid="stSidebar"] * {
        color: #e0e0e0 !important;
    }
    [data-testid="stSidebar"] h1, [data-testid="stSidebar"] h2, [data-testid="stSidebar"] h3 {
        color: #ffffff !important;
    }
    [data-testid="stSidebar"] button {
        background: rgba(255,255,255,0.08) !important;
        border: 1px solid rgba(255,255,255,0.12) !important;
        border-radius: 10px !important;
        transition: all 0.2s ease !important;
    }
    [data-testid="stSidebar"] button:hover {
        background: rgba(255,255,255,0.16) !important;
        border-color: rgba(255,255,255,0.25) !important;
        transform: translateY(-1px);
    }

    /* === MAIN CONTENT === */
    .main-header {
        text-align: center;
        padding: 1rem 0 0.5rem 0;
    }
    .main-header .logo-text {
        font-size: 2.2rem;
        font-weight: 800;
        background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
        -webkit-background-clip: text;
        -webkit-text-fill-color: transparent;
        background-clip: text;
    }
    .main-header .subtitle {
        font-size: 1rem;
        color: #888;
        margin-top: -0.3rem;
    }

    /* === CHAT MESSAGES === */
    [data-testid="stChatMessage"] {
        border-radius: 16px !important;
        padding: 1rem 1.2rem !important;
        margin-bottom: 0.8rem !important;
        box-shadow: 0 2px 12px rgba(0,0,0,0.04) !important;
    }

    /* User message */
    [data-testid="stChatMessage"]:has([data-testid="chatAvatarIcon-user"]) {
        background: linear-gradient(135deg, #667eea15 0%, #764ba215 100%) !important;
        border: 1px solid #667eea30 !important;
    }

    /* Assistant message */
    [data-testid="stChatMessage"]:has([data-testid="chatAvatarIcon-assistant"]) {
        background: #ffffff !important;
        border: 1px solid #e8ecf1 !important;
    }

    /* === REASONING EXPANDER === */
    .reasoning-expander {
        margin: 0.5rem 0;
    }
    .reasoning-expander [data-testid="stExpander"] {
        background: #fef9e7 !important;
        border: 1px solid #f9e79f !important;
        border-radius: 10px !important;
    }
    .reasoning-expander [data-testid="stExpander"] summary {
        color: #7d6608 !important;
        font-weight: 600 !important;
        font-size: 0.85rem !important;
    }

    /* === TRAVEL CARDS === */
    .travel-card {
        background: #ffffff;
        border: 1px solid #e8ecf1;
        border-radius: 12px;
        padding: 1rem 1.2rem;
        margin: 0.6rem 0;
        box-shadow: 0 1px 4px rgba(0,0,0,0.04);
        transition: all 0.2s ease;
    }
    .travel-card:hover {
        box-shadow: 0 4px 16px rgba(0,0,0,0.08);
        transform: translateY(-2px);
    }
    .travel-card .card-title {
        font-weight: 700;
        font-size: 1rem;
        color: #1a1a2e;
    }
    .travel-card .card-price {
        font-weight: 700;
        font-size: 1.1rem;
        color: #667eea;
    }
    .travel-card .card-detail {
        font-size: 0.85rem;
        color: #888;
    }

    /* === CHAT INPUT === */
    [data-testid="stChatInput"] textarea {
        border-radius: 14px !important;
        border: 2px solid #e0e5ec !important;
        transition: border-color 0.2s ease !important;
    }
    [data-testid="stChatInput"] textarea:focus {
        border-color: #667eea !important;
        box-shadow: 0 0 0 3px rgba(102,126,234,0.15) !important;
    }

    /* === SCROLLBAR === */
    ::-webkit-scrollbar {
        width: 6px;
    }
    ::-webkit-scrollbar-track {
        background: transparent;
    }
    ::-webkit-scrollbar-thumb {
        background: #d0d5dd;
        border-radius: 3px;
    }
    ::-webkit-scrollbar-thumb:hover {
        background: #b0b5bd;
    }
</style>
"""

st.markdown(CUSTOM_CSS, unsafe_allow_html=True)

# ===========================================================================
# AUTH GUARD
# ===========================================================================
if not st.session_state.get("logged_in"):
    st.switch_page("main.py")

USER_ID = st.session_state.user_data["id_utente"]
USER_EMAIL = st.session_state.user_data.get("email", "")
USER_NAME = st.session_state.user_data.get("nome", "Viaggiatore")

# ===========================================================================
# INIT STATE
# ===========================================================================
if "nuova_chat_creata" not in st.session_state:
    st.session_state.nuova_chat_creata = True
if "titolo" not in st.session_state:
    st.session_state.titolo = "Ciao, pianifichiamo un nuovo viaggio insieme!"
if "cronologia" not in st.session_state:
    st.session_state.cronologia = conversations.get_sessioni_utente(USER_ID)
if "conversazione" not in st.session_state:
    st.session_state.conversazione = []
if "session_id_corrente" not in st.session_state:
    st.session_state.session_id_corrente = f"user_{USER_ID}_{uuid.uuid4()}"
if "coordinator_agent" not in st.session_state:
    try:
        agent = create_coordinator_agent(
            user_id=USER_ID,
            session_id=st.session_state.session_id_corrente,
        )
        st.session_state.coordinator_agent = agent
        st.session_state.coordinator_error = None
    except ValueError as exc:
        st.session_state.coordinator_agent = None
        st.session_state.coordinator_error = str(exc)

if st.session_state.get("coordinator_error"):
    st.error(st.session_state.coordinator_error)


# ===========================================================================
# SIDEBAR
# ===========================================================================
with st.sidebar:
    # Logo e brand
    st.markdown("""
    <div style="text-align: center; padding: 1rem 0 1.5rem 0;">
        <div style="font-size: 2rem;">✈️</div>
        <div style="font-size: 1.4rem; font-weight: 800; color: #ffffff; margin-top: 0.3rem;">
            Ai<span style="color: #ffd700;">Travel</span>Planner
        </div>
        <div style="font-size: 0.75rem; color: #aaa; margin-top: 0.2rem;">
            Il tuo travel advisor AI
        </div>
    </div>
    """, unsafe_allow_html=True)

    st.divider()

    # Nuova chat
    if st.button("➕ Nuova Chat", use_container_width=True, key="new_chat_btn"):
        st.session_state.nuova_chat_creata = True
        st.session_state.session_id_corrente = f"user_{USER_ID}_{uuid.uuid4()}"
        st.session_state.conversazione = []
        agent = create_coordinator_agent(
            user_id=USER_ID,
            session_id=st.session_state.session_id_corrente,
        )
        st.session_state.coordinator_agent = agent
        st.session_state.titolo = "Ciao, pianifichiamo un nuovo viaggio insieme!"
        st.rerun()

    st.divider()

    # Cronologia
    st.markdown("### 📚 Cronologia")
    for chat in st.session_state.cronologia:
        if chat["session_id"] == st.session_state.session_id_corrente:
            st.session_state.titolo = chat["titolo"]
        is_active = chat["session_id"] == st.session_state.session_id_corrente
        btn_label = ("🔹 " if is_active else "") + chat["titolo"][:40]
        if st.button(
            btn_label,
            key=chat["session_id"],
            use_container_width=True,
            type="secondary" if not is_active else "primary",
        ):
            st.session_state.nuova_chat_creata = False
            st.session_state.session_id_corrente = chat["session_id"]
            agent = create_coordinator_agent(
                user_id=USER_ID,
                session_id=chat["session_id"],
            )
            st.session_state.coordinator_agent = agent
            st.session_state.conversazione = conversations.get_chat_history(
                st.session_state.coordinator_agent,
                st.session_state.session_id_corrente,
            )
            st.rerun()

    st.divider()

    # Impostazioni Account
    with st.expander("⚙️ Impostazioni Account"):
        st.markdown(f"**👤 {USER_NAME}**")
        st.caption(f"📧 {USER_EMAIL}")
        st.divider()
        st.warning("⚠️ Zona Pericolosa")
        mail_canc = st.text_input(
            "Conferma email per cancellare account",
            key="delete_email_input",
        )
        if st.button("🗑️ Elimina Account", use_container_width=True, type="secondary"):
            if mail_canc == st.session_state.user_data["email"]:
                auth.cancellazione_utente(mail_canc)
                st.session_state.logged_in = False
                st.toast("Account eliminato con successo", icon="🗑️")
                st.rerun()
            else:
                st.error("Email non corrispondente")

    if st.button("🚪 Logout", use_container_width=True):
        st.session_state.clear()
        st.rerun()


# ===========================================================================
# MAIN CONTENT
# ===========================================================================

# Header
st.markdown(f"""
<div class="main-header">
    <div class="logo-text">✈️ AiTravelPlanner</div>
    <div class="subtitle">Ciao {USER_NAME}! Come posso aiutarti a pianificare il tuo prossimo viaggio?</div>
</div>
""", unsafe_allow_html=True)

st.divider()

# ===========================================================================
# RENDER CHAT HISTORY
# ===========================================================================
for i, message in enumerate(st.session_state.conversazione):
    with st.chat_message(message["role"]):
        st.markdown(message["content"])


# ===========================================================================
# CHAT INPUT
# ===========================================================================
prompt = st.chat_input("Descrivi il viaggio che desideri...")

if prompt:
    agent = st.session_state.coordinator_agent

    st.session_state.conversazione.append({"role": "user", "content": prompt})
    with st.chat_message("user"):
        st.markdown(prompt)

    response_text = ""
    with st.chat_message("assistant"):
        if agent is None:
            response_text = st.session_state.coordinator_error or "Agent non disponibile."
            st.error(response_text)
        else:
            try:
                with st.spinner("🧠 Elaborazione in corso..."):
                    response = agent.run(prompt)
                
                response_text = response.content if hasattr(response, "content") else str(response)
                st.markdown(response_text)
                    
            except Exception as exc:
                response_text = f"❌ Errore durante l'elaborazione: {exc}"
                st.markdown(response_text)

    st.session_state.conversazione.append({
        "role": "assistant",
        "content": response_text,
    })

    # Aggiorna titolo se e' una nuova chat
    if st.session_state.nuova_chat_creata:
        conversations.set_titolo_sessione(
            st.session_state.session_id_corrente,
            prompt,
        )
        st.session_state.cronologia = conversations.get_sessioni_utente(USER_ID)
        st.session_state.nuova_chat_creata = False
        st.rerun()
