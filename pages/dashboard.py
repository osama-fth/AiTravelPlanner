import streamlit as st
import auth
import uuid
import conversations
from agents.coordinator_agent import create_coordinator_agent

st.set_page_config(page_title="AITravelPlanner")

if not st.session_state.get("logged_in"):
    st.switch_page("main.py")

st.markdown(
    """
    <style>
        /* Prende esattamente il bg del main di Streamlit */
        .header-fisso {
            position: fixed;
            top: 60px;
            left: 312px;
            width: calc(100vw - 312px);
            height: 60px;
            z-index: 999999;
            padding: 10px 20px;
            border-bottom: 1px solid rgba(128,128,128,0.3);
            display: flex;
            align-items: center;

            /* Opzione 1: vetro smerigliato, funziona sempre */
            background-color: transparent;
            backdrop-filter: blur(12px);
            -webkit-backdrop-filter: blur(12px);
        }
    </style>
""",
    unsafe_allow_html=True,
)


USER_ID = st.session_state.user_data["id_utente"]

# Inizializzazione stato
if "nuova_chat_creata" not in st.session_state:
    st.session_state.nuova_chat_creata = True
if "titolo" not in st.session_state:
    st.session_state.titolo = f"Ciao {st.session_state.user_data['nome']}, pianifichiamo un nuovo viaggio insieme!"
if "cronologia" not in st.session_state:
    st.session_state.cronologia = conversations.get_sessioni_utente(USER_ID)
if "conversazione" not in st.session_state:
    st.session_state.conversazione = []
if "session_id_corrente" not in st.session_state:
    st.session_state.session_id_corrente = f"user_{USER_ID}_{uuid.uuid4()}"
if "coordinator_agent" not in st.session_state:
    try:
        st.session_state.coordinator_agent = create_coordinator_agent(
            user_id=USER_ID,
            session_id=st.session_state.session_id_corrente,
        )
        st.session_state.coordinator_error = None
    except ValueError as exc:
        st.session_state.coordinator_agent = None
        st.session_state.coordinator_error = str(exc)

if st.session_state.get("coordinator_error"):
    st.error(st.session_state.coordinator_error)

# ----------------------------- SIDEBAR ----------------------------- #
st.markdown(
    """
    <style>
        [data-testid="stSidebarUserContent"] {
            padding: 0px;
        }

        [data-testid="stSidebar"] button[kind="secondary"] {
            border: 1px solid transparent;
            text-align: left; /* Allinea il testo a sinistra */
            padding-left: 15px;
            transition: all 0.2s ease-in-out;
        }      

        [data-testid="stSidebar"] button[kind="secondary"]:hover {
            background-color: rgba(128,128,128,0.1);
            border-color: #667eea;
            
        }

        [data-testid="stSidebar"] button[kind="primary"] {
            border-right: none;
            border-top: none;
            border-bottom: none;
            text-align: left;
            font-weight: 600;
        }
        
        [data-testid="stSidebar"] .stButton > button > div > p {
            width: 100%;
            text-align: left;
        }
        
        div.st-key-cronologia_container {            
            max-height: 55vh;            
            overflow-y: auto;
            padding: 5px;
        }
        
    </style>
""",
    unsafe_allow_html=True,
)

# ----------------------------- SIDEBAR ----------------------------- #
with st.sidebar:

    col1, col2 = st.columns([4, 1])
    with col1:
        st.markdown("### AITravelPlanner")
    with col2:
        if st.button(
            "+", key="btn_nuova_chat", use_container_width=True, type="primary"
        ):
            st.session_state.nuova_chat_creata = True
            st.session_state.session_id_corrente = f"user_{USER_ID}_{uuid.uuid4()}"
            st.session_state.conversazione = []
            st.session_state.coordinator_agent = create_coordinator_agent(
                user_id=USER_ID,
                session_id=st.session_state.session_id_corrente,
            )
            st.session_state.titolo = f"Ciao {st.session_state.user_data['nome']}, pianifichiamo un nuovo viaggio insieme!"
            st.rerun()

    with st.expander("⚙️ Impostazioni Account"):
        st.warning("⚠️ Zona Pericolosa")
        mail_canc = st.text_input("Conferma email per cancellare account")
        if st.button("🗑️ Elimina definitivamente", use_container_width=True):
            if mail_canc == st.session_state.user_data["email"]:
                auth.cancellazione_utente(mail_canc)
                st.session_state.logged_in = False
                st.rerun()

    st.markdown("### Cronologia")

    with st.container(border=True, key="cronologia_container"):
        for chat in st.session_state.cronologia:
            if chat["session_id"] == st.session_state.session_id_corrente:
                st.session_state.titolo = chat["titolo"]

            is_active = chat["session_id"] == st.session_state.session_id_corrente

            if st.button(
                chat["titolo"],
                key=chat["session_id"],
                use_container_width=True,
                type="primary" if is_active else "secondary",
            ):
                st.session_state.nuova_chat_creata = False
                st.session_state.session_id_corrente = chat["session_id"]
                st.session_state.conversazione = conversations.get_chat_history(
                    st.session_state.coordinator_agent,
                    st.session_state.session_id_corrente,
                )
                st.session_state.coordinator_agent = create_coordinator_agent(
                    user_id=USER_ID,
                    session_id=chat["session_id"],
                )
                st.rerun()

    if st.button("Logout", use_container_width=True):
        st.session_state.clear()
        st.rerun()

# ----------------------------- MAIN ----------------------------- #
st.markdown(
    f"""<div class="header-fisso">
        <h2>{st.session_state.titolo}</h2>
    </div>""",
    unsafe_allow_html=True,
)

for message in st.session_state.conversazione:
    with st.chat_message(message["role"]):
        st.markdown(message["content"])

prompt = st.chat_input("Come posso aiutarti?")
if prompt:
    with st.chat_message("user"):
        st.markdown(prompt)
    st.session_state.conversazione.append({"role": "user", "content": prompt})

    with st.chat_message("assistant"):
        with st.spinner("Sto contattando lo Scout..."):
            if st.session_state.coordinator_agent is None:
                response_text = (
                    st.session_state.coordinator_error
                    or "Coordinator non disponibile. Riprova più tardi."
                )
            else:
                try:
                    response = st.session_state.coordinator_agent.run(prompt)
                    response_text = (
                        response.content
                        if hasattr(response, "content")
                        else str(response)
                    )
                except Exception as exc:
                    response_text = f"Errore durante la richiesta: {exc}"
        st.markdown(response_text)

    st.session_state.conversazione.append(
        {"role": "assistant", "content": response_text}
    )
    if st.session_state.nuova_chat_creata:
        # per titolo in metadata
        print("ci sono entratooooo")
        conversations.set_titolo_sessione(
            st.session_state.session_id_corrente,
            prompt,
        )
        # per titolo in metadata
        st.session_state.cronologia = conversations.get_sessioni_utente(USER_ID)
        st.session_state.nuova_chat_creata = False
        st.rerun()
