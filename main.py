import streamlit as st
import auth 

st.set_page_config(page_title="MySecureApp", page_icon="🔐")

if "logged_in" not in st.session_state:
    st.session_state.logged_in = False
    st.session_state.user_data = None

if not st.session_state.logged_in:
    tab_login, tab_reg = st.tabs(["Accedi", "Registrati"])

    with tab_login:
        st.header("Login")
        email_log = st.text_input("Email", key="log_email")
        pass_log = st.text_input("Password", type="password", key="log_pass")
        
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
        n = st.text_input("Nome")
        c = st.text_input("Cognome")
        e = st.text_input("Email")
        p = st.text_input("Password", type="password")
        p_conf = st.text_input("Conferma Password", type="password")
        
        if st.button("Registrati"):
            if p != p_conf:
                st.error("Le password non corrispondono!")
            ok, msg = auth.creazione_utente(n, c, e, p)
            if ok:
                st.success(msg)
            else:
                st.error(msg)

# ---------------------------------------------------------------- #
else:
    if "messages" not in st.session_state:
        st.session_state.messages = []
    if "chat_history" not in st.session_state:
        st.session_state.chat_history = ["Chat 1: Meteo", "Chat 2: Ricetta Pasta", "Chat 3: Debug Python"]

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
        for chat_title in st.session_state.chat_history:
            if st.button(chat_title, key=chat_title, use_container_width=True):
                st.toast(f"Caricando {chat_title}...")

    
    # ----------------------------- MAIN AREA ----------------------------- #
    st.title("AITravelPanner")

    for message in st.session_state.messages:
        with st.chat_message(message["role"]):
            st.markdown(message["content"])

   
    prompt = st.chat_input("Come posso aiutarti?")
    if prompt:   
        with st.chat_message("user"):
            st.markdown(prompt)
  
        st.session_state.messages.append({"role": "user", "content": prompt})
  
        response = f"'{prompt}', Ricevuto!"
        with st.chat_message("assistant"):
            st.markdown(response)

        st.session_state.messages.append({"role": "assistant", "content": response})