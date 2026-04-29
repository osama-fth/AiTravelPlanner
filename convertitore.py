import os
import pymupdf4llm

cartella_pdf = "documentazione_pdf"
cartella_md = "knowledge"

os.makedirs(cartella_pdf, exist_ok=True)
os.makedirs(cartella_md, exist_ok=True)

print("Inizio la conversione...")

for nome_file in os.listdir(cartella_pdf):
    if nome_file.endswith(".pdf"):
        percorso_pdf = os.path.join(cartella_pdf, nome_file)
        nome_base = nome_file.replace(".pdf", "")
        percorso_md = os.path.join(cartella_md, f"{nome_base}.md")
        
        print(f"Convertendo: {nome_file}...")
        try:
            md_text = pymupdf4llm.to_markdown(percorso_pdf)
            with open(percorso_md, "w", encoding="utf-8") as f:
                f.write(md_text)
        except Exception as e:
            print(f"Errore con {nome_file}: {e}")

print("Fatto! Controlla la cartella knowledge.")