import streamlit as st 
import auth
from agents.coordinator_agent import create_coordinator_agent, build_context

st.set_page_config(page_title="AITravelPanner")

if not st.session_state.get("logged_in") or not st.session_state.logged_in:
    st.switch_page("main.py")

if "conversazione" not in st.session_state:
    st.session_state.conversazione = []
if "cronologia" not in st.session_state:
    st.session_state.cronologia = ["Chat 1: Meteo", "Chat 2: Ricetta Pasta", "Chat 3: Debug Python"]
# ----------------------------- SIDEBAR ----------------------------- #
with st.sidebar:
    st.title(f"Benvenuto, {st.session_state.user_data['nome']}")
    with st.expander("Impostazioni Account"):
        st.warning("Zona Pericolosa")
        mail_canc = st.text_input("Conferma email per cancellare account")
        if st.button("Elimina definitivamente"):
            if mail_canc == st.session_state.user_data['email']: 
                auth.cancellazione_utente(mail_canc)
                st.session_state.logged_in = False
                st.rerun()
    if st.button("Logout"):
        st.session_state.logged_in = False
        st.rerun()
    
    st.write("### Cronologia")
    for chat_title in st.session_state.cronologia:
        if st.button(chat_title, key=chat_title, use_container_width=True):
            st.toast(f"Caricando {chat_title}...")
# ----------------------------- MAIN ----------------------------- #
st.title("AITravelPanner")
if "coordinator_agent" not in st.session_state:
    try:
        st.session_state.coordinator_agent = create_coordinator_agent()
        st.session_state.coordinator_error = None
    except ValueError as exc:
        st.session_state.coordinator_agent = None
        st.session_state.coordinator_error = str(exc)
if st.session_state.get("coordinator_error"):
    st.error(st.session_state.coordinator_error)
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
                response = (
                    st.session_state.coordinator_error
                    or "Coordinator non disponibile. Riprova piu' tardi."
                )
            else:
                try:
                    context = build_context(st.session_state.conversazione, max_messages=6)
                    prompt_full = f"Contesto chat:\n{context}\n\nNuova richiesta: {prompt}"
                    response = st.session_state.coordinator_agent.run(prompt_full)
                    if hasattr(response, "content"):
                        response_text =response.content
                    else:
                        response_text = str(response)
                except Exception as exc:
                    response_text = f"Errore durante la richiesta: {exc}"
        st.markdown(response_text)
    st.session_state.conversazione.append({"role": "assistant", "content": response_text})