import streamlit as st
import auth
import bcrypt
from agents.coordinator_agent import create_coordinator_agent, build_context

st.set_page_config(page_title="AITravelPanner")

if "logged_in" not in st.session_state:
    st.session_state.logged_in = False
    st.session_state.user_data = None

if not st.session_state.logged_in:
    tab_login, tab_reg = st.tabs(["Accedi", "Registrati"])

    with tab_login:
        st.header("Login")
        email_log = st.text_input("Email", key="log_email", icon=":material/email:", placeholder="mario.rossi@example.com")
        pass_log = st.text_input("Password", type="password", key="log_pass", icon=":material/lock:", placeholder="Inserisci la tua password")

        if st.button("Entra"):
            successo, risultato = auth.login_utente(email_log, pass_log)
            if successo:
                st.session_state.logged_in = True
                st.session_state.user_data = risultato
                st.rerun()
            else:
                st.error(risultato)

    with tab_reg:
        st.header("Crea Account")
        n = st.text_input("Nome", key="reg_nome", icon=":material/person:", placeholder="Mario")
        c = st.text_input("Cognome", key="reg_cognome", icon=":material/person:", placeholder="Rossi")
        e = st.text_input("Email", key="reg_email", icon=":material/email:", placeholder="mario.rossi@example.com")
        p = st.text_input("Password", type="password", key="reg_password", icon=":material/lock:", placeholder="Inserisci la tua password")
        p_conf = st.text_input("Conferma Password", type="password", key="reg_password_conf", icon=":material/lock:", placeholder="Conferma la tua password")

        if st.button("Registrati"):
            if p != p_conf:
                st.error("Le password non corrispondono!")
            else:
                password_hash = bcrypt.hashpw(p.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")
                ok, msg = auth.creazione_utente(n, c, e, password_hash)
                if ok:
                    st.success(msg)
                else:
                    st.error(msg)

# ---------------------------------------------------------------- #
else:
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

    
    # ----------------------------- MAIN AREA ----------------------------- #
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