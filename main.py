import streamlit as st
import auth
import bcrypt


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
                st.switch_page("pages/dashboard.py")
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

    
   