import streamlit as st 
import auth
import uuid
import conversations
from agents.coordinator_agent import create_coordinator_agent

st.set_page_config(page_title="AITravelPlanner")

if not st.session_state.get("logged_in"):
    st.switch_page("main.py")

USER_ID = st.session_state.user_data["id_utente"]

# Inizializzazione stato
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
with st.sidebar:
    col1, col2 = st.columns([4, 2])
    with col1:
        st.title("AITravelPlanner")
    with col2:
        if st.button("+"):
            st.session_state.nuova_chat_creata = True
            st.session_state.session_id_corrente = f"user_{USER_ID}_{uuid.uuid4()}"
            st.session_state.conversazione = []
            st.session_state.coordinator_agent = create_coordinator_agent(
                user_id=USER_ID,
                session_id=st.session_state.session_id_corrente,
            )
            st.session_state.titolo = "Ciao, pianifichiamo un nuovo viaggio insieme!"
            st.rerun()

    with st.expander("Impostazioni Account"):
        st.warning("Zona Pericolosa")
        mail_canc = st.text_input("Conferma email per cancellare account")
        if st.button("Elimina definitivamente"):
            if mail_canc == st.session_state.user_data["email"]: 
                auth.cancellazione_utente(mail_canc)
                st.session_state.logged_in = False
                st.rerun()

    if st.button("Logout"):
        st.session_state.clear()
        st.rerun()
    
    st.write("### Cronologia")
    for chat in st.session_state.cronologia:
        # print(f"Chat: {chat['titolo']} - Session ID: {chat['session_id']} - Data: {chat['data']}")
        if chat["session_id"] == st.session_state.session_id_corrente:
            st.session_state.titolo = chat["titolo"]
        if st.button(chat["titolo"], key=chat["session_id"], use_container_width=True):
            st.session_state.nuova_chat_creata = False
            st.session_state.session_id_corrente = chat["session_id"]
            st.session_state.conversazione = conversations.get_chat_history(st.session_state.coordinator_agent, st.session_state.session_id_corrente)
            st.session_state.coordinator_agent = create_coordinator_agent(
                user_id=USER_ID,
                session_id=chat["session_id"],
            )
            # print(f"Caricata cronologia per sessione {chat['session_id']} con {len(st.session_state.conversazione)} messaggi.")
            st.rerun()
        

# ----------------------------- MAIN ----------------------------- #
st.title(st.session_state.titolo)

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
                    response_text = response.content if hasattr(response, "content") else str(response)
                except Exception as exc:
                    response_text = f"Errore durante la richiesta: {exc}"
        st.markdown(response_text)

    st.session_state.conversazione.append({"role": "assistant", "content": response_text})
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